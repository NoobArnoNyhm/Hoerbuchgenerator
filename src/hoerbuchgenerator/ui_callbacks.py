import asyncio
import html
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import gradio as gr
from fastapi import FastAPI, HTTPException

from hoerbuchgenerator.chunk_settings import validate_chunk_sizes
from hoerbuchgenerator.document_extraction import (
    SUPPORTED_SYNTHESIS_INPUTS,
    SynthesisInput,
)
from hoerbuchgenerator.sampling import validate_sampling_parameters
from hoerbuchgenerator.synthesis import MAX_SYNTHESIS_FILES, MAX_TEXT_BYTES
from hoerbuchgenerator.ui_status import create_status_callbacks
from hoerbuchgenerator.ui_translation_keys import UI_TRANSLATION_KEYS
from hoerbuchgenerator.ui_translations import word, word_with_value


logger = logging.getLogger(__name__)


def _localized_http_error(error: HTTPException, context_key: str):
    detail = error.detail
    if not isinstance(detail, dict):
        return word_with_value(
            context_key,
            html.escape(str(detail or "")),
        )
    code = detail.get("code")
    key = f"error.{code}" if isinstance(code, str) else ""
    message = detail.get("message")
    if code == "invalid_voice_name" and isinstance(message, str):
        return word_with_value(key, html.escape(message))
    if key in UI_TRANSLATION_KEYS:
        return word(key)
    diagnostic = message if isinstance(message, str) else str(code or "")
    return word_with_value(context_key, html.escape(diagnostic))


