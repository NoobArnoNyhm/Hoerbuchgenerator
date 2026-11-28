from dataclasses import dataclass
import math
from pathlib import Path
from typing import Protocol

from hoerbuchgenerator.audio_ffmpeg import extract_audio_segment
from hoerbuchgenerator.audio_gates import (
    MIN_EDGE_GAP_MS,
    SNAP_TOLERANCE_MS,
    detect_silence_intervals,
)
from hoerbuchgenerator.audio_reference_window import (
    ReferenceWindowSelection,
    select_silence_verified_window,
)
from hoerbuchgenerator.audio_types import (
    AudioError,
    AudioMetadata,
    WordInterval,
)
from hoerbuchgenerator.model_cache import incomplete_model_files


WHISPER_MODELS = ("tiny", "base", "small", "medium", "large-v3")
WHISPER_REQUIRED_FILES = ("config.json", "model.bin", "tokenizer.json")


class WhisperError(RuntimeError):
    pass


class WhisperModelProtocol(Protocol):
    def transcribe(self, audio: str, **kwargs): ...


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str
    language_probability: float
    words: tuple[WordInterval, ...]
    vad_segments: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class ReferenceSample:
    audio: AudioMetadata
    transcript: str
    language: str
    language_probability: float
    source_start: float
    source_end: float
    start_quality: str = "unverified"
    end_quality: str = "unverified"
    start_gap_ms: int = 0
    end_gap_ms: int = 0
    window_fallback: bool = False
    start_source: str = "energy"
    end_source: str = "energy"


class FasterWhisperAdapter:
    def __init__(self, model: WhisperModelProtocol):
        self._model = model

    @classmethod
    def load_local(
        cls,
        model_name: str,
        models_dir: Path,
        *,
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> "FasterWhisperAdapter":
        if model_name not in WHISPER_MODELS:
            raise WhisperError(f"Nicht unterstuetztes Whisper-Modell: {model_name}")

        model_path = Path(models_dir) / model_name
        incomplete = incomplete_model_files(model_path, WHISPER_REQUIRED_FILES)
        if incomplete:
            raise WhisperError(
                f"Whisper-Modell '{model_name}' fehlt oder ist unvollstaendig: "
                f"{', '.join(incomplete)} in {model_path}"
            )

        try:
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise WhisperError(
                "faster-whisper fehlt; Installation mit pip install -e '.[whisper]'"
            ) from error

        try:
            model = WhisperModel(
                str(model_path),
                device=device,
                compute_type=compute_type,
                local_files_only=True,
            )
        except Exception as error:
            raise WhisperError(f"Whisper-Modell '{model_name}' konnte nicht geladen werden") from error
        return cls(model)

    def transcribe(self, audio_path: Path, *, language: str | None = None) -> Transcription:
        try:
            segments, info = self._model.transcribe(
                str(audio_path),
                language=language,
                task="transcribe",
                word_timestamps=True,
                vad_filter=True,
                vad_offset=False,
                log_progress=False,
            )
            segments = list(segments)
        except Exception as error:
            raise WhisperError("Whisper-Transkription fehlgeschlagen") from error

        text = " ".join(segment.text.strip() for segment in segments if segment.text.strip())
        detected_language = getattr(info, "language", None)
        probability = getattr(info, "language_probability", None)
        if not text:
            raise WhisperError("Whisper hat keine Sprache erkannt oder ein leeres Transkript geliefert")
        if not isinstance(detected_language, str) or not detected_language.strip():
            raise WhisperError("Whisper hat keinen Sprachcode geliefert")
        if not isinstance(probability, (int, float)) or not math.isfinite(probability):
            raise WhisperError("Whisper hat keine gueltige Sprachwahrscheinlichkeit geliefert")

        words: list[WordInterval] = []
        for segment in segments:
            for word in getattr(segment, "words", None) or ():
                try:
                    start, end = float(word.start), float(word.end)
                except (AttributeError, TypeError, ValueError) as error:
                    raise WhisperError("Whisper hat ungueltige Wortzeitstempel geliefert") from error
                if (
                    not math.isfinite(start)
                    or not math.isfinite(end)
                    or start < 0
                    or end < start
                ):
                    raise WhisperError("Whisper hat ungueltige Wortzeitstempel geliefert")
                if end > start:
                    words.append(WordInterval(start, end))

        vad_segments = _validate_vad_segments(getattr(info, "vad_segments", None) or ())

        return Transcription(
            text=text,
            language=detected_language.strip(),
            language_probability=float(probability),
            words=tuple(words),
            vad_segments=vad_segments,
        )


def _validate_vad_segments(segments) -> tuple[tuple[float, float], ...]:
    validated: list[tuple[float, float]] = []
    previous_end = -1.0

    for segment in segments:
        start, end = _segment_bounds(segment)
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise WhisperError("Whisper hat ungueltige VAD-Segmente geliefert")
        if start < previous_end:
            raise WhisperError("Whisper hat unsortierte VAD-Segmente geliefert")
        previous_end = end
        validated.append((start, end))

    return tuple(validated)


def _segment_bounds(segment) -> tuple[float, float]:
    # faster-whisper returns Segment objects with start/end attributes; plain tuples
    # are accepted too so tests can build segments without the model package.
    try:
        return float(segment.start), float(segment.end)
    except (AttributeError, TypeError, ValueError):
        pass
    try:
        return float(segment[0]), float(segment[1])
    except (TypeError, ValueError, IndexError) as error:
        raise WhisperError("Whisper hat ungueltige VAD-Segmente geliefert") from error


def prepare_reference_sample(
    audio_path: Path,
    sample_path: Path,
    transcriber: FasterWhisperAdapter,
    *,
    min_seconds: float = 20,
    target_seconds: float = 30,
    max_seconds: float = 40,
    gate_detector=detect_silence_intervals,
    min_edge_gap_ms: int = MIN_EDGE_GAP_MS,
    snap_tolerance_ms: int = SNAP_TOLERANCE_MS,
) -> ReferenceSample:
    full_transcription = transcriber.transcribe(audio_path)
    if not full_transcription.words:
        raise WhisperError("Whisper hat keine Wortzeitstempel geliefert")

    try:
        silence_intervals = gate_detector(
            audio_path,
            vad_segments=list(full_transcription.vad_segments),
            min_edge_gap_ms=min_edge_gap_ms,
        )
        selection = select_silence_verified_window(
            list(full_transcription.words),
            silence_intervals,
            min_seconds=min_seconds,
            target_seconds=target_seconds,
            max_seconds=max_seconds,
            min_edge_gap_ms=min_edge_gap_ms,
            snap_tolerance_ms=snap_tolerance_ms,
        )
    except AudioError as error:
        raise WhisperError(str(error)) from error

    try:
        sample_audio = extract_audio_segment(audio_path, sample_path, selection.start, selection.end)
    except AudioError as error:
        raise WhisperError(f"Whisper-Sample konnte nicht ausgeschnitten werden: {error}") from error

    sample_transcription = transcriber.transcribe(sample_path)
    return ReferenceSample(
        audio=sample_audio,
        transcript=sample_transcription.text,
        language=sample_transcription.language,
        language_probability=sample_transcription.language_probability,
        source_start=selection.start,
        source_end=selection.end,
        start_quality=selection.start_quality,
        end_quality=selection.end_quality,
        start_gap_ms=selection.start_gap_ms,
        end_gap_ms=selection.end_gap_ms,
        window_fallback=selection.fallback,
        start_source=selection.start_source,
        end_source=selection.end_source,
    )