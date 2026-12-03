"""Feste ID3-Felder für erzeugte MP3-Dateien.

Die Schreibseite wird ohne zusätzliche Bibliothek geprüft: die Datei wird mit ffmpeg
geschrieben und mit ffprobe gelesen. Fehlen diese Werkzeuge, werden die Lesen-Tests
übersprungen; die reinen Hilfsfunktion-Tests laufen immer.
"""

import json
import shutil
import subprocess
import wave

import pytest

from hoerbuchgenerator import audio_id3
from hoerbuchgenerator.audio_id3 import (
    ALBUM,
    GENRE,
    MAX_TAG_CHARS,
    REPO_URL,
    build_tag_arguments,
    build_tags,
    clean_tag_value,
)
from hoerbuchgenerator.synthesis import _convert_mp3

SKIP_ROUNDTRIP = not shutil.which("ffmpeg") or not shutil.which("ffprobe")
TAG_KEYS = ("title", "artist", "album", "genre", "comment")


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


def pairs(arguments):
    """Die Argumentpaare `-metadata` und `schluessel=wert` als Zuordnung lesen."""
    return {entry.split("=", 1)[0]: entry.split("=", 1)[1] for entry in arguments[1::2]}


def make_wav(path, seconds=1.0):
    """Kurzes WAV mit Stillen, damit ffmpeg eine gültige MP3 daraus macht."""
    frames = int(seconds * 24_000)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24_000)
        audio.writeframes(bytes(frames * 2))
    return path


def test_build_tag_arguments_liefert_die_festgelegten_felder():
    tags = {
        "title": "Mördersommer",
        "artist": "Meine Stimme",
        "album": ALBUM,
        "genre": GENRE,
        "comment": REPO_URL,
    }
    arguments = build_tag_arguments(tags)

    assert arguments[0::2] == ["-metadata"] * len(TAG_KEYS)
    assert [entry.split("=", 1)[0] for entry in arguments[1::2]] == list(TAG_KEYS)
    assert pairs(arguments) == {
        "title": "Mördersommer",
        "artist": "Meine Stimme",
        "album": ALBUM,
        "genre": GENRE,
        "comment": REPO_URL,
    }


def test_build_tag_arguments_laesst_leere_werte_weg():
    tags = {"title": "Titel", "artist": "", "album": ALBUM, "genre": None, "comment": REPO_URL}

    assert pairs(build_tag_arguments(tags)) == {"title": "Titel", "album": ALBUM, "comment": REPO_URL}


def test_build_tag_arguments_erhaelt_zuweisung_als_alleiniges_argument():
    # Ein Wert mit führenden Bindestrichen darf nicht als ffmpeg-Option gelesen werden.
    arguments = build_tag_arguments({"title": "-2 dBTP"})

    assert arguments == ["-metadata", "title=-2 dBTP"]
    assert arguments[1] == "title=-2 dBTP"


def test_feste_werte_sind_vorgegeben():
    assert ALBUM == "unknown"
    assert GENRE == "Audiobook"
    assert REPO_URL == "https://github.com/NoobArnoNyhm/Hoerbuchgenerator"
    assert MAX_TAG_CHARS == 255


def test_clean_tag_value_entfernt_steuerzeichen_und_kuerzt():
    assert clean_tag_value(None) == ""
    assert clean_tag_value("  Titel   mit  Steuerzeichen \x00 \x1f ") == "Titel mit Steuerzeichen"
    assert clean_tag_value("Titel\nmit\tUmbruch") == "Titel mit Umbruch"
    assert clean_tag_value("a" * 300) == "a" * MAX_TAG_CHARS


def test_build_tags_verwendet_anzeigenamen_und_fallt_auf_slug_zurueck():
    assert build_tags(title="Mördersommer", artist="Meine Stimme")["title"] == "Mördersommer"

    # Der Titel ist der Anzeigename, nicht der Slug; der Slug dient nur als Ersatz.
    fallback = build_tags(
        title=None,
        artist=None,
        title_fallback="moerdersommer",
        artist_fallback="test_voice",
    )
    assert fallback["title"] == "moerdersommer"
    assert fallback["artist"] == "test_voice"

    # Ein vorhandener Anzeigename hat Vorrang vor dem Ersatz.
    prioritaet = build_tags(
        title="Anzeigename",
        artist="Stimmenname",
        title_fallback="slug",
        artist_fallback="slug",
    )
    assert prioritaet["title"] == "Anzeigename"
    assert prioritaet["artist"] == "Stimmenname"


def test_build_tags_gibt_nur_die_festgelegten_schluessel():
    tags = build_tags(title="Titel", artist=None)

    # Ein leeres Feld wird nicht geschrieben; es fehlt in der Zuordnung.
    assert set(tags) == {"title", "album", "genre", "comment"}
    assert tags["title"] == "Titel"
    assert tags["album"] == ALBUM
    assert tags["genre"] == GENRE
    assert tags["comment"] == REPO_URL


def test_es_gibt_keine_offentliche_lese_oder_aenderfunktion():
    # Die Schreibseite ist bewusst klein: nur die festen Werte und die Hilfsfunktionen.
    names = {name for name in dir(audio_id3) if not name.startswith("_")}

    assert names == {
        "ALBUM",
        "GENRE",
        "MAX_TAG_CHARS",
        "REPO_URL",
        "TAG_KEYS",
        "build_tag_arguments",
        "build_tags",
        "clean_tag_value",
    }


@pytest.mark.skipif(SKIP_ROUNDTRIP, reason="FFmpeg und FFprobe werden für die Rundlauf-Tests benötigt")
def test_rundlauf_liest_die_festgelegten_tags(tmp_path):
    destination = tmp_path / "ausgabe.mp3"
    _convert_mp3(make_wav(tmp_path / "quelle.wav"), destination, build_tags(title="Mördersommer", artist="Meine Stimme"))

    tags = read_tags(destination)
    assert tags["title"] == "Mördersommer"
    assert tags["artist"] == "Meine Stimme"
    assert tags["album"] == ALBUM
    assert tags["genre"] == GENRE
    assert tags["comment"] == REPO_URL
    # Die Felder stehen als ID3v2 im Kopf der Datei.
    assert destination.read_bytes().startswith(b"ID3")


@pytest.mark.skipif(SKIP_ROUNDTRIP, reason="FFmpeg und FFprobe werden für die Rundlauf-Tests benötigt")
def test_rundlauf_ohne_tags_liest_keine_felder(tmp_path):
    destination = tmp_path / "ohne-tags.mp3"
    _convert_mp3(make_wav(tmp_path / "quelle.wav"), destination)

    assert set(read_tags(destination)) <= {"encoder"}


@pytest.mark.skipif(SKIP_ROUNDTRIP, reason="FFmpeg und FFprobe werden für die Rundlauf-Tests benötigt")
def test_rundlauf_erhaelt_deutsche_wort_und_kuerzt_zu_lange_werte(tmp_path):
    destination = tmp_path / "wort.mp3"
    _convert_mp3(
        make_wav(tmp_path / "quelle.wav"),
        destination,
        build_tags(title="Grüße Mördersommer", artist="W" * 300),
    )

    tags = read_tags(destination)
    assert tags["title"] == "Grüße Mördersommer"
    assert len(tags["artist"]) == MAX_TAG_CHARS