def create_ui_callbacks(
    app: FastAPI,
    root: Path,
    accept_voice_upload: Callable[..., Any],
    accept_synthesis: Callable[..., Any],
    voice_service_available: Callable[[], bool],
    accept_transcription: Callable[..., Any] | None = None,
) -> tuple[Callable[..., Any], ...]:
    async def submit_voice_ui(audio_path: str | None, name: str):
        if not audio_path:
            message = word("voice.upload_missing")
            return "", message, gr.skip(), gr.skip(), gr.skip()
        if not isinstance(name, str) or not name.strip():
            message = word("voice.name_missing")
            return "", message, gr.skip(), gr.skip(), gr.skip()

        try:
            with Path(audio_path).open("rb") as audio_file:
                async def read_chunk(size: int) -> bytes:
                    return await asyncio.to_thread(audio_file.read, size)

                accepted = await accept_voice_upload(
                    name,
                    Path(audio_path).name,
                    read_chunk,
                )
        except HTTPException as error:
            message = _localized_http_error(error, "voice.start_failed")
            return "", message, gr.skip(), gr.skip(), gr.skip()
        except OSError:
            logger.exception("Gradio-Stimmenupload konnte nicht gelesen werden")
            message = word("voice.file_unreadable")
            return "", message, gr.skip(), gr.skip(), gr.skip()
        return (
            accepted["id"],
            word("voice.accepted"),
            gr.update(value=word("button.voice.create"), interactive=False),
            gr.update(value=word("button.synthesis"), interactive=False),
            gr.update(value=word("button.transcribe"), interactive=False),
        )

    async def submit_synthesis_ui(
        text: str | None,
        output_name: str | None,
        uploaded_files: list[str] | None,
        voice: str | None,
        language: str | None,
        output_format: str,
        temperature: str | None = None,
        top_p: str | None = None,
        min_chunk_chars: str | None = None,
        max_chunk_chars: str | None = None,
    ):
        try:
            min_chars, max_chars = validate_chunk_sizes(min_chunk_chars, max_chunk_chars)
            sampling = validate_sampling_parameters(temperature, top_p)
        except HTTPException as error:
            message = _localized_http_error(error, "synthesis.start_failed")
            return "", message, gr.skip(), gr.skip(), gr.skip()
        items: list[SynthesisInput] = []
        if text and text.strip():
            if not output_name or not output_name.strip():
                message = word("synthesis.name_missing")
                return "", message, gr.skip(), gr.skip(), gr.skip()

            encoded = text.encode("utf-8")
            if len(encoded) > MAX_TEXT_BYTES:
                message = word("synthesis.text_too_large")
                return "", message, gr.skip(), gr.skip(), gr.skip()
            offset = 0

            async def read_text(size: int) -> bytes:
                nonlocal offset
                chunk = encoded[offset:offset + size]
                offset += len(chunk)
                return chunk

            items.append(
                SynthesisInput(
                    name=output_name.strip(),
                    filename="text-input.txt",
                    read_chunk=read_text,
                )
            )
        elif uploaded_files:
            if len(uploaded_files) > MAX_SYNTHESIS_FILES:
                message = (
                    word("synthesis.too_many_files")
                    + str(MAX_SYNTHESIS_FILES)
                )
                return "", message, gr.skip(), gr.skip(), gr.skip()
            total_upload_bytes = 0
            file_paths = [Path(file_path) for file_path in uploaded_files]
            for path in file_paths:
                if path.suffix.lower() not in SUPPORTED_SYNTHESIS_INPUTS:
                    message = word("synthesis.unsupported_files")
                    return "", message, gr.skip(), gr.skip(), gr.skip()
                try:
                    total_upload_bytes += path.stat().st_size
                except OSError:
                    logger.exception(
                        "Gradio-Eingabedatei %s konnte nicht geprueft werden",
                        path.name,
                    )
                    message = word("synthesis.file_check_failed")
                    return "", message, gr.skip(), gr.skip(), gr.skip()
            if total_upload_bytes > MAX_TEXT_BYTES:
                message = word("synthesis.upload_too_large")
                return "", message, gr.skip(), gr.skip(), gr.skip()

            for path in file_paths:
                try:
                    encoded = await asyncio.to_thread(path.read_bytes)
                except OSError:
                    logger.exception(
                        "Gradio-Eingabedatei %s konnte nicht gelesen werden",
                        path.name,
                    )
                    message = word("synthesis.file_unreadable")
                    return "", message, gr.skip(), gr.skip(), gr.skip()
                offset = [0]

                async def read_file(
                    size: int,
                    content=encoded,
                    position=offset,
                ) -> bytes:
                    chunk = content[position[0]:position[0] + size]
                    position[0] += len(chunk)
                    return chunk

                items.append(
                    SynthesisInput(
                        name=path.stem,
                        filename=path.name,
                        read_chunk=read_file,
                    )
                )
        else:
            message = word("synthesis.no_input")
            return "", message, gr.skip(), gr.skip(), gr.skip()
        if not voice:
            message = word("synthesis.voice_missing")
            return "", message, gr.skip(), gr.skip(), gr.skip()

        try:
            selected_language = (
                language
                if language and language not in {"auto", "Automatisch aus Stimme"}
                else None
            )
            accepted = await accept_synthesis(
                items,
                voice,
                selected_language,
                output_format,
                min_chunk_chars=str(min_chars),
                max_chunk_chars=str(max_chars),
                **sampling,
            )
        except HTTPException as error:
            message = _localized_http_error(error, "synthesis.start_failed")
            return "", message, gr.skip(), gr.skip(), gr.skip()
        return (
            accepted["id"],
            word("synthesis.accepted"),
            gr.update(value=word("button.synthesis"), interactive=False),
            gr.update(value=word("button.voice.create"), interactive=False),
            gr.update(value=word("button.transcribe"), interactive=False),
        )

    async def submit_transcription_ui(audio_path: str | None):
        if not audio_path:
            return (
                "",
                word("transcription.upload_missing"),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
            )
        if accept_transcription is None:
            return (
                "",
                word("transcription.unavailable"),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
            )

        try:
            with Path(audio_path).open("rb") as audio_file:
                async def read_chunk(size: int) -> bytes:
                    return await asyncio.to_thread(audio_file.read, size)

                accepted = await accept_transcription(
                    Path(audio_path).name,
                    read_chunk,
                )
        except HTTPException as error:
            return (
                "",
                _localized_http_error(error, "transcription.start_failed"),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
            )
        except OSError:
            logger.exception("Gradio-Audioupload konnte nicht gelesen werden")
            return (
                "",
                word("transcription.file_unreadable"),
                gr.skip(),
                gr.skip(),
                gr.skip(),
                gr.skip(),
            )
        return (
            accepted["id"],
            word("transcription.accepted"),
            "",
            gr.update(value=word("button.transcribe"), interactive=False),
            gr.update(value=word("button.voice.create"), interactive=False),
            gr.update(value=word("button.synthesis"), interactive=False),
        )

    (
        refresh_voice_ui,
        cancel_voice_ui,
        load_voice_example_ui,
        stream_job_ui,
    ) = create_status_callbacks(app, root, voice_service_available)

    return (
        submit_voice_ui,
        submit_synthesis_ui,
        refresh_voice_ui,
        cancel_voice_ui,
        load_voice_example_ui,
        stream_job_ui,
        submit_transcription_ui,
    )
