"""Energetische Stillerkennung fuer Referenzsample-Grenzen.

Die Grenze eines Referenzsamples darf nicht auf einer Whisper-Schaetzung liegen, sondern muss in
nachgewiesener Stille liegen. Dieses Modul misst die Frame-Energie der normalisierten
24-kHz-Mono-Spur blockweise und liefert die Intervalle, die als Schnittgrenze zulaessig sind.

Das Rauschgrund-Level wird aus dem leisen Perzentil der Frames geschaetzt. Faellt dieses Perzentil
auf Sprachframes, ist das Gate bewusst relativ; dann existieren keine nachgewiesenen
Stilleintervalle und die Fensterauswahl lehnt das Sample ab. Der VAD kann die Messung nur
bestaetigen, nie erweitern: eine Luecke, die Frames ueber dem Gate enthaelt, widerspricht ihr.
"""

import math
from dataclasses import dataclass
from pathlib import Path
import wave

import numpy as np

from hoerbuchgenerator.audio_types import AudioError, TARGET_SAMPLE_RATE

FRAME_MS = 10
NOISE_PERCENTILE = 10
GATE_DB_ABOVE_NOISE = 6.0
GATE_ABSOLUTE_DBFS = -60.0
MIN_EDGE_GAP_MS = 200
SNAP_TOLERANCE_MS = 400
READ_BLOCK_FRAMES = 1000

FULL_SCALE = 32768.0
FLOOR_DBFS = -120.0

SOURCE_ENERGY = "energy"
SOURCE_BOTH = "energy+vad"


@dataclass(frozen=True)
class SilenceInterval:
    """Nachgewiesenes Stilleintervall auf der Zeitachse der normalisierten Datei."""

    start: float
    end: float
    source: str = SOURCE_ENERGY
    gate_db: float = 0.0
    rms_db: float = 0.0


def _dbfs(rms: float) -> float:
    if rms <= 0:
        return FLOOR_DBFS
    return 20.0 * math.log10(rms / FULL_SCALE)


def measure_frame_energy(
    path: Path,
    *,
    frame_ms: int = FRAME_MS,
    block_frames: int = READ_BLOCK_FRAMES,
) -> list[float]:
    """RMS je Analyseframe. Die Datei wird blockweise gelesen, nicht als Ganzes."""

    path = Path(path)
    frame_samples = max(1, round(TARGET_SAMPLE_RATE * frame_ms / 1000))
    block_samples = max(1, block_frames) * frame_samples
    energies: list[float] = []

    try:
        with wave.open(str(path), "rb") as wav_file:
            if (
                wav_file.getnchannels() != 1
                or wav_file.getframerate() != TARGET_SAMPLE_RATE
                or wav_file.getsampwidth() != 2
                or wav_file.getnframes() < 1
            ):
                raise AudioError("Die Datei muss ein normalisiertes PCM-Mono-WAV sein")

            remaining = wav_file.getnframes()
            while remaining > 0:
                count = min(block_samples, remaining)
                raw = wav_file.readframes(count)
                if not raw:
                    break
                samples = np.frombuffer(raw, dtype="<i2")
                remaining -= len(samples)
                usable = len(samples) - (len(samples) % frame_samples)
                if usable <= 0:
                    continue
                frames = samples[:usable].reshape(-1, frame_samples).astype(np.float64)
                energies.extend(np.sqrt((frames * frames).mean(axis=1)).tolist())
    except (OSError, wave.Error) as error:
        raise AudioError("Die normalisierte Datei ist kein lesbares PCM-WAV") from error

    if not energies:
        raise AudioError("Die normalisierte Datei enthaelt keine messbaren Frames")
    return energies


def _silence_gate(energies: list[float], percentile: float = NOISE_PERCENTILE) -> tuple[float, float]:
    """Zulaessige RMS-Amplitude pro Frame (in Samplewerten) und das Gate in dBFS."""

    if not energies:
        return FULL_SCALE * 10 ** (GATE_ABSOLUTE_DBFS / 20.0), GATE_ABSOLUTE_DBFS

    noise_amplitude = float(np.percentile(np.asarray(energies, dtype=np.float64), percentile))
    gate_db = max(GATE_ABSOLUTE_DBFS, _dbfs(noise_amplitude) + GATE_DB_ABOVE_NOISE)
    return FULL_SCALE * 10 ** (gate_db / 20.0), gate_db


