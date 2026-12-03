"""Vorbereitung eines Stimmen-Uploads (Referenzaufnahme für ein Stimmprofil).

Die Stufe zwischen Upload und Stimmprofil: Datei sichern, normalisieren, transkribieren,
Referenzfenster wählen. Das Ergebnis ist eine `PreparedVoiceReference`, die im
Arbeitsverzeichnis abgelegt bleibt und später vom Stimmprofil veröffentlicht wird.
"""

from dataclasses import dataclass
from pathlib import Path
import shutil
import tempfile
from typing import BinaryIO

from hoerbuchgenerator.audio_gates import MIN_EDGE_GAP_MS, detect_silence_intervals
from hoerbuchgenerator.audio_ffmpeg import normalize_audio
from hoerbuchgenerator.audio_types import (
    AudioError,
    AudioMetadata,
    MAX_UPLOAD_BYTES,
)
from hoerbuchgenerator.naming import make_slug
from hoerbuchgenerator.whisper import (
    FasterWhisperAdapter,
    Transcription,
    WhisperError,
    prepare_reference_sample,
)


class VoiceReferenceError(ValueError):
    """Fachliche Ablehnung eines Uploads (Name, Dateiformat, Größe, Fenster)."""


class VoiceTranscriptionError(RuntimeError):
    """Fehler während der Transkription; bewusst getrennt vom Ablehnungsfall."""


@dataclass(frozen=True)
class PreparedVoiceReference:
    """Aufbereitete Referenzaufnahme inklusive Qualitätsvermerk.

    Der `work_dir` bleibt erhalten, weil die Veröffentlichung des Profils daraus ihre
    Dateien erzeugt und erst danach aufräumt.
    """

    name: str
    slug: str
    audio: AudioMetadata
    transcript: str
    language: str
    language_probability: float
    source_start: float
    source_end: float
    work_dir: Path
    start_quality: str = "unverified"
    end_quality: str = "unverified"
    start_gap_ms: int = 0
    end_gap_ms: int = 0
    window_fallback: bool = False


class VoiceReferenceService:
    """Dienst zwischen Upload, Normalisierung und Referenzfenster-Auswahl."""

    def __init__(
        self,
        transcriber: FasterWhisperAdapter,
        *,
        max_upload_bytes: int = MAX_UPLOAD_BYTES,
        gate_detector=detect_silence_intervals,
        min_edge_gap_ms: int = MIN_EDGE_GAP_MS,
    ):
        if max_upload_bytes < 1:
            raise ValueError("max_upload_bytes muss mindestens 1 sein")
        # Der Gate-Detektor ist austauschbar, damit Tests die Energiefenster ohne
        # echte Messung einsetzen können.
        self._transcriber = transcriber
        self._max_upload_bytes = max_upload_bytes
        self._gate_detector = gate_detector
        self._min_edge_gap_ms = min_edge_gap_ms

    def transcribe_audio(self, audio_path: Path, work_dir: Path) -> Transcription:
        """Aufnahme normalisieren und transkribieren, ohne Fenster auszuwählen. """
        try:
            normalized = normalize_audio(
                audio_path,
                Path(work_dir) / "normalized.wav",
                max_upload_bytes=self._max_upload_bytes,
            )
            return self._transcriber.transcribe(normalized.path)
        except (AudioError, WhisperError) as error:
            raise VoiceTranscriptionError(str(error)) from error

    def prepare(
        self,
        upload: BinaryIO,
        filename: str,
        name: str,
        work_root: Path,
    ) -> PreparedVoiceReference:
        """Upload vollständig aufbereiten.

        Reihenfolge ist wichtig: erst sichern, dann normalisieren, dann transkribieren.
        Nur die normalisierte 24-kHz-Mono-Spur darf an das Fenster und an Whisper
        übergeben werden, weil die Energiefenster auf dieser Spur gemessen werden.
        """
        if not isinstance(name, str) or not name.strip():
            raise VoiceReferenceError("Der Stimmenname darf nicht leer sein")
        try:
            slug = make_slug(name)
        except ValueError as error:
            raise VoiceReferenceError(str(error)) from error

        if not isinstance(filename, str) or not filename:
            raise VoiceReferenceError("Der Dateiname des Stimmen-Uploads fehlt")
        suffix = Path(filename).suffix.lower()
        if suffix not in {".wav", ".mp3"}:
            raise VoiceReferenceError("Erlaubt sind WAV- und MP3-Dateien")

        # Eigener Unterordner je Upload: parallel laufende Uploads schreiben sich nicht
        # gegenseitig, und eine fehlgeschlagene Verarbeitung kann gezielt entfernt werden.
        work_root = Path(work_root)
        try:
            work_root.mkdir(parents=True, exist_ok=True)
            work_dir = Path(tempfile.mkdtemp(prefix="voice-", dir=work_root))
        except OSError as error:
            raise VoiceReferenceError(
                "Arbeitsverzeichnis fuer den Stimmen-Upload konnte nicht erstellt werden"
            ) from error

        completed = False
        try:
            uploaded_audio = work_dir / f"upload{suffix}"
            self._save_upload(upload, uploaded_audio)
            normalized = normalize_audio(uploaded_audio, work_dir / "normalized.wav")
            sample = prepare_reference_sample(
                normalized.path,
                work_dir / "reference.wav",
                self._transcriber,
                gate_detector=self._gate_detector,
                min_edge_gap_ms=self._min_edge_gap_ms,
            )
            result = PreparedVoiceReference(
                name=name.strip(),
                slug=slug,
                audio=sample.audio,
                transcript=sample.transcript,
                language=sample.language,
                language_probability=sample.language_probability,
                source_start=sample.source_start,
                source_end=sample.source_end,
                work_dir=work_dir,
                start_quality=sample.start_quality,
                end_quality=sample.end_quality,
                start_gap_ms=sample.start_gap_ms,
                end_gap_ms=sample.end_gap_ms,
                window_fallback=sample.window_fallback,
            )
            completed = True
            return result
        except (AudioError, WhisperError) as error:
            raise VoiceReferenceError(str(error)) from error
        except OSError as error:
            raise VoiceReferenceError("Stimmen-Upload konnte nicht verarbeitet werden") from error
        finally:
            # Nur bei Erfolg bleibt das Arbeitsverzeichnis stehen; sonst wird es
            # sofort aufgeräumt, damit halbe Uploads nicht im Cache verbleiben.
            if not completed:
                shutil.rmtree(work_dir)

    def _save_upload(self, upload: BinaryIO, destination: Path) -> None:
        """Upload in Blöcken schreiben und dabei die Obergrenze überwachen.

        Blockweise statt komplett: eine zu große Datei wird nicht zuerst vollständig in
        den Speicher geladen. Die Größe wird beim Schreiben geprüft, nicht vorher.
        """
        size = 0
        try:
            with destination.open("wb") as target:
                while True:
                    chunk = upload.read(64 * 1024)
                    if chunk == b"":
                        break
                    if not isinstance(chunk, bytes):
                        # Ein Textstrom wäre ein Zeichen für einen falschen Upload-Modus.
                        raise VoiceReferenceError("Der Stimmen-Upload enthaelt ungueltige Daten")
                    size += len(chunk)
                    if size > self._max_upload_bytes:
                        raise VoiceReferenceError("Die Audiodatei ueberschreitet das Uploadlimit")
                    target.write(chunk)
        except OSError as error:
            raise VoiceReferenceError("Stimmen-Upload konnte nicht gespeichert werden") from error

        if size == 0:
            raise VoiceReferenceError("Die Audiodatei ist leer")
