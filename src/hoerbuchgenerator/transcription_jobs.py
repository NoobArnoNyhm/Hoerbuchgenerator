"""Aufträge für das Transkribieren von Audiodateien.

Der Upload wird zuerst in einem Auftragsordner abgelegt, dann arbeitet der Worker im
Hintergrund. Der HTTP-Aufruf endet früh: er meldet den Auftrag, nicht das Ergebnis.
"""

import asyncio
from collections.abc import Callable
import logging
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from fastapi import FastAPI, HTTPException

from hoerbuchgenerator.audio_types import MAX_UPLOAD_BYTES
from hoerbuchgenerator.jobs import JobSlotBusy
from hoerbuchgenerator.voice_reference import VoiceTranscriptionError
from hoerbuchgenerator.worker import VoiceWorkerCancelled, VoiceWorkerError


logger = logging.getLogger(__name__)


def create_transcription_job_handler(
    app: FastAPI,
    root: Path,
    voice_service_available: Callable[[], bool],
):
    """Auftragsannahme für Transkriptionen erzeugen."""
    async def accept_transcription_upload(
        filename: str,
        read_chunk: Callable[[int], Any],
    ) -> dict[str, str]:
        """Prüfen, ablegen und Auftrag starten.

        Das Prüfen kommt vor dem Reservieren: sonst wäre ein Auftragsplatz belegt und
        sofort wieder frei, obwohl gar nichts begonnen wurde.
        """
        if not voice_service_available():
            raise HTTPException(
                status_code=503,
                detail={"code": "voice_service_not_initialized"},
            )

        suffix = Path(filename).suffix.lower()
        if suffix not in {".wav", ".mp3"}:
            raise HTTPException(
                status_code=422,
                detail={"code": "unsupported_audio_format"},
            )

        # Ohne Worker wird die Transkription im eigenen Prozess versucht; fehlt beides,
        # ist das ein Grund für 503 und nicht für einen Auftrag.
        if app.state.voice_worker is None and not callable(
            getattr(app.state.voice_profiles, "transcribe_audio", None)
        ):
            raise HTTPException(
                status_code=503,
                detail={"code": "whisper_not_available"},
            )

        try:
            job = await app.state.jobs.reserve("transcription")
        except JobSlotBusy as error:
            raise HTTPException(
                status_code=403,
                detail={"code": "busy"},
            ) from error

        work_root = root / "work" / job["id"]
        staged_upload: Path | None = None
        try:
            # Ablegen in Teilen, damit eine große Datei nicht vollständig im Speicher steht.
            work_root.mkdir(parents=True, exist_ok=True)
            descriptor, staged_name = tempfile.mkstemp(
                prefix="transcription-upload-",
                suffix=suffix,
                dir=work_root,
            )
            staged_upload = Path(staged_name)
            size = 0
            with os.fdopen(descriptor, "wb") as staged:
                while chunk := await read_chunk(64 * 1024):
                    if not isinstance(chunk, bytes):
                        raise HTTPException(
                            status_code=422,
                            detail={"code": "invalid_upload"},
                        )
                    size += len(chunk)
                    # Die Grenze wird beim Lesen geprüft, nicht erst danach: eine Datei, die
                    # schon zu groß ist, wird nicht weitergeschrieben.
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail={"code": "upload_too_large"},
                        )
                    staged.write(chunk)
            if size == 0:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "empty_audio"},
                )
        except HTTPException:
            # Jede Fehlerart schließt den Auftrag ab und räumt den Arbeitsordner auf; die
            # ursprüngliche Fehlerart bleibt erhalten, damit der Client den Grund sieht.
            await app.state.jobs.finish(
                job["id"],
                "failed",
                error="Transkriptionsupload wurde abgewiesen",
            )
            shutil.rmtree(work_root, ignore_errors=True)
            raise
        except asyncio.CancelledError:
            await app.state.jobs.finish(
                job["id"],
                "cancelled",
                error="Transkriptionsupload wurde abgebrochen",
            )
            shutil.rmtree(work_root, ignore_errors=True)
            raise
        except OSError as error:
            await app.state.jobs.finish(
                job["id"],
                "failed",
                error="Transkriptionsupload konnte nicht gespeichert werden",
            )
            shutil.rmtree(work_root, ignore_errors=True)
            raise HTTPException(
                status_code=500,
                detail={"code": "upload_staging_failed"},
            ) from error
        except Exception as error:
            logger.exception("Transkriptionsupload konnte nicht vorbereitet werden")
            await app.state.jobs.finish(
                job["id"],
                "failed",
                error="Transkriptionsupload konnte nicht gespeichert werden",
            )
            shutil.rmtree(work_root, ignore_errors=True)
            raise HTTPException(
                status_code=500,
                detail={"code": "upload_staging_failed"},
            ) from error

        async def run_transcription() -> None:
            """Im Hintergrund transkribieren und den Auftrag abschließen."""
            job_id = job["id"]
            cancel_event = app.state.jobs.cancel_event(job_id)
            try:
                # Der Auftrag kann zwischen Annahme und Start schon abgebrochen worden sein.
                if not await app.state.jobs.update(job_id, "transcribing"):
                    await app.state.jobs.finish(job_id, "cancelled")
                    return

                if app.state.voice_worker is not None:
                    result = await app.state.voice_worker.transcribe_audio(
                        upload_path=staged_upload,
                        work_dir=work_root,
                        cancel_event=cancel_event,
                    )
                else:
                    # Behelfsweg ohne Workerprozess (zum Beispiel im Test); das Ergebnis wird
                    # auf dieselbe Form gebracht wie die Workerantwort.
                    transcription = await asyncio.to_thread(
                        app.state.voice_profiles.transcribe_audio,
                        staged_upload,
                        work_root,
                    )
                    result = {
                        "text": transcription.text,
                        "language": transcription.language,
                    }
                await app.state.jobs.finish(
                    job_id,
                    "completed",
                    result=result,
                )
            except VoiceWorkerCancelled:
                await app.state.jobs.finish(job_id, "cancelled")
            except VoiceWorkerError as error:
                # Der Stand des Workers wird aktualisiert: ein ausgefallener Worker macht die
                # Anwendung wieder als nicht initializing sichtbar.
                app.state.voice_available = app.state.voice_worker.ready
                if not app.state.voice_available:
                    app.state.model_names = {"qwen": None, "whisper": None}
                if cancel_event.is_set():
                    await app.state.jobs.finish(job_id, "cancelled")
                else:
                    logger.exception(
                        "Transkriptions-Worker fuer Auftrag %s ausgefallen",
                        job_id,
                    )
                    await app.state.jobs.finish(job_id, "failed", error=str(error))
            except VoiceTranscriptionError as error:
                await app.state.jobs.finish(job_id, "failed", error=str(error))
            except asyncio.CancelledError:
                await app.state.jobs.finish(
                    job_id,
                    "cancelled",
                    error="Transkription wurde abgebrochen",
                )
                raise
            except Exception:
                logger.exception("Transkriptionsauftrag %s fehlgeschlagen", job_id)
                await app.state.jobs.finish(
                    job_id,
                    "failed",
                    error="Interner Fehler bei der Transkription",
                )
            finally:
                # Der Arbeitsordner wird in jedem Fall entfernt, auch bei Erfolg.
                shutil.rmtree(work_root, ignore_errors=True)

        # Die Task wird in einer Sammlung gehalten, damit sie nicht mitten in der Arbeit
        # vom Speicher freigegeben wird; nach dem Ende wird sie wieder entfernt.
        task = asyncio.create_task(run_transcription())
        app.state.background_tasks.add(task)
        task.add_done_callback(app.state.background_tasks.discard)
        return {"id": job["id"], "state": job["state"]}

    return accept_transcription_upload
