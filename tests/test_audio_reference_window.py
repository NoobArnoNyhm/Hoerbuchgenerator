import wave

import pytest

from hoerbuchgenerator.audio_gates import (
    FULL_SCALE,
    MIN_EDGE_GAP_MS,
    detect_silence_intervals,
)
from hoerbuchgenerator.audio_reference_window import (
    QUALITY_CLEAN,
    QUALITY_SNAPPED,
    select_silence_verified_window,
)
from hoerbuchgenerator.audio_types import AudioError, WordInterval
from hoerbuchgenerator.audio_gates import SilenceInterval

MIN_SECONDS = 20.0
TARGET_SECONDS = 30.0
MAX_SECONDS = 40.0
FLOOR_DBFS = -120.0


def pick(words, silence, *, min_seconds=MIN_SECONDS, target=TARGET_SECONDS, max_seconds=MAX_SECONDS):
    return select_silence_verified_window(
        words,
        silence,
        min_seconds=min_seconds,
        target_seconds=target,
        max_seconds=max_seconds,
    )


def test_reference_window_uses_complete_word_boundaries():
    words = [WordInterval(1.0, 2.0), WordInterval(24.0, 25.0)]
    silence = [SilenceInterval(0.5, 1.2), SilenceInterval(25.2, 26.5)]
    result = pick(words, silence)

    # Start hint 1.0 s: feasible range inside silence is 0.600-0.800, the most robust
    # position is 0.750 (250 ms to the word, 250 ms inside the interval).
    # End hint 25.0 s: feasible range inside silence is 25.200-25.400, best is 25.400.
    assert result.start == pytest.approx(0.750)
    assert result.end == pytest.approx(25.400)
    assert result.start_quality == QUALITY_CLEAN
    assert result.end_quality == QUALITY_SNAPPED
    assert result.start_gap_ms >= MIN_EDGE_GAP_MS
    assert result.end_gap_ms >= MIN_EDGE_GAP_MS
    assert result.word_count == 2


def in_silence(position, intervals):
    return any(interval.start <= position <= interval.end for interval in intervals)


def test_window_never_starts_or_ends_inside_a_word():
    words = [WordInterval(1.0, 3.0), WordInterval(30.0, 32.0), WordInterval(33.0, 35.0)]
    silence = [SilenceInterval(0.5, 1.0), SilenceInterval(3.2, 30.0), SilenceInterval(35.2, 36.0)]
    result = pick(words, silence)

    for word in words:
        assert result.start <= word.start or result.start >= word.end
        assert result.end <= word.start or result.end >= word.end

    assert in_silence(result.start, silence)
    assert in_silence(result.end, silence)


def test_boundary_is_snapped_into_nearest_silence_within_tolerance():
    words = [WordInterval(1.0, 2.0), WordInterval(25.0, 26.0)]
    result = pick(words, [SilenceInterval(0.6, 1.0), SilenceInterval(26.2, 27.0)])

    assert result.start_quality == QUALITY_CLEAN
    assert result.end_quality == QUALITY_SNAPPED
    assert result.end == pytest.approx(26.400)
    assert result.end - 26.0 <= 0.4 + 1e-9
    assert in_silence(result.end, [SilenceInterval(26.2, 27.0)])


def test_boundary_outside_snap_tolerance_is_rejected():
    words = [WordInterval(1.0, 2.0), WordInterval(25.0, 26.0)]
    with pytest.raises(AudioError) as error:
        pick(words, [SilenceInterval(0.6, 1.0), SilenceInterval(26.5, 27.0)])

    assert "Stille" in str(error.value)


def test_minimum_edge_gap_is_enforced_at_both_boundaries():
    words = [WordInterval(1.0, 2.0), WordInterval(25.0, 26.0)]
    result = pick(words, [SilenceInterval(0.4, 1.0), SilenceInterval(26.2, 27.0)])

    assert result.start_gap_ms >= MIN_EDGE_GAP_MS
    assert result.end_gap_ms >= MIN_EDGE_GAP_MS


def test_window_without_silence_at_the_edge_is_rejected():
    words = [WordInterval(1.0, 2.0), WordInterval(25.0, 26.0)]
    # the measured silence at the end starts only 50 ms after the word end, so no
    # boundary with the required 200 ms distance can exist
    with pytest.raises(AudioError) as error:
        pick(words, [SilenceInterval(0.8, 1.1), SilenceInterval(26.05, 26.15)])

    assert "Stille" in str(error.value)


