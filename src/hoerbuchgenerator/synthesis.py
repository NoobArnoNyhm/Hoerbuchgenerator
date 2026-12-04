"""Hörbuch aus Text und Stimmprofil erzeugen.

Ein Text wird in Absätze, Sätze und sprechbare Blöcke zerlegt; jeder Block wird
   einzeln gesprochen, normalisiert und zu einer Datei aneinandergereiht. Die Pausen
 zwischen Blöcken und Absätzen werden als stille Samples geschrieben, damit die
 Reihenfolge der Teile und ihre Pausen in einer Datei zusammenkommen.
"""

import json
import os
from pathlib import Path
import re
import subprocess
import wave
from typing import Callable
from uuid import uuid4

import numpy as np

from hoerbuchgenerator.audio_ffmpeg import normalize_audio
from hoerbuchgenerator.audio_id3 import build_tag_arguments, build_tags
from hoerbuchgenerator.audio_types import AudioError, TARGET_SAMPLE_RATE
from hoerbuchgenerator.naming import make_slug
from hoerbuchgenerator.output_catalog import OutputError
from hoerbuchgenerator.text import chunk_text, split_paragraphs
from hoerbuchgenerator.voice_profiles import QWEN_LANGUAGES


# Pause zwischen zwei Blöcken desselben Absatzes (in Sekunden).
PAUSE_BETWEEN_CHUNKS_SECONDS = 0.3
# Pause zwischen Absätzen ist länger, damit der Übergang als Absatzgrenze hörbar bleibt.
PAUSE_BETWEEN_PARAGRAPHS_SECONDS = 0.7
# Grenzen für Upload und Anzahl Dateien, damit eine einzelne Anfrage nicht unbegrenzt wächst.
MAX_TEXT_BYTES = 10 * 1024 * 1024
MAX_SYNTHESIS_FILES = 20


class SynthesisError(RuntimeError):
    """Fachlicher Fehler bei der Synthese."""


def _chunks_with_pauses(text: str, max_chars: int = 600) -> list[tuple[str, float]]:
    """Blöcke samt ihrer Pause ermitteln.

    Jeder Block merkt sich seinen Absatz, weil die Pause von der Absatzgrenze abhängt:
    innerhalb eines Absatzes die kürzere Pause, an der Absatzgrenze die längere. Der
    letzte Block bekommt keine Pause, weil hinter dem Hörbuchende nichts mehr folgt.
    """
    paragraphs = split_paragraphs(text)
    if not paragraphs:
        raise SynthesisError("Der Text darf nicht leer sein")

    tagged_chunks: list[tuple[str, int]] = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        for sentence in sentences:
            tagged_chunks.extend(
                (chunk, paragraph_index)
                for chunk in chunk_text(sentence, max_chars=max_chars)
            )

    index = 0
    while index < len(tagged_chunks) - 1:
        current, current_paragraph = tagged_chunks[index]
        following, following_paragraph = tagged_chunks[index + 1]
        if (
            len(current) < 5
            and len(current) + 1 + len(following) <= max_chars
        ):
            # Sehr kurze Reste werden mit dem folgenden Block verbunden. Der Absatz des
            # folgenden Blocks bleibt erhalten, damit die Pause zur richtigen Gruppe gehört.
            tagged_chunks[index:index + 2] = [
                (f"{current} {following}", following_paragraph)
            ]
        else:
            index += 1

    result: list[tuple[str, float]] = []
    for index, (chunk, paragraph_index) in enumerate(tagged_chunks):
        if index == len(tagged_chunks) - 1:
            pause = 0.0
        elif tagged_chunks[index + 1][1] != paragraph_index:
            pause = PAUSE_BETWEEN_PARAGRAPHS_SECONDS
        else:
            pause = PAUSE_BETWEEN_CHUNKS_SECONDS
        result.append((chunk, pause))
    return result


