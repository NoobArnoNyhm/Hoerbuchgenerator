"""HTTPRoutes für Status, Stimmprofile, Aufträge und Synthese.

Die Routes halten wenig eigene Logik: Prüfen und Arbeiten liegt in den übergebenen
Annahmefunktionen. Ein POST auf Auftragsroutes antwortet mit 202, weil die Arbeit im
Hintergrund passiert und der Client den Auftrag über dessen Adresse weiterverfolgt.
"""

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from hoerbuchgenerator.chunk_settings import validate_chunk_sizes
from hoerbuchgenerator.document_extraction import (
    SUPPORTED_SYNTHESIS_INPUTS,
    SynthesisInput,
)
from hoerbuchgenerator.voice_catalog import VoiceCatalogError, list_voice_profiles


logger = logging.getLogger(__name__)


def register_api_routes(
    app: FastAPI,
    root: Path,
    accept_voice_upload: Callable[..., Awaitable[dict[str, str]]],
    accept_synthesis: Callable[..., Awaitable[dict[str, str]]],
    voice_service_available: Callable[[], bool],
) -> None:
    """Routes registrieren.

    Die Annahmefunktionen werden übergeben, damit dieselben Routen mit einer
    Testimplementierung laufen können, ohne Dateisystem oder Modelle zu berühren.
    """
    @app.get("/api/v1/status", tags=["status"])
    async def get_status() -> dict[str, object]:
        """Aktuellen Stand nennen: Auftrag und geladene Modellnamen."""
        return {
            "state": "ready" if voice_service_available() else "not_initialized",
            "active_job": await app.state.jobs.active(),
            "models": app.state.model_names,
        }

    @app.get("/api/v1/voices", tags=["voices"])
    async def list_voices() -> dict[str, list[dict[str, object]]]:
        """Stimmprofile auflisten; ein unlesbares Profil ist ein Serverfehler."""
        try:
            return {"voices": list_voice_profiles(root)}
        except VoiceCatalogError as error:
            raise HTTPException(
                status_code=500,
                detail={"code": "voice_profile_invalid"},
            ) from error

    @app.get("/api/v1/voices/{slug}/example", tags=["voices"])
    async def get_voice_example(slug: str) -> FileResponse:
        """Hörprobe eines Profils senden.

        Die Adresse ist ein einzelner Ordnername: die RegExp lässt nur kleine
        Schreibweise ohne Punkt am Anfang oder Ende zu, damit kein Weg nach außerhalb
        führt. Zusätzlich werden Verlinkungen abgelehnt.
        """
        if (
            re.fullmatch(r"[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?", slug) is None
        ):
            raise HTTPException(
                status_code=404,
                detail={"code": "voice_example_not_found"},
            )
        profile_dir = root / "voices" / slug
        example_path = profile_dir / "example.wav"
        if (
            profile_dir.is_symlink()
            or not profile_dir.is_dir()
            or example_path.is_symlink()
            or not example_path.is_file()
        ):
            raise HTTPException(
                status_code=404,
                detail={"code": "voice_example_not_found"},
            )
        return FileResponse(
            example_path,
            media_type="audio/wav",
            filename="example.wav",
        )

    @app.get("/api/v1/jobs/{job_id}", tags=["jobs"])
    async def get_job(job_id: str) -> dict[str, object]:
        job = await app.state.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail={"code": "job_not_found"})
        return job

    @app.get("/api/v1/jobs/{job_id}/events", tags=["jobs"])
    async def stream_job_events(job_id: str) -> StreamingResponse:
        """Auftragsänderungen als Ereignisse senden, bis der Auftrag endet.

        Nach 15 Sekunden ohne Änderung wird eine Kommentarzeile gesendet. Diese Zeile
        gehört zum Format, wird vom Client ignoriert und hält die Verbindung für
        Vermittler offen, die eine ruhende Verbindung sonst schließen würden.
        """
        queue = await app.state.jobs.subscribe(job_id)
        if queue is None:
            raise HTTPException(status_code=404, detail={"code": "job_not_found"})

        async def event_stream():
            try:
                while True:
                    try:
                        snapshot = await asyncio.wait_for(queue.get(), timeout=15)
                    except TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                    yield f"event: job\ndata: {json.dumps(snapshot)}\n\n"
                    if snapshot["state"] in {"completed", "failed", "cancelled"}:
                        break
            finally:
                # Der Merker wird in jedem Fall freigeben, auch wenn der Client abbricht.
                await app.state.jobs.unsubscribe(job_id, queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                # Zwischenstufe soll die Ereignisse nicht sammeln, sondern sofort durchlassen.
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/v1/voices", status_code=202, tags=["voices"])
    async def create_voice(
        name: str = Form(...),
        audio: UploadFile = File(...),
    ) -> JSONResponse:
        """Stimmprofil annehmen; die Antwort ist 202, weil ein Auftrag entsteht."""
        async def read_chunk(size: int) -> bytes:
            # Die Annahmefunktion liest in Teilen, statt die ganze Datei in den Speicher zu nehmen.
            return await audio.read(size)

        try:
            accepted = await accept_voice_upload(
                name,
                audio.filename or "",
                read_chunk,
            )
        finally:
            # Die Datei wird hier geschlossen, nicht in der Annahmefunktion: der Rahmen gehört
            # zur HTTP-Übertragung.
            await audio.close()
        return JSONResponse(status_code=202, content=accepted)

    @app.post("/api/v1/synthesis/text", status_code=202, tags=["synthesis"])
    async def synthesize_text(
        text: str = Form(...),
        name: str = Form(...),
        voice: str = Form(...),
        min_chunk_chars: str = Form(..., description="Required positive integer, smaller than max_chunk_chars."),
        max_chunk_chars: str = Form(..., description="Required positive integer, greater than min_chunk_chars."),
        language: str | None = Form(default=None),
        output_format: str = Form(default="mp3", alias="format"),
        temperature: str | None = Form(default=None, description="Optional finite number greater than 0."),
        top_p: str | None = Form(default=None, description="Optional finite number from 0 to 1 inclusive."),
    ) -> JSONResponse:
        """Text direkt aus dem Formularwort synthetisieren.

        Der Text wird als Bytevorrat behandelt und in Teilen geliefert, damit er denselben
        Prüf- und Speicherweg nimmt wie eine hochgeladene Datei.
        """
        encoded = text.encode("utf-8")
        offset = 0

        async def read_chunk(size: int) -> bytes:
            # Merkbar bleibt die Position im Vorrat, nicht die Uploadverbindung; der Zähler
            # bleibt zwischen den Aufrufen erhalten.
            nonlocal offset
            chunk = encoded[offset:offset + size]
            offset += len(chunk)
            return chunk

        accepted = await accept_synthesis(
            [
                SynthesisInput(
                    name=name,
                    filename="text-input.txt",
                    read_chunk=read_chunk,
                )
            ],
            voice,
            language,
            output_format,
            min_chunk_chars=min_chunk_chars,
            max_chunk_chars=max_chunk_chars,
            **{key: value for key, value in (("temperature", temperature), ("top_p", top_p)) if value is not None},
        )
        return JSONResponse(status_code=202, content=accepted)

    @app.post("/api/v1/synthesis/files", status_code=202, tags=["synthesis"])
    async def synthesize_files(
        files: list[UploadFile] = File(...),
        voice: str = Form(...),
        min_chunk_chars: str = Form(..., description="Required positive integer, smaller than max_chunk_chars."),
        max_chunk_chars: str = Form(..., description="Required positive integer, greater than min_chunk_chars."),
        language: str | None = Form(default=None),
        output_format: str = Form(default="mp3", alias="format"),
        temperature: str | None = Form(default=None, description="Optional finite number greater than 0."),
        top_p: str | None = Form(default=None, description="Optional finite number from 0 to 1 inclusive."),
    ) -> JSONResponse:
        """Mehrere Textdateien annehmen (TXT, PDF, EPUB)."""
        items: list[SynthesisInput] = []
        try:
            validate_chunk_sizes(min_chunk_chars, max_chunk_chars)
            for upload in files:
                # Nur der Dateiname wird benutzt, nicht der Clientpfad: ein Client kann einen
                # Windowspfad mit Backslash schicken.
                filename = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
                if Path(filename).suffix.lower() not in SUPPORTED_SYNTHESIS_INPUTS:
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "code": "unsupported_text_format",
                            "message": "Erlaubt sind TXT-, PDF- und EPUB-Dateien.",
                        },
                    )

                async def read_chunk(size: int, current=upload) -> bytes:
                    # Der Übergabewert wird als Standardwert festgehalten, damit jede Funktion
                    # ihre eigene Datei behält; sonst würden alle Funktionen die letzte Datei lesen.
                    return await current.read(size)

                items.append(
                    SynthesisInput(
                        name=Path(filename).stem,
                        filename=filename,
                        read_chunk=read_chunk,
                    )
                )
            accepted = await accept_synthesis(
                items,
                voice,
                language,
                output_format,
                min_chunk_chars=min_chunk_chars,
                max_chunk_chars=max_chunk_chars,
                **{key: value for key, value in (("temperature", temperature), ("top_p", top_p)) if value is not None},
            )
        finally:
            for upload in files:
                await upload.close()
        return JSONResponse(status_code=202, content=accepted)

    @app.post("/api/v1/jobs/{job_id}/cancel", tags=["jobs"])
    async def cancel_job(job_id: str) -> dict[str, object]:
        """Abbruch anfordern; ein beendeter Auftrag kann nicht mehr abgebrochen werden."""
        job = await app.state.jobs.request_cancel(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail={"code": "job_not_found"})
        if job["state"] in {"completed", "failed", "cancelled"}:
            raise HTTPException(status_code=409, detail={"code": "job_not_active"})
        return job
