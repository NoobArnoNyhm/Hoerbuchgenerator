"""Zentrale Jobverwaltung (Status, Abonnement, Abbruch).

Alle Jobzustände liegen in diesem Manager, damit API und Gradio-Oberfläche denselben
Job abbilden. Der Manager ist bewusst auf genau einen gleichzeitig aktiven Job
begrenzt, weil Qwen und Whisper nur einen Worker-Prozess haben.
"""

import asyncio
from dataclasses import asdict, dataclass
from threading import Event
from typing import Literal, TypeAlias
from uuid import uuid4


# Zustandswerte sind bewusst eine Literal-Liste, damit die API keine offenen Strings akzeptiert.
JobState = Literal["queued", "running", "cancel_requested", "completed", "failed", "cancelled"]
# In einem Endzustand darf der Job nicht mehr verändert werden.
TERMINAL_STATES = {"completed", "failed", "cancelled"}
# Ein Snapshot ist die nach außen gezeigte, flache Darstellung eines Jobs.
JobSnapshot: TypeAlias = dict[str, object]


@dataclass
class Job:
    """Ein Auftrag inklusive Fortschritt und Ergebnis.

    `completed`/`total` beschreiben den Fortschritt innerhalb der aktuellen Phase,
    `phase` den groben Schritt (zum Beispiel "transcribing" oder "synthesizing").
    """

    id: str
    kind: str
    state: JobState = "queued"
    phase: str = "accepted"
    completed: int = 0
    total: int | None = None
    error: str | None = None
    result: dict[str, object] | None = None


class JobSlotBusy(Exception):
    """Der einzige Jobplatz ist belegt; es wird kein zweiter Auftrag angenommen."""