def _write_pcm(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    """Samples als PCM-WAV schreiben.

    Die Prüfung ist streng: ein leeres Array, ein mehrdimensionales Array oder nicht
    endliche Werte wären die Folge eines Modellfehlers. Werte außerhalb von -1.0 bis 1.0
    werden begrenzt, weil der Übergang in 16-Bit-Integer sonst zu Hörartefakten führt.
    """
    if (
        not isinstance(sample_rate, int)
        or sample_rate < 1
        or samples.ndim != 1
        or samples.size == 0
        or not np.issubdtype(samples.dtype, np.number)
        or not np.isfinite(samples).all()
    ):
        raise SynthesisError("Qwen lieferte ungueltige Audiodaten")
    # "<i2" ist explizit Little-Endian-16-Bit, damit der WAV-Kopf zum Inhalt passt.
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(sample_rate)
        target.writeframes(pcm.tobytes())


def _convert_mp3(source: Path, destination: Path, tags: dict[str, str] | None = None) -> None:
    """WAV nach MP3 konvertieren; ffmpeg wird mit festen, ruhigen Optionen aufgerufen.

    Mit Tags werden die fünf Felder als ID3v2-Header geschrieben. Ohne Tags bleibt der
    Aufruf unverändert. Die Ausgabeoptionen stehen nach dem Eingabepuffer und vor dem
    Ausgabepfad, weil sie nur die geschriebene Datei betreffen.
    """
    purpose = "MP3-Konvertierung mit ID3-Tag" if tags else "MP3-Konvertierung"
    command = [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source), "-map", "0:a:0", "-vn",
    ]
    if tags:
        # -map_metadata -1 verhindert, dass etwas aus einer Eingabedatei übernommen wird:
        # es landen nur die definierten Felder in der Datei.
        command.extend(["-map_metadata", "-1", "-id3v2_version", "3"])
        # Der Schlüssel und die Zuweisung sind jeweils ein eigenes Argument; die Zuweisung
        # bleibt ein Argument, damit ein Wert mit führender Bindestrich nicht als Option
        # gelesen wird.
        command.extend(build_tag_arguments(tags))
    command.extend(["-codec:a", "libmp3lame", "-q:a", "3", str(destination)])
    try:
        converted = subprocess.run(
            command,
            check=False,
            # Der Rückgabewert wird selbst geprüft, damit die Fehlermeldung aus diesem
            # Modul stammt und nicht aus einem allgemeinen subprocess-Fehler.
            capture_output=True,
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SynthesisError(f"{purpose} fehlgeschlagen") from error
    if converted.returncode != 0:
        raise SynthesisError(f"{purpose} fehlgeschlagen")


def _normalize_loudness(path: Path) -> None:
    """Lautheit eines Blocks ausgleichen.

    loudnorm arbeitet in zwei Schritten und braucht dafür zwei Durchgänge über dasselbe
    Material; hier wird es pro Block angewendet, damit alle Blocks dieselbe gefühlte
    Lautheit haben. Das Ergebnis wird auf mono, 24 kHz und 16 Bit gebracht, damit es zum
    Ausgabeformat passt. Die Prüfung der Ausgabedatei fängt Fälle ab, in denen ffmpeg
    eine Datei schreibt, die inhaltlich nicht zum gewünschten Format passt.
    """
    normalized = path.with_name(f".{path.stem}.{uuid4().hex}.loudness.wav")
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(path),
                "-af", "loudnorm=I=-20:TP=-2:LRA=11",
                "-ac", "1", "-ar", str(TARGET_SAMPLE_RATE),
                "-codec:a", "pcm_s16le", str(normalized),
            ],
            check=False,
            capture_output=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise SynthesisError("Lautheitsnormalisierung eines Audio-Chunks fehlgeschlagen")
        # Gegenprobe: das geschrieben WAV muss die erwarteten Werte haben.
        with wave.open(str(normalized), "rb") as audio:
            if (
                audio.getnchannels() != 1
                or audio.getsampwidth() != 2
                or audio.getframerate() != TARGET_SAMPLE_RATE
                or audio.getnframes() == 0
            ):
                raise SynthesisError("Lautheitsnormalisierung lieferte ein ungueltiges WAV")
        normalized.replace(path)
    except (OSError, wave.Error, subprocess.TimeoutExpired) as error:
        raise SynthesisError("Lautheitsnormalisierung eines Audio-Chunks fehlgeschlagen") from error
    finally:
        normalized.unlink(missing_ok=True)