def test_empty_word_hints_are_rejected():
    with pytest.raises(AudioError) as error:
        pick([], [SilenceInterval(0.0, 30.0)])

    assert "Wortzeitmarkierungen" in str(error.value)


def test_boundaries_are_on_the_analysis_frame_grid():
    words = [WordInterval(1.05, 2.05), WordInterval(24.95, 25.95)]
    silence = [SilenceInterval(0.55, 1.05), SilenceInterval(26.15, 26.65)]
    result = pick(words, silence)

    assert abs(result.start * 1000) % 10 == 0
    assert abs(result.end * 1000) % 10 == 0
    assert abs((result.end - result.start) * 1000) % 10 == 0


def test_deeper_silence_beats_the_distance_to_the_target():
    words = [WordInterval(1.1, 1.6), WordInterval(29.3, 29.4), WordInterval(30.4, 30.5)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(29.2, 30.4), SilenceInterval(30.3, 31.0)]
    result = pick(words, silence)

    # Window (0.700, 29.800) is 29.1 s but has robust boundaries (400 ms).
    # Window (0.700, 30.750) is closer to 30 s but only reaches 250 ms robustness.
    assert result.start == pytest.approx(0.700)
    assert result.end == pytest.approx(29.800)
    assert result.start_gap_ms == 400
    assert result.end_gap_ms == 400
    assert result.word_count == 2


def test_equal_robustness_prefers_closeness_to_the_target():
    words = [WordInterval(1.1, 1.6), WordInterval(27.2, 27.3), WordInterval(30.2, 30.3)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(27.2, 28.4), SilenceInterval(30.2, 31.4)]
    result = pick(words, silence)

    assert result.start == pytest.approx(0.700)
    assert result.end == pytest.approx(30.700)
    assert abs((result.end - result.start) - TARGET_SECONDS) < 0.5


def test_equal_robustness_and_distance_prefers_the_longer_window():
    words = [WordInterval(1.1, 1.6), WordInterval(27.2, 27.3), WordInterval(33.2, 33.3)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(27.2, 28.4), SilenceInterval(33.2, 34.4)]
    result = pick(words, silence)

    assert result.end == pytest.approx(33.700)
    assert abs((result.end - result.start) - TARGET_SECONDS) > 2.0
    assert result.word_count == 3


def test_clean_boundary_beats_a_snapped_boundary_on_equal_robustness():
    words = [WordInterval(1.1, 1.6), WordInterval(29.4, 30.0), WordInterval(30.2, 30.3)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(29.9, 30.3), SilenceInterval(30.5, 30.8)]
    result = pick(words, silence)

    # clean candidate: 30.200 (100 ms robustness, window 29.5 s)
    # snapped candidate: 30.600 (same robustness, window exactly 30.0 s)
    # the proven position inside the measured interval wins over the snapped hint
    assert result.start == pytest.approx(0.700)
    assert result.end == pytest.approx(30.200)
    assert result.end_quality == QUALITY_CLEAN
    assert in_silence(result.end, silence)


def test_short_recording_falls_back_to_the_whole_recording():
    words = [WordInterval(0.3, 0.5), WordInterval(1.5, 1.7)]
    silence = [SilenceInterval(0.3, 0.5), SilenceInterval(1.7, 1.8)]
    result = pick(words, silence, min_seconds=2.0, target=3.0, max_seconds=5.0)

    assert result.fallback
    assert result.start == pytest.approx(0.300)
    assert result.end == pytest.approx(1.700)
    assert result.start_gap_ms < MIN_EDGE_GAP_MS
    assert result.end_gap_ms < MIN_EDGE_GAP_MS


def _write_wav(path, segments):
    """segments: list of (amplitude, frame_count) with 10 ms frames at 24 kHz."""
    samples = [int(amp * FULL_SCALE) for amp, frames in segments for _ in range(frames * 240)]
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(24000)
        handle.writeframes(b"".join(sample.to_bytes(2, "little", signed=True) for sample in samples))