def _quiet_runs(
    energies: list[float],
    gate_amplitude: float,
    *,
    min_frame_count: int,
) -> list[tuple[int, int, float]]:
    """Aneinanderhängende Frames unter dem Gate, mindestens min_frame_count Frames lang."""

    runs: list[tuple[int, int, float]] = []
    index = 0

    while index < len(energies):
        if energies[index] >= gate_amplitude:
            index += 1
            continue

        run_start = index
        total = 0.0
        while index < len(energies) and energies[index] < gate_amplitude:
            total += energies[index] * energies[index]
            index += 1

        if index - run_start >= min_frame_count:
            runs.append((run_start, index, math.sqrt(total / (index - run_start))))

    return runs


def _quiet_vad_gaps(
    vad_segments: list[tuple[float, float]],
    energies: list[float],
    gate_amplitude: float,
    frame_seconds: float,
) -> list[tuple[float, float]]:
    """Lücken zwischen VAD-Segmenten, die die Messung vollständig bestätigt.

    Die Messung ist massgeblich: eine Lücke, die Frames über dem Gate enthält, widerspricht ihr und
    kann deshalb kein Intervall bestätigen. Der VAD kann die Messung nur bestätigen, nie erweitern.
    """

    gaps: list[tuple[float, float]] = []
    previous_end: float | None = None

    for segment_start, segment_end in vad_segments:
        if previous_end is not None and segment_start > previous_end:
            start_frame = round(previous_end / frame_seconds)
            end_frame = min(round(segment_start / frame_seconds), len(energies))
            if end_frame > start_frame and all(energies[index] < gate_amplitude for index in range(start_frame, end_frame)):
                gaps.append((round(start_frame * frame_seconds, 6), round(end_frame * frame_seconds, 6)))
        previous_end = segment_end

    return gaps


def _confirmed_by_vad(start: float, end: float, gaps: list[tuple[float, float]]) -> bool:
    """Ein Intervall gilt als bestätigt, wenn es vollständig in einer bestätigten VAD-Lücke liegt."""

    return any(gap_start <= start and end <= gap_end for gap_start, gap_end in gaps)


def detect_silence_intervals(
    path: Path,
    *,
    frame_ms: int = FRAME_MS,
    min_edge_gap_ms: int = MIN_EDGE_GAP_MS,
    noise_percentile: float = NOISE_PERCENTILE,
    vad_segments: list[tuple[float, float]] | None = None,
) -> tuple[SilenceInterval, ...]:
    """Nachgewiesene Stilleintervalle. Nur diese Grenzen sind für den Schnitt zulässig.

    Der VAD wird nur als Bestätigung genutzt: ein Intervall, das die Messung nicht hergibt, wird
    nicht akzeptiert, weil der VAD die Messung nicht widerlegen kann.
    """

    energies = measure_frame_energy(path, frame_ms=frame_ms)
    gate_amplitude, gate_db = _silence_gate(energies, noise_percentile)

    frame_seconds = max(1, round(TARGET_SAMPLE_RATE * frame_ms / 1000)) / TARGET_SAMPLE_RATE
    min_frame_count = max(1, math.ceil(min_edge_gap_ms / frame_ms))
    gaps = _quiet_vad_gaps(list(vad_segments), energies, gate_amplitude, frame_seconds) if vad_segments else []

    intervals: list[SilenceInterval] = []
    for start_frame, end_frame, rms in _quiet_runs(energies, gate_amplitude, min_frame_count=min_frame_count):
        start = round(start_frame * frame_seconds, 6)
        end = round(end_frame * frame_seconds, 6)
        intervals.append(
            SilenceInterval(
                start=start,
                end=end,
                source=SOURCE_BOTH if _confirmed_by_vad(start, end, gaps) else SOURCE_ENERGY,
                gate_db=gate_db,
                rms_db=_dbfs(rms),
            )
        )

    return tuple(sorted(intervals, key=lambda item: (item.start, item.end)))