def synthesize_file(
    qwen,
    voice_dir: Path,
    text: str,
    output_name: str,
    output_dir: Path,
    output_format: str,
    work_dir: Path,
    *,
    language: str | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    cancel_check: Callable[[], bool] = lambda: False,
    progress: Callable[[int], None] = lambda completed: None,
    max_chars: int = 600,
    publish: Callable[[Path, Path], None] = os.link,
) -> dict[str, str | int]:
    """Hörbuchdatei erzeugen.

    `publish` ist austauschbar: Standard ist ein Hardlink, im Einsatz übernimmt ihn der
    Output-Katalog, damit die neue Datei dort registriert wird. Der Test kann eine eigene
    Funktion einsetzen.
    """
    if output_format not in {"wav", "mp3"}:
        raise SynthesisError("Ausgabeformat muss WAV oder MP3 sein")
    try:
        output_slug = make_slug(output_name)
    except ValueError as error:
        raise SynthesisError(str(error)) from error

    voice_dir = Path(voice_dir)
    output_dir = Path(output_dir)
    work_dir = Path(work_dir)
    # Ein Stimmprofil ist nur komplett benutzbar: Metadaten und Prompt müssen beide da sein.
    metadata_path = voice_dir / "metadata.json"
    prompt_path = voice_dir / "voice-prompt.npz"
    if not voice_dir.is_dir() or not metadata_path.is_file() or not prompt_path.is_file():
        raise SynthesisError("Das Stimmenprofil ist unvollstaendig")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        profile_language = metadata["language"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SynthesisError("Stimmenprofil oder Sprachmetadaten sind unlesbar") from error
    if not isinstance(profile_language, str):
        raise SynthesisError("Stimmenprofil enthaelt keine gueltige Sprache")
    # Der Anzeigename der Stimme wird der Interpret; fehlt er, gilt der Stimm-Slug.
    profile_name = metadata.get("name")
    try:
        # Die Profilsprache ist der Standard; eine ausdrücklich gewählte Sprache gewinnt.
        language_name = QWEN_LANGUAGES[(language or profile_language).lower()]
    except (AttributeError, KeyError) as error:
        raise SynthesisError("Die Sprache wird von Qwen nicht unterstuetzt") from error
    if not prompt_path.is_file():
        raise SynthesisError("Stimmenprofil enthaelt kein Qwen-Prompt")

    chunks = _chunks_with_pauses(text, max_chars)
    sampling = {
        key: value
        for key, value in (("temperature", temperature), ("top_p", top_p))
        if value is not None
    }
    extension = "wav" if output_format == "wav" else "mp3"
    output_path = output_dir / f"{output_slug}.{extension}"
    if output_path.exists():
        raise SynthesisError("Eine Ausgabedatei mit diesem Namen existiert bereits")

    # Temporäre Dateien liegen im Ausgabeordner, weil ein Hardlink nur innerhalb desselben
    # Dateisystems funktioniert.
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    temporary_output = output_dir / f".{output_slug}.{uuid4().hex}.tmp.wav"
    temporary_mp3 = output_dir / f".{output_slug}.{uuid4().hex}.tmp.mp3"
    chunk_paths: list[Path] = []
    try:
        with wave.open(str(temporary_output), "wb") as combined:
            combined.setnchannels(1)
            combined.setsampwidth(2)
            combined.setframerate(TARGET_SAMPLE_RATE)
            for index, (chunk, pause) in enumerate(chunks, start=1):
                if cancel_check():
                    raise SynthesisError("Synthese wurde abgebrochen")
                chunk_path = work_dir / f"chunk-{index:05d}.wav"
                qwen.synthesize_chunk(
                    voice_dir=voice_dir,
                    text=chunk,
                    language=language_name,
                    destination=chunk_path,
                    **sampling,
                )
                normalized = work_dir / f"normalized-{index:05d}.wav"
                try:
                    # Zwei Stufen: zuerst Formatgleichheit (mono, 24 kHz, 16 Bit), dann Lautheit.
                    normalize_audio(chunk_path, normalized)
                    _normalize_loudness(normalized)
                except AudioError as error:
                    raise SynthesisError(f"Audio-Chunk {index} ist ungueltig: {error}") from error
                chunk_paths.extend((chunk_path, normalized))
                try:
                    # Vor dem Aneinanderreihen wird das Format nochmal geprüft: ein falscher
                    # Kanalwert oder eine andere Abtastrate würde den gesamten Klang verschieben.
                    with wave.open(str(normalized), "rb") as source:
                        if (
                            source.getnchannels() != 1
                            or source.getsampwidth() != 2
                            or source.getframerate() != TARGET_SAMPLE_RATE
                        ):
                            raise SynthesisError("Normalisierter Audio-Chunk hat ein ungueltiges Format")
                        combined.writeframes(source.readframes(source.getnframes()))
                except wave.Error as error:
                    raise SynthesisError(f"Audio-Chunk {index} ist unlesbar") from error
                if pause:
                    # Stille als Samples: 2 Byte je Sample bei 16 Bit und mono.
                    combined.writeframes(
                        bytes(round(TARGET_SAMPLE_RATE * pause) * 2)
                    )
                progress(index)

        with wave.open(str(temporary_output), "rb") as result:
            if result.getnframes() == 0 or result.getframerate() != TARGET_SAMPLE_RATE:
                raise SynthesisError("Zusammengefuehrte WAV-Datei ist ungueltig")

        if output_format == "mp3":
            # Die Tags werden beim Schreiben gesetzt, damit die veröffentlichte Datei
            # vollständig ankommt; eine nachträgliche Änderung an ihr gibt es nicht.
            tags = build_tags(
                title=output_name,
                artist=profile_name,
                title_fallback=output_path.stem,
                artist_fallback=voice_dir.name,
            )
            _convert_mp3(temporary_output, temporary_mp3, tags)
            try:
                # Gegenprobe: die MP3 muss decodierbar sein, sonst wäre die abgelegte Datei nutzlos.
                normalize_audio(temporary_mp3, work_dir / "verify-mp3.wav")
            except AudioError as error:
                raise SynthesisError("Erzeugte MP3-Datei ist nicht dekodierbar") from error
            publish(temporary_mp3, output_path)
        else:
            publish(temporary_output, output_path)

        return {
            "name": output_path.name,
            "format": output_format,
            "chunks": len(chunks),
        }
    except FileExistsError as error:
        raise SynthesisError("Eine Ausgabedatei mit diesem Namen existiert bereits") from error
    except OutputError as error:
        raise SynthesisError(str(error)) from error
    finally:
        # Aufgeräumt wird in jedem Fall, auch bei Abbruch: Tempordateien und Blocks gehören
        # nicht zum fertigen Bestand.
        temporary_output.unlink(missing_ok=True)
        temporary_mp3.unlink(missing_ok=True)
        for chunk_path in chunk_paths:
            chunk_path.unlink(missing_ok=True)
        (work_dir / "verify-mp3.wav").unlink(missing_ok=True)
