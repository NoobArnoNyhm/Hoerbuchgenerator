"""Stimmen-Worker als eigener Prozess.

Modelle laufen in einem Kindprozess, nicht im API-Prozess: Ein Prozess lässt sich
beenden, ohne die API zu blockieren, und ein hängendes Modell kann durch Neustart des
Kindprozesses abgebrochen werden. Zwischen Eltern- und Kindprozess wird über eine
Pipe mit kurzen Nachrichten gesprochen (ready, execute, completed, failed, stop).
"""

import asyncio
from multiprocessing import get_context
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
import logging
from pathlib import Path
from threading import Event
from typing import Any, Callable
from hoerbuchgenerator.worker_runtime import _run_voice_worker

logger = logging.getLogger(__name__)


class VoiceWorkerError(RuntimeError):
    """Fachlicher Fehler im Zusammenspiel mit dem Workerprozess."""


class VoiceWorkerCancelled(VoiceWorkerError):
    """Abbruch eines laufenden Auftrags."""


class VoiceWorkerCommandError(VoiceWorkerError):
    """Der Auftrag ist im Kindprozess fehlgeschlagen."""


class VoiceWorker:
    """Klient des Kindprozesses: verbindet Auftrag, Abbruch und Neustart.

    `target` ist der Einstiegspunkt im Kindprozess und kann für Tests ersetzt werden.
    startup_timeout deckt das einmalige Laden der Modelle ab, das mehrere Minuten
    dauern kann.
    """

    def __init__(
        self,
        settings: dict[str, str],
        *,
        target: Callable[[Connection, dict[str, str]], None] | None = None,
        startup_timeout: float = 600,
    ):
        self._settings = settings
        self._target = target or _run_voice_worker
        self._startup_timeout = startup_timeout
        self._process: BaseProcess | None = None
        self._connection: Connection | None = None
        self._closed = False

    @property
    def ready(self) -> bool:
        """Der Worker ist benutzbar: Prozess lebt und die Pipe besteht."""
        return (
            not self._closed
            and self._process is not None
            and self._process.is_alive()
            and self._connection is not None
        )

    @property
    def process_id(self) -> int | None:
        return self._process.pid if self._process is not None else None

    async def start(self) -> None:
        """Worker starten. Der Start läuft in einem Thread, damit das Modelladen
        den Eventloop nicht blockiert."""
        self._closed = False
        await asyncio.to_thread(self._start_sync)

    async def close(self) -> None:
        """Worker geordnet beenden: dem Kindprozess wird `stop` gesendet, nicht beendet."""
        self._closed = True
        await asyncio.to_thread(self._stop_sync, False)

    async def create_voice(
        self,
        *,
        upload_path: Path,
        filename: str,
        name: str,
        voices_dir: Path,
        work_dir: Path,
        cancel_event: Event,
    ) -> dict[str, str]:
        """Stimmprofil im Kindprozess erstellen.

        Pfade werden als Zeichenketten übergeben, weil die Pipe keine Objektverweise
        übertragen kann; der Kindprozess bekommt eigene Pfade.
        """
        return await self.execute(
            {
                "action": "create_voice",
                "upload_path": str(upload_path),
                "filename": filename,
                "name": name,
                "voices_dir": str(voices_dir),
                "work_dir": str(work_dir),
            },
            cancel_event,
        )

    async def transcribe_audio(
        self,
        *,
        upload_path: Path,
        work_dir: Path,
        cancel_event: Event,
    ) -> dict[str, str]:
        return await self.execute(
            {
                "action": "transcribe_audio",
                "upload_path": str(upload_path),
                "work_dir": str(work_dir),
            },
            cancel_event,
        )

    async def execute(
        self,
        command: dict[str, Any],
        cancel_event: Event,
    ) -> dict[str, Any]:
        """Auftrag senden und auf die Antwort warten.

        Die Warteschleife prüft bei jedem Durchgang drei Dinge: Antwort auf der Pipe,
        Abbruchsignal und Leben des Kindprozesses. Ein Abbruch führt zum Neustart, weil
        ein laufender Auftrag im Kindprozess nicht unterbrochen werden kann - nur der
        Prozess selbst lässt sich beenden.
        """
        if not self.ready or self._connection is None or self._process is None:
            raise VoiceWorkerError("Der Stimmen-Worker ist nicht verfuegbar")

        connection = self._connection
        process = self._process
        try:
            connection.send({"type": "execute", "command": command})
        except (BrokenPipeError, EOFError, OSError) as error:
            await self._recover()
            raise VoiceWorkerError("Der Stimmen-Worker hat die Verbindung verloren") from error

        while True:
            try:
                has_response = connection.poll()
            except (OSError, ValueError):
                await self._recover()
                raise VoiceWorkerError("Der Stimmen-Worker ist unerwartet beendet worden")
            if has_response:
                try:
                    response = connection.recv()
                except (EOFError, OSError) as error:
                    await self._recover()
                    raise VoiceWorkerError("Der Stimmen-Worker ist unerwartet beendet worden") from error
                if response.get("type") == "completed":
                    return response["result"]
                if response.get("type") == "failed":
                    raise VoiceWorkerCommandError(response["error"])
                raise VoiceWorkerError("Der Stimmen-Worker lieferte eine ungueltige Antwort")

            if cancel_event.is_set():
                # Abbruch kostet einen Neustart: das Modell muss im Kindprozess entladen werden.
                await self._restart()
                raise VoiceWorkerCancelled("Stimmerstellung wurde abgebrochen")

            if not process.is_alive():
                await self._recover()
                raise VoiceWorkerError("Der Stimmen-Worker wurde unerwartet beendet")
            # Kurze Pause, damit die Pipe nicht in einer engen Dauerschleife abgefragt wird.
            await asyncio.sleep(0.05)

    async def _recover(self) -> None:
        """Nach einem Verbindungsfehler neu starten; der Neustart selbst darf nicht fatal sein."""
        try:
            await self._restart()
        except VoiceWorkerError:
            logger.exception("Stimmen-Worker konnte nach einem Fehler nicht neu starten")

    async def _restart(self) -> None:
        """Kindprozess beenden und neu starten; danach ist ein Neuaufbau möglich."""
        await asyncio.to_thread(self._stop_sync, True)
        if self._closed:
            raise VoiceWorkerError("Der Stimmen-Worker wird beendet")
        try:
            await self.start()
        except Exception as error:
            self._closed = True
            raise VoiceWorkerError("Der Stimmen-Worker konnte nicht neu gestartet werden") from error

    def _start_sync(self) -> None:
        """Kindprozess erzeugen und auf das `ready`-Zeichen warten.

        `spawn` ist nötig, weil ein Fork die GPU- und Modellzustände des Elternprozesses
        mitnehmen würde; ein frischer Prozess beginnt sauber.
        """
        if self._closed:
            raise VoiceWorkerError("Der Stimmen-Worker wird beendet")
        if self.ready:
            return

        context = get_context("spawn")
        parent, child = context.Pipe()
        process = context.Process(
            target=self._target,
            args=(child, self._settings),
            name="hoerbuchgenerator-voice-worker",
        )
        process.start()
        child.close()
        # Der Elternprozess behält nur das eigene Ende der Pipe.
        self._process = process
        self._connection = parent

        try:
            # Der erste Bericht ist das Laden der Modelle; ohne ihn bleibt der Worker undefiniert.
            if not parent.poll(self._startup_timeout):
                raise VoiceWorkerError("Zeitueberschreitung beim Start des Stimmen-Workers")
            response = parent.recv()
            if response.get("type") != "ready":
                raise VoiceWorkerError(response.get("error", "Stimmen-Worker konnte nicht starten"))
        except Exception:
            self._stop_sync(True)
            raise

    def _stop_sync(self, force: bool) -> None:
        """Kindprozess schließen.

        Ohne `force` wird ordentlich beendet: `stop` senden, dann fünf Sekunden warten.
        Mit `force` (Abbruch, Neustart) wird der Prozess direkt beendet, weil ein
        hängender Auftrag nicht freiwillig aufgeht.
        """
        process = self._process
        connection = self._connection
        self._process = None
        self._connection = None

        if connection is not None:
            if not force:
                try:
                    connection.send({"type": "stop"})
                except (BrokenPipeError, EOFError, OSError):
                    pass
            connection.close()

        if process is not None:
            process.join(timeout=0 if force else 5)
            if process.is_alive():
                process.terminate()
                process.join(timeout=10)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()
