import asyncio
import json
from inspect import unwrap
from pathlib import Path
import time
from threading import Event
from types import SimpleNamespace
import wave

import gradio as gr
from gradio.i18n import I18nData
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from spelling import real_spelling

from hoerbuchgenerator.main import create_app
from hoerbuchgenerator.synthesis import MAX_SYNTHESIS_FILES, MAX_TEXT_BYTES
from hoerbuchgenerator.ui import create_ui_callbacks
from hoerbuchgenerator.ui_language import language_message
from hoerbuchgenerator.ui_status import _format_remaining_time
from hoerbuchgenerator.ui_translations import GRADIO_I18N, CATALOG


def translated(key):
    return str(GRADIO_I18N(key))


def normalize_i18n(value):
    if isinstance(value, I18nData):
        return str(value)
    if isinstance(value, dict):
        return {key: normalize_i18n(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(normalize_i18n(item) for item in value)
    if isinstance(value, list):
        return [normalize_i18n(item) for item in value]
    return value


def ui_callback(ui, name):
    return next(
        unwrap(function.fn)
        for function in ui.fns.values()
        if function.fn is not None and function.fn.__name__ == name
    )


def test_remaining_time_formats_hours_and_rounds_up_seconds():
    assert _format_remaining_time(3665.1) == "1 Std. 1 Min. 6 Sek."
    assert _format_remaining_time(60.1) == "1 Min. 1 Sek."


class FakeVoiceProfiles:
    def __init__(self, *, entered=None, release=None):
        self.entered = entered
        self.release = release

    def create(self, upload, filename, name, voices_dir, work_dir, *, cancel_event):
        if self.entered is not None:
            self.entered.set()
        if self.release is not None:
            assert self.release.wait(timeout=5)
        assert upload.read() == b"audio"
        example_dir = voices_dir / "test-voice"
        example_dir.mkdir(parents=True, exist_ok=True)
        with wave.open(str(example_dir / "example.wav"), "wb") as example:
            example.setnchannels(1)
            example.setsampwidth(2)
            example.setframerate(24000)
            example.writeframes(b"\0\0" * 10)
        (example_dir / "metadata.json").write_text(
            json.dumps({"name": name, "slug": "test-voice", "language": "de"}),
            encoding="utf-8",
        )
        return SimpleNamespace(name=name, slug="test-voice", language="de")


def create_upload(client, name="Teststimme"):
    return client.post(
        "/api/v1/voices",
        data={"name": name},
        files={"audio": ("voice.wav", b"audio", "audio/wav")},
    )


def create_voice_profile(voices_dir, slug, *, name, language="de", example=True):
    profile_dir = voices_dir / slug
    profile_dir.mkdir(parents=True)
    (profile_dir / "metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "name": name,
                "slug": slug,
                "language": language,
                "language_probability": 0.99,
                "transcript": "private transcript",
                "qwen_model": "Qwen3-TTS-12Hz-0.6B-Base",
                "created_at": "2026-11-07T12:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    if example:
        with wave.open(str(profile_dir / "example.wav"), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(24_000)
            audio.writeframes(b"\0\0" * 10)
    return profile_dir


def wait_for_job(client, job_id):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")
        if response.json()["state"] in {"completed", "failed", "cancelled"}:
            return response.json()
        time.sleep(0.01)
    raise AssertionError("Voice job did not finish")


def test_voice_list_returns_sorted_public_metadata_and_example_urls(tmp_path):
    voices_dir = tmp_path / "voices"
    create_voice_profile(voices_dir, "zweite_stimme", name="Zweite Stimme")
    create_voice_profile(
        voices_dir,
        "erste_stimme",
        name="Erste Stimme",
        language="en",
        example=False,
    )
    staging_dir = voices_dir / ".temporary-profile"
    staging_dir.mkdir()
    (staging_dir / "metadata.json").write_text("{}", encoding="utf-8")

    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/api/v1/voices")

    assert response.status_code == 200
    assert response.json() == {
        "voices": [
            {
                "slug": "erste_stimme",
                "name": "Erste Stimme",
                "language": "en",
                "qwen_model": "Qwen3-TTS-12Hz-0.6B-Base",
                "created_at": "2026-11-07T12:00:00+00:00",
                "example_audio_url": None,
            },
            {
                "slug": "zweite_stimme",
                "name": "Zweite Stimme",
                "language": "de",
                "qwen_model": "Qwen3-TTS-12Hz-0.6B-Base",
                "created_at": "2026-11-07T12:00:00+00:00",
                "example_audio_url": "/api/v1/voices/zweite_stimme/example",
            },
        ]
    }
    assert "transcript" not in response.text


def test_voice_example_endpoint_downloads_only_profile_example(tmp_path):
    create_voice_profile(tmp_path / "voices", "test_voice", name="Teststimme")

    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/api/v1/voices/test_voice/example")
        missing = client.get("/api/v1/voices/unknown/example")
        traversal = client.get("/api/v1/voices/%2e%2e/example")

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content.startswith(b"RIFF")
    assert missing.status_code == 404
    assert traversal.status_code == 404


@pytest.mark.parametrize(
    "metadata",
    ["not-json", json.dumps({"name": "Broken", "slug": "bad_voice"})],
)
def test_voice_list_reports_invalid_profile_metadata(tmp_path, metadata):
    profile_dir = tmp_path / "voices" / "bad_voice"
    profile_dir.mkdir(parents=True)
    (profile_dir / "metadata.json").write_text(metadata, encoding="utf-8")

    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/api/v1/voices")

    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "voice_profile_invalid"


def test_voice_endpoint_accepts_async_job_and_exposes_result(tmp_path):
    with TestClient(create_app(tmp_path, FakeVoiceProfiles())) as client:
        accepted = create_upload(client)

        assert accepted.status_code == 202
        job_id = accepted.json()["id"]
        job = wait_for_job(client, job_id)

    assert job["state"] == "completed"
    assert job["result"] == {
        "name": "Teststimme",
        "slug": "test-voice",
        "language": "de",
    }


def test_voice_endpoint_rejects_busy_request_and_cleans_staged_upload(tmp_path):
    entered = Event()
    release = Event()
    service = FakeVoiceProfiles(entered=entered, release=release)
    with TestClient(create_app(tmp_path, service)) as client:
        accepted = create_upload(client)
        assert accepted.status_code == 202
        assert entered.wait(timeout=5)

        rejected = create_upload(client, "Zweite Stimme")

        assert rejected.status_code == 403
        assert rejected.json()["detail"]["code"] == "busy"
        assert len(list((tmp_path / "work").iterdir())) == 1
        release.set()
        completed = wait_for_job(client, accepted.json()["id"])

    assert completed["state"] == "completed"
    assert list((tmp_path / "work").iterdir()) == []


def test_voice_endpoint_requires_configured_model_service(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        response = create_upload(client)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "voice_service_not_initialized"


def test_gradio_submission_uses_shared_job_and_displays_created_example(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(b"audio")

    async def submit_and_refresh():
        submitted = await ui_callback(ui, "submit_voice_ui")(
            str(audio_path),
            "Teststimme",
        )
        await asyncio.gather(*tuple(app.state.background_tasks))
        refreshed = await ui_callback(ui, "refresh_voice_ui")(
            submitted[0],
            None,
            None,
            {},
        )
        return submitted, refreshed

    submitted, refreshed = asyncio.run(submit_and_refresh())

    assert str(submitted[1]) == translated("voice.accepted")
    assert str(submitted[2]["value"]) == translated("button.voice.create")
    assert submitted[2]["interactive"] is False
    assert str(submitted[3]["value"]) == translated("button.synthesis")
    assert submitted[3]["interactive"] is False
    assert refreshed[0] == submitted[0]
    assert refreshed[2] == translated("status.voice_created") + "**Teststimme**"
    assert refreshed[4] == str(tmp_path / "voices" / "test-voice" / "example.wav")
    assert refreshed[5]["interactive"] is True
    assert str(refreshed[5]["value"]) == translated("button.voice.create")
    assert refreshed[6]["interactive"] is False
    assert str(refreshed[6]["value"]) == translated("button.cancel")
    assert refreshed[7]["interactive"] is True
    assert str(refreshed[7]["value"]) == translated("button.synthesis")
    assert refreshed[8]["choices"] == [("Teststimme (de)", "test-voice")]
    assert refreshed[8]["value"] == "test-voice"
    assert refreshed[9]["choices"] == refreshed[8]["choices"]
    assert refreshed[9]["value"] == refreshed[8]["value"]

    create_voice_profile(
        tmp_path / "voices",
        "another-voice",
        name="Another voice",
    )
    refreshed_again = asyncio.run(
        ui_callback(ui, "refresh_voice_ui")(
            submitted[0],
            refreshed[8]["value"],
            refreshed[9]["value"],
            refreshed[10],
        )
    )

    assert refreshed_again[8]["choices"] == [
        ("Another voice (de)", "another-voice"),
        ("Teststimme (de)", "test-voice"),
    ]
    assert refreshed_again[8]["value"] == "test-voice"
    assert refreshed_again[9]["choices"] == refreshed_again[8]["choices"]
    assert refreshed_again[9]["value"] == "test-voice"
    unchanged = asyncio.run(
        ui_callback(ui, "refresh_voice_ui")(
            submitted[0],
            refreshed_again[8]["value"],
            refreshed_again[9]["value"],
            refreshed_again[10],
        )
    )
    assert unchanged == (gr.skip(),) * len(unchanged)

    load_example = next(
        function.fn
        for function in ui.fns.values()
        if function.fn is not None and function.fn.__name__ == "load_voice_example_ui"
    )
    assert load_example("another-voice") == str(
        tmp_path / "voices" / "another-voice" / "example.wav"
    )
    create_voice_profile(
        tmp_path / "voices",
        "voice-without-example",
        name="Voice without example",
        example=False,
    )
    assert load_example("voice-without-example") is None
    assert load_example(None) is None
    assert load_example("removed-voice") is None


def test_gradio_separates_synthesis_views_and_shares_top_status(tmp_path):
    app = create_app(tmp_path)
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    config = ui.get_config_file()
    components = {component["id"]: component for component in config["components"]}
    tabs = next(
        component for component in config["components"]
        if component["type"] == "tabs"
    )
    tabs_node = next(
        node for node in config["layout"]["children"]
        if node["id"] == tabs["id"]
    )
    tab_components = [components[child["id"]] for child in tabs_node["children"]]

    def descendant_ids(node):
        ids = {node["id"]}
        for child in node.get("children", []):
            ids.update(descendant_ids(child))
        return ids

    assert [str(tab["props"]["label"]) for tab in tab_components] == [
        str(translated("voice.tab")),
        str(translated("synthesis.tab")),
        str(translated("transcription.tab")),
    ]
    voice_tab_ids = descendant_ids(tabs_node["children"][0])
    synthesis_tab_ids = descendant_ids(tabs_node["children"][1])
    transcription_tab_ids = descendant_ids(tabs_node["children"][2])
    voice_labels = {
        str(components[component_id]["props"].get("label"))
        for component_id in voice_tab_ids
    }
    synthesis_labels = {
        str(components[component_id]["props"].get("label"))
        for component_id in synthesis_tab_ids
    }
    transcription_labels = {
        str(components[component_id]["props"].get("label"))
        for component_id in transcription_tab_ids
    }
    assert {
        str(translated("voice.name.label")),
        str(translated("voice.reference.label")),
        str(translated("voice.preview.label")),
        str(translated("voice.example.label")),
    } <= voice_labels
    assert {
        str(translated("synthesis.text.label")),
        str(translated("synthesis.name.label")),
        str(translated("synthesis.files.label")),
        str(translated("synthesis.voice.label")),
        str(translated("synthesis.language.label")),
        str(translated("synthesis.format.label")),
        str(translated("synthesis.temperature.label")),
        str(translated("synthesis.top_p.label")),
    } <= synthesis_labels
    sampling_fields = [
        components[component_id]
        for component_id in synthesis_tab_ids
        if str(components[component_id]["props"].get("label")) in {
            str(translated("synthesis.temperature.label")),
            str(translated("synthesis.top_p.label")),
        }
    ]
    assert len(sampling_fields) == 2
    assert all(field["type"] == "textbox" and field["props"]["value"] == "" for field in sampling_fields)
    assert any(
        all(field["id"] in dependency["inputs"] for field in sampling_fields)
        for dependency in config["dependencies"]
    )
    chunk_fields = [
        components[component_id]
        for component_id in synthesis_tab_ids
        if str(components[component_id]["props"].get("label")) in {
            str(translated("synthesis.min_chunk.label")),
            str(translated("synthesis.max_chunk.label")),
        }
    ]
    assert {field["props"]["value"] for field in chunk_fields} == {"400", "600"}
    assert any(
        all(field["id"] in dependency["inputs"] for field in chunk_fields)
        for dependency in config["dependencies"]
    )
    assert {
        str(translated("transcription.audio.label")),
        str(translated("transcription.result.label")),
    } <= transcription_labels
    notice = next(
        components[component_id]
        for component_id in voice_tab_ids
        if components[component_id]["type"] == "html"
        and str(components[component_id]["props"].get("value"))
        == language_message(translated("voice.consent"))
    )
    german_notice = CATALOG["de"]["voice.consent"]
    english_notice = CATALOG["en"]["voice.consent"]
    assert "illegal" in german_notice
    for wort in (
        "Persoenlichkeitsrechte",
        "moralisch hoechst verwerflich",
        "ausdruecklich zugestimmt",
        "Oeffentlich zugaengliche Aufnahmen sind keine Einwilligung",
    ):
        assert real_spelling(wort) in german_notice
    assert "illegal" in english_notice
    assert "explicitly consented" in english_notice
    name_field = next(
        component_id for component_id in voice_tab_ids
        if str(components[component_id]["props"].get("label"))
        == str(translated("voice.name.label"))
    )
    create_button = next(
        component_id for component_id in voice_tab_ids
        if components[component_id]["type"] == "button"
        and str(components[component_id]["props"].get("value"))
        == str(translated("button.voice.create"))
    )
    voice_children = tabs_node["children"][0]["children"]

    def voice_child_index(component_id):
        return next(
            index for index, child in enumerate(voice_children)
            if component_id in descendant_ids(child)
        )

    assert voice_child_index(name_field) < voice_child_index(notice["id"])
    assert voice_child_index(notice["id"]) < voice_child_index(create_button)
    assert all(
        notice["id"] not in dependency["inputs"] + dependency["outputs"]
        for dependency in config["dependencies"]
    )
    status = next(
        component for component in components.values()
        if component["type"] == "html"
        and component["props"].get("value")
        == language_message(translated("app.loading"))
    )
    status_row = next(
        node for node in config["layout"]["children"]
        if any(child["id"] == status["id"] for child in node.get("children", []))
    )
    assert status["id"] not in descendant_ids(tabs_node)
    root_child_ids = [child["id"] for child in config["layout"]["children"]]
    assert root_child_ids.index(status_row["id"]) < root_child_ids.index(tabs["id"])


def test_gradio_synthesis_requires_selected_voice(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()

    submitted = asyncio.run(
        ui_callback(ui, "submit_synthesis_ui")(
            "Ein Beispieltext.",
            "Beispiel",
            None,
            None,
            None,
            "wav",
            None, None, "400", "600",
        )
    )

    assert normalize_i18n(submitted) == (
        "",
        translated("synthesis.voice_missing"),
        gr.skip(),
        gr.skip(),
        gr.skip(),
    )


def test_gradio_synthesis_rejects_text_over_byte_limit(tmp_path):
    async def unused_synthesis(*args):
        raise AssertionError("Oversized text must be rejected before submission")

    async def unused_upload(*args):
        raise AssertionError("Voice upload is not expected")

    callbacks = create_ui_callbacks(
        FastAPI(),
        tmp_path,
        unused_upload,
        unused_synthesis,
        lambda: True,
    )
    oversized_text = "ä" * (MAX_TEXT_BYTES // 2 + 1)

    submitted = asyncio.run(
        callbacks[1](
            oversized_text,
            "Beispiel",
            None,
            "test-voice",
            None,
            "wav",
            None, None, "400", "600",
        )
    )

    assert normalize_i18n(submitted) == (
        "",
        translated("synthesis.text_too_large"),
        gr.skip(),
        gr.skip(),
        gr.skip(),
    )


def test_gradio_synthesis_rejects_too_many_files_before_reading(tmp_path):
    async def unused_synthesis(*args):
        raise AssertionError("Invalid file count must be rejected before submission")

    async def unused_upload(*args):
        raise AssertionError("Voice upload is not expected")

    callbacks = create_ui_callbacks(
        FastAPI(),
        tmp_path,
        unused_upload,
        unused_synthesis,
        lambda: True,
    )
    submitted = asyncio.run(
        callbacks[1](
            "",
            "",
            [str(tmp_path / f"chapter-{index}.txt") for index in range(MAX_SYNTHESIS_FILES + 1)],
            "test-voice",
            None,
            "wav",
            None, None, "400", "600",
        )
    )
    message = translated("synthesis.too_many_files") + str(MAX_SYNTHESIS_FILES)

    assert normalize_i18n(submitted) == ("", message, gr.skip(), gr.skip(), gr.skip())


def test_gradio_synthesis_checks_combined_file_size_before_reading(
    tmp_path,
    monkeypatch,
):
    async def unused_synthesis(*args):
        raise AssertionError("Oversized upload must be rejected before submission")

    async def unused_upload(*args):
        raise AssertionError("Voice upload is not expected")

    first = tmp_path / "chapter-one.txt"
    first.write_text("Small chapter", encoding="utf-8")
    second = tmp_path / "chapter-two.txt"
    with second.open("wb") as file:
        file.truncate(MAX_TEXT_BYTES)

    def reject_read_bytes(self):
        raise AssertionError("Files must not be read before aggregate size validation")

    monkeypatch.setattr(Path, "read_bytes", reject_read_bytes)
    callbacks = create_ui_callbacks(
        FastAPI(),
        tmp_path,
        unused_upload,
        unused_synthesis,
        lambda: True,
    )

    submitted = asyncio.run(
        callbacks[1](
            "",
            "",
            [str(first), str(second)],
            "test-voice",
            None,
            "wav",
            None, None, "400", "600",
        )
    )
    message = translated("synthesis.upload_too_large")

    assert normalize_i18n(submitted) == ("", message, gr.skip(), gr.skip(), gr.skip())


def test_gradio_synthesis_reports_unreadable_text_file(tmp_path):
    async def unused_synthesis(*args):
        raise AssertionError("Unreadable file must not be submitted")

    async def unused_upload(*args):
        raise AssertionError("Voice upload is not expected")

    callbacks = create_ui_callbacks(
        FastAPI(),
        tmp_path,
        unused_upload,
        unused_synthesis,
        lambda: True,
    )

    submitted = asyncio.run(
        callbacks[1](
            "",
            "",
            [str(tmp_path / "missing.txt")],
            "test-voice",
            None,
            "wav",
            None, None, "400", "600",
        )
    )

    assert normalize_i18n(submitted) == (
        "",
        translated("synthesis.file_check_failed"),
        gr.skip(),
        gr.skip(),
        gr.skip(),
    )


def test_gradio_synthesis_preserves_uploaded_file_order_and_content(tmp_path):
    captured = {}

    async def accept_synthesis(items, voice, language, output_format, **kwargs):
        captured["items"] = [
            (
                item.name,
                item.filename,
                await read_all(item.read_chunk),
            )
            for item in items
        ]
        captured["voice"] = voice
        captured["language"] = language
        captured["output_format"] = output_format
        captured["chunk_sizes"] = kwargs
        return {"id": "job-123"}

    async def unused_upload(*args):
        raise AssertionError("Voice upload is not expected")

    async def read_all(reader):
        chunks = []
        while chunk := await reader(4):
            chunks.append(chunk)
        return b"".join(chunks)

    first = tmp_path / "chapter-one.txt"
    second = tmp_path / "chapter-two.PDF"
    third = tmp_path / "chapter-three.epub"
    first.write_bytes("Erstes Kapitel".encode("utf-8"))
    second.write_bytes(b"PDF source")
    third.write_bytes(b"EPUB source")
    callbacks = create_ui_callbacks(
        FastAPI(),
        tmp_path,
        unused_upload,
        accept_synthesis,
        lambda: True,
    )

    submitted = asyncio.run(
        callbacks[1](
            "",
            "",
            [str(first), str(second), str(third)],
            "test-voice",
            "de",
            "wav",
            None, None, "400", "600",
        )
    )

    assert normalize_i18n(submitted) == (
        "job-123",
        translated("synthesis.accepted"),
        gr.update(value=translated("button.synthesis"), interactive=False),
        gr.update(value=translated("button.voice.create"), interactive=False),
        gr.update(value=translated("button.transcribe"), interactive=False),
    )
    assert captured == {
        "items": [
            ("chapter-one", "chapter-one.txt", "Erstes Kapitel".encode("utf-8")),
            ("chapter-two", "chapter-two.PDF", b"PDF source"),
            ("chapter-three", "chapter-three.epub", b"EPUB source"),
        ],
        "voice": "test-voice",
        "language": "de",
        "output_format": "wav",
        "chunk_sizes": {"min_chunk_chars": "400", "max_chunk_chars": "600"},
    }


@pytest.mark.parametrize(("temperature", "top_p", "expected"), [
    ("", " ", {}),
    ("0.7", "", {"temperature": 0.7}),
    ("", "0", {"top_p": 0.0}),
    ("0.7", "1", {"temperature": 0.7, "top_p": 1.0}),
])
def test_gradio_synthesis_passes_only_supplied_sampling(tmp_path, temperature, top_p, expected):
    captured = []

    async def accept_synthesis(*args, **kwargs):
        captured.append(kwargs)
        return {"id": "job-123"}

    callbacks = create_ui_callbacks(
        FastAPI(), tmp_path, None, accept_synthesis, lambda: True,
    )
    submitted = asyncio.run(callbacks[1](
        "A sentence.", "Chapter", None, "voice", "de", "wav", temperature, top_p, "400", "600",
    ))
    assert submitted[0] == "job-123"
    assert captured == [{"min_chunk_chars": "400", "max_chunk_chars": "600", **expected}]


def test_gradio_synthesis_passes_changed_chunk_sizes(tmp_path):
    captured = []

    async def accept_synthesis(*args, **kwargs):
        captured.append(kwargs)
        return {"id": "job-123"}

    callbacks = create_ui_callbacks(FastAPI(), tmp_path, None, accept_synthesis, lambda: True)
    submitted = asyncio.run(callbacks[1](
        "A sentence.", "Chapter", None, "voice", "de", "wav", "", "", "700", "1200",
    ))
    assert submitted[0] == "job-123"
    assert captured == [{"min_chunk_chars": "700", "max_chunk_chars": "1200"}]


@pytest.mark.parametrize(("minimum", "maximum", "code"), [
    ("", "600", "invalid_min_chunk_chars"),
    ("0", "600", "invalid_min_chunk_chars"),
    ("2.5", "600", "invalid_min_chunk_chars"),
    ("400", "-1", "invalid_max_chunk_chars"),
    ("600", "600", "invalid_chunk_range"),
    ("700", "600", "invalid_chunk_range"),
])
def test_gradio_synthesis_rejects_invalid_chunk_sizes(tmp_path, minimum, maximum, code):
    async def unused_synthesis(*args, **kwargs):
        raise AssertionError("Invalid input must not start a job")

    callbacks = create_ui_callbacks(
        FastAPI(), tmp_path, None, unused_synthesis, lambda: True,
    )
    submitted = asyncio.run(callbacks[1](
        "", "", [str(tmp_path / "missing.txt")], "voice", "de", "wav",
        None, None, minimum, maximum,
    ))
    assert submitted[0] == ""
    assert normalize_i18n(submitted[1]) == translated(f"error.{code}")


@pytest.mark.parametrize(("temperature", "top_p", "code"), [
    ("0", "", "invalid_temperature"),
    ("", "NaN", "invalid_top_p"),
])
def test_gradio_synthesis_reports_invalid_sampling_before_reading_files(
    tmp_path, temperature, top_p, code,
):
    async def unused_synthesis(*args, **kwargs):
        raise AssertionError("Invalid input must not start a job")

    callbacks = create_ui_callbacks(
        FastAPI(), tmp_path, None, unused_synthesis, lambda: True,
    )
    submitted = asyncio.run(callbacks[1](
        "", "", [str(tmp_path / "missing.txt")], "voice", "de", "wav", temperature, top_p, "400", "600",
    ))
    assert submitted[0] == ""
    assert normalize_i18n(submitted[1]) == translated(f"error.{code}")


def test_gradio_refresh_reports_invalid_voice_profiles(tmp_path):
    broken_profile = tmp_path / "voices" / "broken-voice"
    broken_profile.mkdir(parents=True)
    app = create_app(tmp_path)
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()

    refreshed = asyncio.run(
        ui_callback(ui, "refresh_voice_ui")("", None, None, {})
    )

    assert refreshed[2].startswith(str(translated("status.voice_catalog_invalid")))
    assert refreshed[2].endswith("broken-voice")
    assert refreshed[8]["choices"] == []
    assert refreshed[8]["value"] is None
    assert refreshed[9]["choices"] == []
    assert refreshed[9]["value"] is None


def test_gradio_refresh_shows_progress_and_skips_unchanged_updates(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()

    async def refresh_active_job():
        job = await app.state.jobs.reserve("synthesis")
        await app.state.jobs.update(
            job["id"],
            "synthesizing",
            total=3,
            completed=1,
        )
        return await ui_callback(ui, "refresh_voice_ui")("", None, None, {})

    refreshed = asyncio.run(refresh_active_job())

    assert refreshed[14] == translated("app.active.synthesis_progress") + "1/3"
    assert refreshed[3] == translated("status.synthesis_progress_waiting") + "1/3"
    assert refreshed[5]["interactive"] is False
    assert refreshed[6]["interactive"] is True
    assert refreshed[7]["interactive"] is False
    unchanged = asyncio.run(
        ui_callback(ui, "refresh_voice_ui")(
            refreshed[0],
            refreshed[8]["value"],
            refreshed[9]["value"],
            refreshed[10],
        )
    )
    assert unchanged == (gr.skip(),) * len(unchanged)


def test_gradio_voice_refresh_shows_creation_progress(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()

    async def refresh_active_voice_job():
        job = await app.state.jobs.reserve("voice")
        await app.state.jobs.update(
            job["id"],
            "creating_voice",
            total=1,
        )
        return await ui_callback(ui, "refresh_voice_ui")("", None, None, {})

    refreshed = asyncio.run(refresh_active_voice_job())

    assert refreshed[2] == (
        translated("status.voice_progress") + "0/1"
    )


def test_gradio_streams_job_updates_and_refreshes_output_library_on_success(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()

    async def exercise():
        job = await app.state.jobs.reserve("synthesis")
        await app.state.jobs.finish(
            job["id"],
            "completed",
            result={
                "files": [
                    {
                        "state": "completed",
                        "name": "chapter.wav",
                        "format": "wav",
                        "chunks": 1,
                    },
                ],
            },
        )
        stream = ui_callback(ui, "stream_job_ui")
        updates = [
            update
            async for update in stream(job["id"], None, None)
        ]
        return job, updates

    job, updates = asyncio.run(exercise())

    assert len(updates) == 1
    assert updates[0][3] == (
        translated("status.synthesis_outputs")
        + "[chapter.wav](/api/v1/output/chapter.wav)"
    )
    assert updates[0][15] == job["id"]


def test_gradio_job_stream_delivers_progress_and_failure(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    stream = ui_callback(ui, "stream_job_ui")

    async def exercise():
        job = await app.state.jobs.reserve("synthesis")
        updates = stream(job["id"], None, None)
        initial = await anext(updates)
        await app.state.jobs.update(
            job["id"],
            "synthesizing",
            total=3,
            completed=0,
        )
        waiting = await anext(updates)
        await app.state.jobs.update(
            job["id"],
            "synthesizing",
            total=3,
            completed=2,
            estimated_remaining_seconds=125.1,
        )
        progress = await anext(updates)
        await app.state.jobs.finish(
            job["id"],
            "failed",
            error="worker failed",
        )
        failed = await anext(updates)
        with pytest.raises(StopAsyncIteration):
            await anext(updates)
        return initial, waiting, progress, failed, app.state.jobs._subscribers

    initial, waiting, progress, failed, subscribers = asyncio.run(exercise())

    assert initial[3] == translated("status.synthesis_progress_waiting") + "0/?"
    assert waiting[3] == translated("status.synthesis_progress_waiting") + "0/3"
    assert progress[3] == (
        translated("status.synthesis_progress") + "2/3 · 00:02:06"
    )
    assert failed[3] == translated("status.synthesis_failed") + "worker failed"
    assert str(progress[5]["value"]) == str(failed[5]["value"]) == translated("button.voice.create")
    assert str(progress[7]["value"]) == str(failed[7]["value"]) == translated("button.synthesis")
    assert initial[6]["interactive"] is True
    assert failed[5]["interactive"] is True
    assert failed[6]["interactive"] is False
    assert failed[7]["interactive"] is True
    assert failed[14] == ""
    assert subscribers == {}


def test_gradio_job_stream_cleans_up_after_disconnect(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    stream = ui_callback(ui, "stream_job_ui")

    async def exercise():
        job = await app.state.jobs.reserve("voice")
        updates = stream(job["id"], None, None)
        await anext(updates)
        await updates.aclose()
        return app.state.jobs._subscribers

    assert asyncio.run(exercise()) == {}


def test_gradio_job_stream_without_job_preserves_all_outputs(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    stream = ui_callback(ui, "stream_job_ui")

    async def exercise():
        return [update async for update in stream("", None, None)]

    assert asyncio.run(exercise()) == [(gr.skip(),) * 16]


def test_gradio_has_no_timer_and_streams_each_job_type(tmp_path):
    app = create_app(tmp_path)
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    config = ui.get_config_file()

    assert all(
        component["type"] != "timer"
        for component in config["components"]
    )
    synthesis_tab = next(
        component
        for component in config["components"]
        if component["type"] == "tabitem"
        and str(component["props"].get("label")) == str(translated("synthesis.tab"))
    )
    assert synthesis_tab["props"]["render_children"] is True
    output_refresh = next(
        component
        for component in config["components"]
        if component["type"] == "textbox"
        and component["props"].get("visible") is False
    )
    library_refresh_events = [
        dependency
        for dependency in config["dependencies"]
        if "output-library.js" in (dependency.get("js") or "")
    ]
    assert {
        target[1]
        for dependency in library_refresh_events
        for target in dependency["targets"]
    } == {"change", "then"}
    assert any(
        str(target[0]) == str(output_refresh["id"]) and target[1] == "change"
        for dependency in library_refresh_events
        for target in dependency["targets"]
    )
    assert sum(
        function.fn is not None and function.fn.__name__ == "stream_job_ui"
        for function in ui.fns.values()
    ) == 4


def test_gradio_submission_respects_shared_busy_job_slot(tmp_path):
    app = create_app(tmp_path, FakeVoiceProfiles())
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(b"audio")

    async def submit_while_busy():
        await app.state.jobs.reserve("voice")
        return await ui_callback(ui, "submit_voice_ui")(
            str(audio_path),
            "Teststimme",
        )

    submitted = asyncio.run(submit_while_busy())

    assert submitted[0] == ""
    assert str(submitted[1]) == translated("error.busy")
    assert submitted[2] == gr.skip()
    assert submitted[3] == gr.skip()
    assert submitted[4] == gr.skip()
