import asyncio
from collections.abc import Callable
import logging
from pathlib import Path
import shutil
from time import monotonic
from typing import Any

from fastapi import FastAPI, HTTPException

from hoerbuchgenerator.chunk_settings import validate_chunk_sizes
from hoerbuchgenerator.document_extraction import (
    DocumentExtractionError,
    SUPPORTED_SYNTHESIS_INPUTS,
    SynthesisInput,
    extract_document_text,
)
from hoerbuchgenerator.jobs import JobSlotBusy
from hoerbuchgenerator.naming import make_slug
from hoerbuchgenerator.sampling import validate_sampling_parameters
from hoerbuchgenerator.synthesis import (
    MAX_TEXT_BYTES,
    MAX_SYNTHESIS_FILES,
    SynthesisError,
    _chunks_with_pauses,
    synthesize_file,
)
from hoerbuchgenerator.voice_profiles import QWEN_LANGUAGES
from hoerbuchgenerator.worker import VoiceWorkerCancelled, VoiceWorkerError
from hoerbuchgenerator.worker_synthesizer import WorkerSynthesizer


logger = logging.getLogger(__name__)


def _estimate_remaining_seconds(
    elapsed_seconds: float,
    completed_chunks: int,
    remaining_chunks: int,
) -> float | None:
    if completed_chunks <= 0 or remaining_chunks <= 0:
        return None
    return max(elapsed_seconds, 0.0) / completed_chunks * remaining_chunks


