import json
from pathlib import Path
import shutil
import subprocess
import wave

import numpy as np
import pytest

from hoerbuchgenerator.audio_id3 import ALBUM, GENRE, REPO_URL
from hoerbuchgenerator.synthesis import (
    PAUSE_BETWEEN_CHUNKS_SECONDS,
    PAUSE_BETWEEN_PARAGRAPHS_SECONDS,
    SynthesisError,
    _chunks_with_pauses as prepare_chunks,
    synthesize_file as synthesize_file_with_limits,
)

SKIP_ROUNDTRIP = not shutil.which("ffmpeg") or not shutil.which("ffprobe")


def _chunks_with_pauses(text):
    return prepare_chunks(text, 1, 13)


def synthesize_file(*args, **kwargs):
    return synthesize_file_with_limits(
        *args, min_chunk_chars=1, max_chunk_chars=13, **kwargs,
    )


class FakeSynthesizer:
    def __init__(self):
        self.chunks = []

    def synthesize_chunk(self, *, voice_dir, text, language, destination):
        self.chunks.append((text, language))
        samples = (np.sin(np.arange(2400) / 10) * 0.1 * 32767).astype("<i2")
        with wave.open(str(destination), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(24_000)
            output.writeframes(samples.tobytes())


def create_voice(tmp_path):
    voice_dir = tmp_path / "voices" / "test_voice"
    voice_dir.mkdir(parents=True)
    (voice_dir / "metadata.json").write_text(
        json.dumps({"language": "de"}),
        encoding="utf-8",
    )
    (voice_dir / "voice-prompt.npz").write_bytes(b"prompt")
    return voice_dir


def test_chunks_preserve_sentence_and_paragraph_pause_boundaries():
    chunks = _chunks_with_pauses("Erster Satz. Zweiter Satz.\n\nNeuer Absatz.")

    assert [text for text, _ in chunks] == [
        "Erster Satz.",
        "Zweiter Satz.",
        "Neuer Absatz.",
    ]
    assert chunks[0][1] == PAUSE_BETWEEN_CHUNKS_SECONDS
    assert chunks[1][1] == PAUSE_BETWEEN_PARAGRAPHS_SECONDS
    assert chunks[2][1] == 0
    assert all("\r" not in text and "\n" not in text for text, _ in chunks)
    assert PAUSE_BETWEEN_CHUNKS_SECONDS < PAUSE_BETWEEN_PARAGRAPHS_SECONDS


def test_chunks_do_not_split_abbreviations_or_dates():
    chunks = _chunks_with_pauses(
        "Prof. Weber kam am 12. Mai. Er sah z. B. Anna.\n\n"
        "Am 3. Okt. 2026 ging es weiter."
    )

    assert chunks == [
        ("Prof. Weber kam am 12. Mai.", PAUSE_BETWEEN_CHUNKS_SECONDS),
        ("Er sah z. B. Anna.", PAUSE_BETWEEN_PARAGRAPHS_SECONDS),
        ("Am 3. Okt. 2026 ging es weiter.", 0.0),
    ]


def test_long_sentence_with_abbreviation_is_not_split():
    text = "Prof. Weber sagt " + "Wort " * 140 + "am 12. Mai."
    chunks = _chunks_with_pauses(text)

    assert chunks == [(text, 0.0)]


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_chunks_ignore_wrapped_lines_and_remove_line_breaks(line_break):
    wrapped = f"Erster Satz{line_break}wird fortgesetzt. Zweiter Satz."
    expected = _chunks_with_pauses(
        "Erster Satz wird fortgesetzt. Zweiter Satz."
    )

    chunks = _chunks_with_pauses(wrapped)

    assert chunks == expected
    assert all("\r" not in text and "\n" not in text for text, _ in chunks)
    assert chunks[0][1] == PAUSE_BETWEEN_CHUNKS_SECONDS


def test_synthesis_publishes_valid_wav_and_cleans_chunks(tmp_path):
    qwen = FakeSynthesizer()
    output_dir = tmp_path / "output"
    work_dir = tmp_path / "work"

    result = synthesize_file(
        qwen,
        create_voice(tmp_path),
        "Ein kurzer Text fuer die Synthese.",
        "Kapitel Eins",
        output_dir,
        "wav",
        work_dir,
    )

    assert result == {"name": "kapitel_eins.wav", "format": "wav", "chunks": 1}
    with wave.open(str(output_dir / "kapitel_eins.wav"), "rb") as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 24_000
    assert qwen.chunks == [("Ein kurzer Text fuer die Synthese.", "German")]
    assert not list(work_dir.iterdir())
    assert list(output_dir.iterdir()) == [output_dir / "kapitel_eins.wav"]


def test_synthesis_sends_linebreak_free_chunks_to_qwen(tmp_path):
    qwen = FakeSynthesizer()

    synthesize_file(
        qwen,
        create_voice(tmp_path),
        "Ein mehrzeiliger\nText bleibt\r\nzusammen.",
        "Mehrzeiliger Text",
        tmp_path / "output",
        "wav",
        tmp_path / "work",
    )

    assert qwen.chunks == [("Ein mehrzeiliger Text bleibt zusammen.", "German")]
    assert all("\r" not in text and "\n" not in text for text, _ in qwen.chunks)


def test_long_synthetic_book_reports_chunk_progress_and_preserves_paragraph_pauses(
    tmp_path,
):
    qwen = FakeSynthesizer()
    paragraphs = [
        f"Absatz {index} enthaelt einen eigenen synthetischen Testsatz."
        for index in range(12)
    ]
    text = "\n\n".join(paragraphs)
    progress = []
    output_dir = tmp_path / "output"
    work_dir = tmp_path / "work"

    result = synthesize_file(
        qwen,
        create_voice(tmp_path),
        text,
        "Langes Testbuch",
        output_dir,
        "wav",
        work_dir,
        progress=progress.append,
    )

    assert result == {
        "name": "langes_testbuch.wav",
        "format": "wav",
        "chunks": len(paragraphs),
    }
    assert [chunk[0] for chunk in qwen.chunks] == paragraphs
    assert progress == list(range(1, len(paragraphs) + 1))
    with wave.open(str(output_dir / "langes_testbuch.wav"), "rb") as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 24_000
        assert audio.getnframes() >= round(
            24_000
            * (
                len(paragraphs) * 0.1
                + (len(paragraphs) - 1) * 0.7
            )
        )
    assert not list(work_dir.iterdir())
    assert list(output_dir.iterdir()) == [output_dir / "langes_testbuch.wav"]


def test_synthesis_failure_does_not_publish_partial_output(tmp_path):
    class FailedSynthesizer:
        def synthesize_chunk(self, **kwargs):
            raise RuntimeError("worker failed")

    output_dir = tmp_path / "output"
    work_dir = tmp_path / "work"
    with pytest.raises(RuntimeError, match="worker failed"):
        synthesize_file(
            FailedSynthesizer(),
            create_voice(tmp_path),
            "Ein kurzer Text.",
            "Kapitel",
            output_dir,
            "wav",
            work_dir,
        )

    assert not output_dir.exists() or not list(output_dir.iterdir())
    assert not list(work_dir.iterdir())


def test_synthesis_creates_decodable_mp3(tmp_path):
    qwen = FakeSynthesizer()
    output_dir = tmp_path / "output"
    work_dir = tmp_path / "work"

    result = synthesize_file(
        qwen,
        create_voice(tmp_path),
        "Ein kurzer MP3-Test.",
        "Kapitel-Zwei",
        output_dir,
        "mp3",
        work_dir,
    )

    assert result["name"] == "kapitel-zwei.mp3"
    assert (output_dir / "kapitel-zwei.mp3").stat().st_size > 0
    assert not list(work_dir.glob("*.wav"))


def test_synthesis_rejects_duplicate_destination(tmp_path):
    voice_dir = create_voice(tmp_path)
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    (output_dir / "kapitel.wav").write_bytes(b"existing")

    with pytest.raises(SynthesisError, match="existiert bereits"):
        synthesize_file(
            FakeSynthesizer(),
            voice_dir,
            "Ein kurzer Text.",
            "Kapitel",
            output_dir,
            "wav",
            tmp_path / "work",
        )

    assert (output_dir / "kapitel.wav").read_bytes() == b"existing"


def create_voice_with_name(tmp_path, name):
    """Stimmprofil mit Anzeigename; der Anzeigename wird der Interpret."""
    voice_dir = create_voice(tmp_path)
    metadata = json.loads((voice_dir / "metadata.json").read_text(encoding="utf-8"))
    metadata["name"] = name
    (voice_dir / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    return voice_dir


def read_tags(path):
    """Tags lesen; ohne ID3-Header ist das Ergebnis eine leere Zuordnung."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_format",
            "-show_entries", "format_tags", "-of", "json", str(path),
        ],
        check=False,
        capture_output=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr.decode("utf-8", "replace"))
    return json.loads(result.stdout.decode("utf-8"))["format"].get("tags", {})


@pytest.mark.skipif(SKIP_ROUNDTRIP, reason="FFmpeg und FFprobe werden für die Rundlauf-Tests benötigt")
def test_mp3_ausgabe_erhaelt_die_festgelegten_tags(tmp_path):
    voice_dir = create_voice_with_name(tmp_path, "Meine Stimme")
    output_dir = tmp_path / "output"

    result = synthesize_file(
        FakeSynthesizer(),
        voice_dir,
        "Ein kurzer Text fuer die Synthese.",
        "Mördersommer",
        output_dir,
        "mp3",
        tmp_path / "work",
    )

    # Der Dateiname bleibt der Slug; der Titel ist der Anzeigename.
    assert result["name"] == "moerdersommer.mp3"
    tags = read_tags(output_dir / result["name"])
    assert tags["title"] == "Mördersommer"
    assert tags["artist"] == "Meine Stimme"
    assert tags["album"] == ALBUM
    assert tags["genre"] == GENRE
    assert tags["comment"] == REPO_URL


@pytest.mark.skipif(SKIP_ROUNDTRIP, reason="FFmpeg und FFprobe werden für die Rundlauf-Tests benötigt")
def test_wav_ausgabe_erhaelt_keine_tags(tmp_path):
    output_dir = tmp_path / "output"

    result = synthesize_file(
        FakeSynthesizer(),
        create_voice_with_name(tmp_path, "Meine Stimme"),
        "Ein kurzer Text fuer die Synthese.",
        "Kapitel Eins",
        output_dir,
        "wav",
        tmp_path / "work",
    )

    assert read_tags(output_dir / result["name"]) == {}


@pytest.mark.skipif(SKIP_ROUNDTRIP, reason="FFmpeg und FFprobe werden für die Rundlauf-Tests benötigt")
def test_fehlt_der_anzeigename_oder_der_titel_wird_der_ersatz_benutzt(tmp_path):
    # Ein Profil ohne Anzeigename: der Stimm-Slug tritt an seine Stelle.
    output_dir = tmp_path / "output"

    result = synthesize_file(
        FakeSynthesizer(),
        create_voice(tmp_path),
        "Ein kurzer Text fuer die Synthese.",
        "Kapitel Eins",
        output_dir,
        "mp3",
        tmp_path / "work",
    )

    tags = read_tags(output_dir / result["name"])
    assert tags["artist"] == "test_voice"
    assert tags["title"] == "Kapitel Eins"