class JobManager:
    """Verwaltet Jobzustände und benachrichtigt Abonnenten über Statusänderungen."""

    def __init__(self) -> None:
        # Ein Lock schützt alle Nachschlage-Tabellen; die Methoden sind alle async.
        self._lock = asyncio.Lock()
        self._jobs: dict[str, Job] = {}
        # Abbruch wird über threading.Event signalisiert, weil der Workerprozess
        # in einem anderen Thread (oder Prozess) prüft, ob er früh beendet soll.
        self._cancel_events: dict[str, Event] = {}
        # Pro Job dürfen mehrere Beobachter hängen (API-Endpunkt und UI).
        self._subscribers: dict[str, set[asyncio.Queue[JobSnapshot]]] = {}
        # Die Restzeit wird nicht im Job selbst gespeichert, sondern nur für
        # die Anzeige vorgehalten, damit sie den Job-Snapshot nicht verändert.
        self._estimated_remaining_seconds: dict[str, float | None] = {}
        # Nur ein Job darf gleichzeitig laufen; None heißt "Platz frei".
        self._active_id: str | None = None

    async def reserve(self, kind: str) -> JobSnapshot:
        """Job anlegen und den einzigen aktiven Platz blockieren.

        Fehlermeldung `JobSlotBusy` ist bewusst eine Ausnahme und kein Statuswert:
        der Aufrufer (API oder UI) soll sofort abbrechen und nicht warten.
        """
        async with self._lock:
            if self._active_id is not None:
                raise JobSlotBusy

            job = Job(id=str(uuid4()), kind=kind)
            self._jobs[job.id] = job
            self._cancel_events[job.id] = Event()
            self._estimated_remaining_seconds[job.id] = None
            self._active_id = job.id
            snapshot = self._event_snapshot(job.id, asdict(job))
            self._publish(job.id, snapshot)
            return asdict(job)

    async def get(self, job_id: str) -> JobSnapshot | None:
        async with self._lock:
            job = self._jobs.get(job_id)
            return asdict(job) if job else None

    async def active(self) -> JobSnapshot | None:
        async with self._lock:
            job = self._jobs.get(self._active_id) if self._active_id else None
            return asdict(job) if job else None

    async def request_cancel(self, job_id: str) -> JobSnapshot | None:
        """Abbruch anfordern. Der Job endet erst, wenn der Worker das Signal sieht.

        Ein bereits abgeschlossener Job kann nicht mehr abgebrochen werden; ein
        zweiter Abbruchwunsch wird ignoriert, um den Zustand nicht zu verschreiben.
        """
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.state not in TERMINAL_STATES and job.state != "cancel_requested":
                job.state = "cancel_requested"
                job.phase = "cancelling"
                self._cancel_events[job.id].set()
                self._estimated_remaining_seconds[job.id] = None
                self._publish(job.id, self._event_snapshot(job.id, asdict(job)))
            return asdict(job)

    async def subscribe(self, job_id: str) -> asyncio.Queue[JobSnapshot] | None:
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            # maxsize=1: der Abonnent bekommt immer nur den neuesten Stand. Ein
            # langsamer Leser verliert damit alte Zwischenstände statt zu blockieren.
            queue: asyncio.Queue[JobSnapshot] = asyncio.Queue(maxsize=1)
            self._subscribers.setdefault(job_id, set()).add(queue)
            # Erste Nachricht sofort, damit sich der Abonnent nicht im Dunkeln startet.
            queue.put_nowait(self._event_snapshot(job_id, asdict(job)))
            return queue

    async def unsubscribe(
        self,
        job_id: str,
        queue: asyncio.Queue[JobSnapshot],
    ) -> None:
        async with self._lock:
            subscribers = self._subscribers.get(job_id)
            if subscribers is None:
                return
            subscribers.discard(queue)
            if not subscribers:
                del self._subscribers[job_id]

    def cancel_event(self, job_id: str) -> Event:
        """Abbruchsignal für den Worker; hier wird nur gelesen, nicht gewartet."""
        return self._cancel_events[job_id]

    async def update(
        self,
        job_id: str,
        phase: str,
        *,
        total: int | None = None,
        completed: int | None = None,
        estimated_remaining_seconds: float | None = None,
    ) -> bool:
        async with self._lock:
            job = self._jobs.get(job_id)
            # Fortschritt ist nur für den aktuell aktiven Job erlaubt. Ein Job im
            # Abbruchzustand darf nicht wieder als "running" erscheinen.
            if job is None or self._active_id != job_id or job.state == "cancel_requested":
                return False
            previous = self._event_snapshot(job_id, asdict(job))
            job.state = "running"
            job.phase = phase
            job.total = total
            if completed is not None:
                job.completed = completed
            self._estimated_remaining_seconds[job_id] = estimated_remaining_seconds
            snapshot = self._event_snapshot(job_id, asdict(job))
            # Nur echte Änderungen werden publiziert, damit Subscriber nicht unnötig
            # mit identischen Snapshots beliefert werden.
            if snapshot != previous:
                self._publish(job.id, snapshot)
            return True

    async def finish(
        self,
        job_id: str,
        state: Literal["completed", "failed", "cancelled"],
        error: str | None = None,
        result: dict[str, object] | None = None,
    ) -> bool:
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None or self._active_id != job_id:
                return False
            job.state = state
            job.phase = state
            job.error = error
            job.result = result
            # Der Platz wird freigegeben, obwohl der Job weiterhin in _jobs bleibt:
            # er muss für die Statusansicht und das Ergebnis abrufbar bleiben.
            self._active_id = None
            self._estimated_remaining_seconds[job_id] = None
            self._publish(job.id, self._event_snapshot(job.id, asdict(job)))
            return True

    def _event_snapshot(self, job_id: str, snapshot: JobSnapshot) -> JobSnapshot:
        """Snapshot für Abonnenten: Jobdaten plus geschätzte Restzeit."""
        return {
            **snapshot,
            "estimated_remaining_seconds": self._estimated_remaining_seconds.get(job_id),
        }

    def _publish(self, job_id: str, snapshot: JobSnapshot) -> None:
        """Snapshot an alle Abonnenten verteilen; alter Stand wird überschrieben."""
        for queue in self._subscribers.get(job_id, ()):
            # Queue ist auf eine Nachricht begrenzt: alte Nachricht verwerfen.
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(snapshot)