def create_synthesis_job_handler(
    app: FastAPI,
    root: Path,
    voice_service_available: Callable[[], bool],
):
    async def accept_synthesis(
        items: list[SynthesisInput],
        voice: str,
        language: str | None,
        output_format: str,
        *,
        min_chunk_chars: str,
        max_chunk_chars: str,
        temperature: str | float | None = None,
        top_p: str | float | None = None,
    ) -> dict[str, str]:
        min_chars, max_chars = validate_chunk_sizes(min_chunk_chars, max_chunk_chars)
        sampling = validate_sampling_parameters(temperature, top_p)
        if not voice_service_available() or app.state.voice_worker is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "voice_service_not_initialized"},
            )
        try:
            voice_slug = make_slug(voice)
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_voice"},
            ) from error
        voice_dir = root / "voices" / voice_slug
        metadata_path = voice_dir / "metadata.json"
        prompt_path = voice_dir / "voice-prompt.npz"
        if not voice_dir.is_dir() or not metadata_path.is_file() or not prompt_path.is_file():
            raise HTTPException(status_code=404, detail={"code": "voice_not_found"})
        if output_format.lower() not in {"wav", "mp3"}:
            raise HTTPException(status_code=422, detail={"code": "invalid_output_format"})
        if language is not None and language.lower() not in QWEN_LANGUAGES:
            raise HTTPException(status_code=422, detail={"code": "unsupported_language"})
        if not items or len(items) > MAX_SYNTHESIS_FILES:
            raise HTTPException(status_code=422, detail={"code": "invalid_file_count"})

        seen_names: set[str] = set()
        for item in items:
            try:
                slug = make_slug(item.name)
            except ValueError as error:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "invalid_output_name"},
                ) from error
            filename = item.filename.replace("\\", "/").rsplit("/", 1)[-1]
            suffix = Path(filename).suffix.lower()
            if suffix not in SUPPORTED_SYNTHESIS_INPUTS:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "unsupported_text_format",
                        "message": "Erlaubt sind TXT-, PDF- und EPUB-Dateien.",
                    },
                )
            if slug in seen_names:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "duplicate_output_name"},
                )
            seen_names.add(slug)
            extension = output_format.lower()
            if (root / "output" / f"{slug}.{extension}").exists():
                raise HTTPException(
                    status_code=409,
                    detail={"code": "output_exists"},
                )

        try:
            job = await app.state.jobs.reserve("synthesis")
        except JobSlotBusy as error:
            raise HTTPException(status_code=403, detail={"code": "busy"}) from error

        work_root = root / "work" / job["id"]
        staged: list[tuple[str, Path]] = []
        try:
            work_root.mkdir(parents=True, exist_ok=True)
            total_upload_bytes = 0
            total_text_bytes = 0
            for index, item in enumerate(items):
                filename = item.filename.replace("\\", "/").rsplit("/", 1)[-1]
                suffix = Path(filename).suffix.lower()
                source_path = work_root / f"source-{index:03d}{suffix}"
                text_path = work_root / f"input-{index:03d}.txt"
                with source_path.open("wb") as target:
                    while chunk := await item.read_chunk(64 * 1024):
                        total_upload_bytes += len(chunk)
                        if total_upload_bytes > MAX_TEXT_BYTES:
                            raise HTTPException(
                                status_code=413,
                                detail={
                                    "code": "text_too_large",
                                    "message": (
                                        "Die Eingabedateien ueberschreiten "
                                        "gemeinsam das Uploadlimit."
                                    ),
                                },
                            )
                        target.write(chunk)
                try:
                    text = await asyncio.to_thread(
                        extract_document_text,
                        source_path,
                        max_bytes=MAX_TEXT_BYTES - total_text_bytes,
                    )
                except DocumentExtractionError as error:
                    raise HTTPException(
                        status_code=413 if error.code == "text_too_large" else 422,
                        detail={
                            "code": error.code,
                            "message": str(error),
                        },
                    ) from error
                encoded_text = text.encode("utf-8")
                total_text_bytes += len(encoded_text)
                if total_text_bytes > MAX_TEXT_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail={
                            "code": "text_too_large",
                            "message": (
                                "Der extrahierte Gesamttext ueberschreitet "
                                "das Uploadlimit."
                            ),
                        },
                    )
                text_path.write_bytes(encoded_text)
                staged.append((item.name, text_path))
        except asyncio.CancelledError:
            await app.state.jobs.finish(
                job["id"],
                "cancelled",
                error="Syntheseeingabe wurde abgebrochen",
            )
            shutil.rmtree(work_root, ignore_errors=True)
            raise
        except Exception:
            await app.state.jobs.finish(
                job["id"],
                "failed",
                error="Syntheseeingabe konnte nicht vorbereitet werden",
            )
            shutil.rmtree(work_root, ignore_errors=True)
            raise

        async def run_synthesis() -> None:
            job_id = job["id"]
            cancel_event = app.state.jobs.cancel_event(job_id)
            outputs: list[dict[str, Any]] = []
            chunk_counts = [
                len(_chunks_with_pauses(path.read_text(encoding="utf-8-sig"), min_chars, max_chars))
                for _, path in staged
            ]
            total_chunks = sum(chunk_counts)
            completed_chunks = 0
            remaining_chunks = total_chunks
            loop = asyncio.get_running_loop()
            synthesizer = WorkerSynthesizer(
                app.state.voice_worker,
                loop,
                cancel_event,
            )
            try:
                await app.state.jobs.update(
                    job_id,
                    "synthesizing",
                    total=total_chunks,
                )
                started_at = monotonic()
                for (output_name, text_path), file_total_chunks in zip(
                    staged,
                    chunk_counts,
                    strict=True,
                ):
                    text = text_path.read_text(encoding="utf-8-sig")
                    file_completed_chunks = 0

                    def report_progress(current: int) -> None:
                        nonlocal file_completed_chunks
                        file_completed_chunks = current
                        processed_chunks = completed_chunks + current
                        remaining_after_current = max(remaining_chunks - current, 0)
                        estimated_remaining_seconds = _estimate_remaining_seconds(
                            monotonic() - started_at,
                            processed_chunks,
                            remaining_after_current,
                        )
                        future = asyncio.run_coroutine_threadsafe(
                            app.state.jobs.update(
                                job_id,
                                "synthesizing",
                                total=total_chunks,
                                completed=processed_chunks,
                                estimated_remaining_seconds=estimated_remaining_seconds,
                            ),
                            loop,
                        )
                        future.result()

                    try:
                        result = await asyncio.to_thread(
                            synthesize_file,
                            synthesizer,
                            voice_dir,
                            text,
                            output_name,
                            root / "output",
                            output_format.lower(),
                            work_root,
                            min_chunk_chars=min_chars,
                            max_chunk_chars=max_chars,
                            language=language,
                            cancel_check=cancel_event.is_set,
                            progress=report_progress,
                            publish=app.state.outputs.publish,
                            **sampling,
                        )
                        outputs.append({"state": "completed", **result})
                    except SynthesisError as error:
                        if cancel_event.is_set():
                            raise
                        logger.exception(
                            "Synthesedatei %s im Auftrag %s fehlgeschlagen",
                            output_name,
                            job_id,
                        )
                        outputs.append(
                            {"name": output_name, "state": "failed", "error": str(error)}
                        )
                    completed_chunks += file_completed_chunks
                    remaining_chunks = max(
                        remaining_chunks - file_total_chunks,
                        0,
                    )
                    await app.state.jobs.update(
                        job_id,
                        "synthesizing",
                        total=total_chunks,
                        completed=completed_chunks,
                        estimated_remaining_seconds=_estimate_remaining_seconds(
                            monotonic() - started_at,
                            completed_chunks,
                            remaining_chunks,
                        ),
                    )

                if cancel_event.is_set():
                    await app.state.jobs.finish(
                        job_id,
                        "cancelled",
                        result={"files": outputs},
                    )
                elif outputs and all(item["state"] == "failed" for item in outputs):
                    await app.state.jobs.finish(
                        job_id,
                        "failed",
                        error="Alle angeforderten Dateien sind fehlgeschlagen",
                        result={"files": outputs},
                    )
                else:
                    await app.state.jobs.finish(
                        job_id,
                        "completed",
                        result={"files": outputs},
                    )
            except VoiceWorkerCancelled:
                await app.state.jobs.finish(
                    job_id,
                    "cancelled",
                    result={"files": outputs},
                )
            except VoiceWorkerError as error:
                app.state.voice_available = app.state.voice_worker.ready
                if not app.state.voice_available:
                    app.state.model_names = {"qwen": None, "whisper": None}
                if cancel_event.is_set():
                    await app.state.jobs.finish(
                        job_id,
                        "cancelled",
                        result={"files": outputs},
                    )
                else:
                    logger.exception("Synthese-Worker fuer Auftrag %s ausgefallen", job_id)
                    await app.state.jobs.finish(
                        job_id,
                        "failed",
                        error=str(error),
                        result={"files": outputs},
                    )
            except Exception:
                logger.exception("Syntheseauftrag %s fehlgeschlagen", job_id)
                await app.state.jobs.finish(
                    job_id,
                    "failed",
                    error="Interner Fehler bei der Synthese",
                    result={"files": outputs},
                )
            finally:
                shutil.rmtree(work_root, ignore_errors=True)

        task = asyncio.create_task(run_synthesis())
        app.state.background_tasks.add(task)
        task.add_done_callback(app.state.background_tasks.discard)
        return {"id": job["id"], "state": job["state"]}

    return accept_synthesis
