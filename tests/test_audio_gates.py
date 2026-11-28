import math
import struct
from pathlib import Path

import pytest

from hoerbuchgenerator.audio_gates import (
    FULL_SCALE,
    GATE_ABSOLUTE_DBFS,
    SOURCE_ENERGY,
    SOURCE_BOTH,
    SilenceInterval,
    detect_silence_intervals,
    measure_frame_energy,
)
from hoerbuchgenerator.audio_types import AudioError

TOLERANCE_DB = 0.1


def frame_amplitude(level_db: float) -> int:
    return max(-32768, min(32767, round(FULL_SCALE * 10 ** (level_db / 20.0))))


def write_wav(path: Path, samples: list[int]) -> None:
    payload = b"".join(struct.pack("<h", sample) for sample in samples)

    path.write_bytes(
        b"RIFF"
        + struct.pack("<I", 36 + len(payload))
        + b"WAVEfmt "
        + struct.pack(
            "<IHHIIHH",
            16,
            1,
            1,
            24000,
            24000,
            1,
            16,
        )
        + b"data"
        + struct.pack("<I", len(payload))
        + payload
    )


def frame_levels(tmp_path: Path, plan: list[tuple[float, int]]) -> Path:
    """Ein Frame besteht aus 240 Samples; der Plan gibt Pegel und Framezahl vor."""

    path = tmp_path / "frames.wav"
    samples: list[int] = []

    for level_db, count in plan:
        samples.extend([frame_amplitude(level_db)] * (240 * count))

    write_wav(path, samples)
    return path


def levels(energies: list[float]) -> list[float]:
    return [round(20.0 * math.log10(value / FULL_SCALE), 2) for value in energies]


def intervals_as_tuples(intervals) -> list[tuple[float, float]]:
    return [(round(item.start, 6), round(item.end, 6)) for item in intervals]


def test_energy_is_measured_per_frame(tmp_path: Path):
    energies = measure_frame_energy(frame_levels(tmp_path, [(-45.0, 5), (-25.0, 10)]))

    assert len(energies) == 15
    assert levels(energies[:5]) == pytest.approx([-45.0] * 5, abs=TOLERANCE_DB)
    assert levels(energies[5:]) == pytest.approx([-25.0] * 10, abs=TOLERANCE_DB)


def test_energy_is_measured_blockwise_without_losing_frames(tmp_path: Path):
    energies = measure_frame_energy(frame_levels(tmp_path, [(-45.0, 25)]), block_frames=10)

    assert len(energies) == 25
    assert levels(energies) == pytest.approx([-45.0] * 25, abs=TOLERANCE_DB)


def test_quiet_runs_are_merged_into_intervals(tmp_path: Path):
    path = frame_levels(tmp_path, [(-45.0, 30), (-15.0, 10), (-45.0, 50), (-15.0, 10), (-45.0, 60)])
    intervals = detect_silence_intervals(path)

    assert intervals_as_tuples(intervals) == [
        (0.0, 0.3),
        (0.4, 0.9),
        (1.0, 1.6),
    ]
    assert all(item.source == SOURCE_ENERGY for item in intervals)
    assert all(item.rms_db < item.gate_db for item in intervals)


def test_run_shorter_than_the_minimum_gap_is_ignored(tmp_path: Path):
    path = frame_levels(tmp_path, [(-45.0, 30), (-15.0, 10), (-45.0, 19), (-15.0, 60)])
    intervals = detect_silence_intervals(path)

    assert intervals_as_tuples(intervals) == [(0.0, 0.3)]


def test_gate_is_relative_to_the_noise_floor(tmp_path: Path):
    path = frame_levels(tmp_path, [(-40.0, 10), (-50.0, 90)])
    intervals = detect_silence_intervals(path)

    # Rauschgrund -50 dBFS + 6 dB -> Gate -44 dBFS: -50 liegt darunter, -40 darüber.
    assert intervals_as_tuples(intervals) == [(0.1, 1.0)]
    assert intervals[0].gate_db == pytest.approx(-44.0, abs=TOLERANCE_DB)
    assert intervals[0].rms_db == pytest.approx(-50.0, abs=TOLERANCE_DB)


def test_gate_is_never_lower_than_the_absolute_floor(tmp_path: Path):
    path = frame_levels(tmp_path, [(-70.0, 60), (-45.0, 40)])
    intervals = detect_silence_intervals(path)

    # Das Rauschperzentil liegt unter dem absoluten Floor: das Gate bleibt bei -60 dBFS.
    assert intervals_as_tuples(intervals) == [(0.0, 0.6)]
    assert intervals[0].gate_db == pytest.approx(GATE_ABSOLUTE_DBFS)


def test_vad_confirms_a_measured_interval(tmp_path: Path):
    path = frame_levels(tmp_path, [(-45.0, 40), (-30.0, 20), (-45.0, 30), (-30.0, 20), (-45.0, 40)])
    intervals = detect_silence_intervals(
        path,
        noise_percentile=50,
        vad_segments=[
            (0.4, 0.6),
            (0.9, 1.1),
        ],
    )

    assert [
        (round(item.start, 6), round(item.end, 6), item.source) for item in intervals
    ] == [
        (0.0, 0.4, SOURCE_ENERGY),
        (0.6, 0.9, SOURCE_BOTH),
        (1.1, 1.5, SOURCE_ENERGY),
    ]


def test_vad_cannot_create_an_interval_the_measurement_rejects(tmp_path: Path):
    path = frame_levels(tmp_path, [(-45.0, 45), (-30.0, 45), (-45.0, 10)])
    intervals = detect_silence_intervals(path, noise_percentile=50, vad_segments=[(0.0, 0.9), (1.0, 1.2)])

    # Der VAD meldet die Lücke 0.9-1.0, aber nur 10 Frames sind messbar leise: zu kurz, kein Kandidat.
    assert intervals_as_tuples(intervals) == [(0.0, 0.45)]


def test_conflicting_vad_gap_never_overrides_the_measurement(tmp_path: Path):
    path = frame_levels(tmp_path, [(-45.0, 30), (-30.0, 40), (-45.0, 30)])
    intervals = detect_silence_intervals(path, noise_percentile=50, vad_segments=[(0.0, 0.3), (0.4, 1.0)])

    assert [
        (round(item.start, 6), round(item.end, 6), item.source) for item in intervals
    ] == [
        (0.0, 0.3, SOURCE_ENERGY),
        (0.7, 1.0, SOURCE_ENERGY),
    ]


def test_missing_file_raises_audio_error(tmp_path: Path):
    with pytest.raises(AudioError, match="kein lesbares PCM-WAV"):
        detect_silence_intervals(tmp_path / "missing.wav")


def test_non_pcm_wav_is_rejected(tmp_path: Path):
    path = tmp_path / "stereo.wav"
    write_wav(path, [0, 0])
    header = bytearray(path.read_bytes())
    header[22] = 2  # zwei Kanäle

    path.write_bytes(bytes(header))

    with pytest.raises(AudioError, match="normalisiertes PCM-Mono-WAV"):
        measure_frame_energy(path)