def test_measured_silence_positions_are_inside_the_detected_intervals(tmp_path):
    path = tmp_path / "fixture.wav"
    # 3 s quiet, 1 s speech, 5 s quiet, 1 s speech, 6 s quiet
    _write_wav(path, [(0.0005, 300), (0.05, 100), (0.0005, 500), (0.05, 100), (0.0005, 600)])
    intervals = detect_silence_intervals(path, frame_ms=10, noise_percentile=10)
    assert [(i.start, i.end) for i in intervals] == [(0.0, 3.0), (4.0, 9.0), (10.0, 16.0)]

    words = [WordInterval(3.0, 4.0), WordInterval(9.0, 10.0)]
    result = pick(words, intervals, min_seconds=3.0, target=6.0, max_seconds=9.0)

    # start candidate from word A and the first measured interval: 2.600-2.800 is feasible,
    # 2.600 gives the largest robustness (400 ms); end candidate: 10.200-10.400 -> 10.400
    assert result.start == pytest.approx(2.600)
    assert result.end == pytest.approx(10.400)
    assert in_silence(result.start, intervals)
    assert in_silence(result.end, intervals)
    assert not result.fallback
    assert result.start_gap_ms >= MIN_EDGE_GAP_MS
    assert result.end_gap_ms >= MIN_EDGE_GAP_MS


def test_measured_energy_gate_wins_over_the_approximate_vad_gap():
    vad_gap = SilenceInterval(0.700, 1.100, source="vad")
    energy = SilenceInterval(0.400, 1.000, source="energy")
    words = [WordInterval(1.0, 1.5), WordInterval(29.0, 31.0)]
    silence = [SilenceInterval(31.2, 32.0), energy, vad_gap]

    result = pick(words, silence)
    # the deeper measured interval gives 300 ms robustness, the VAD gap only 100 ms
    assert result.start == pytest.approx(0.700)
    assert result.start_quality == QUALITY_CLEAN
    assert in_silence(result.start, [energy])
    assert in_silence(result.end, silence)


def test_grid_rounded_boundary_stays_inside_the_measured_interval():
    silence = [SilenceInterval(0.005, 0.015), SilenceInterval(0.190, 0.210)]
    words = [WordInterval(0.100, 0.120), WordInterval(0.150, 0.170)]

    result = select_silence_verified_window(
        words,
        silence,
        min_seconds=0.06,
        target_seconds=0.07,
        max_seconds=0.2,
        snap_tolerance_ms=400,
        min_edge_gap_ms=10,
    )

    # the interval only covers one whole frame (0.010); a rounded position of 0.000
    # would be outside the measured silence and must not be used
    assert result.start == pytest.approx(0.010)
    assert in_silence(result.start, silence)
    assert in_silence(result.end, silence)
    assert result.start_gap_ms >= 10
    assert result.start_margin_ms >= 0


def test_nan_word_timestamps_are_rejected():
    with pytest.raises(AudioError, match="Ungueltige Wortzeitmarkierungen"):
        pick([WordInterval(float("nan"), 30.0)], [SilenceInterval(0.0, 30.0)])


def test_infinite_word_timestamps_are_rejected():
    with pytest.raises(AudioError, match="Ungueltige Wortzeitmarkierungen"):
        pick([WordInterval(1.0, float("inf"))], [SilenceInterval(0.0, 30.0)])


def test_negative_word_timestamps_are_rejected():
    with pytest.raises(AudioError, match="Ungueltige Wortzeitmarkierungen"):
        pick([WordInterval(-0.5, 30.0)], [SilenceInterval(0.0, 30.0)])


def test_invalid_duration_limits_are_rejected():
    with pytest.raises(ValueError, match="Ungueltige Dauergrenzen"):
        select_silence_verified_window(
            [WordInterval(1.0, 30.0)],
            [SilenceInterval(0.5, 1.0)],
            min_seconds=40.0,
            target_seconds=30.0,
            max_seconds=20.0,
        )


def test_invalid_silence_intervals_are_rejected():
    with pytest.raises(AudioError, match="Ungueltige Stilleintervalle"):
        pick([WordInterval(1.0, 30.0)], [SilenceInterval(0.0, 0.0)])


def test_negative_silence_interval_is_rejected():
    with pytest.raises(AudioError, match="Ungueltige Stilleintervalle"):
        pick([WordInterval(1.0, 30.0)], [SilenceInterval(-1.0, 5.0)])
