import shutil
import wave

import pytest

from hoerbuchgenerator.audio import (
    AudioError,
    SilenceInterval,
    WordInterval,
    extract_audio_segment,
    normalize_audio,
    select_silence_verified_window,
)


def make_words(duration: float, word_duration: float = 0.5) -> list[WordInterval]:
    words = []
    start = 0.0
    while start + word_duration <= duration:
        words.append(WordInterval(start, start + word_duration))
        start += word_duration
    return words


def make_silence(words: list[WordInterval]) -> list[SilenceInterval]:
    """Measured silence around every word start (200 ms before, 500 ms after)."""
    # measured silence can never start before the beginning of the file
    return [SilenceInterval(max(0.0, word.start - 0.2), word.start + 0.5) for word in words]


def window(words, silence, min_seconds=20.0, target_seconds=30.0, max_seconds=40.0):
    return select_silence_verified_window(
        words,
        silence,
        min_seconds=min_seconds,
        target_seconds=target_seconds,
        max_seconds=max_seconds,
    )


def test_reference_window_boundaries_lie_in_measured_silence():
    words = make_words(90)
    silence = make_silence(words)
    result = window(words, silence)

    assert any(i.start <= result.start <= i.end for i in silence)
    assert any(i.start <= result.end <= i.end for i in silence)
    assert result.start_gap_ms >= 200
    assert result.end_gap_ms >= 200
    assert 20 <= result.end - result.start <= 40
    assert result.word_count == sum(1 for w in words if result.start <= w.start and w.end <= result.end)


def test_reference_window_prefers_the_target_duration():
    words = [WordInterval(1.1, 1.6), WordInterval(27.2, 27.3), WordInterval(30.2, 30.3)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(27.2, 28.4), SilenceInterval(30.2, 31.4)]
    result = window(words, silence)

    assert result.start == pytest.approx(0.7)
    assert result.end == pytest.approx(30.7)
    assert abs((result.end - result.start) - 30) < 0.5


def test_equal_distance_prefers_the_longer_window():
    words = [WordInterval(1.1, 1.6), WordInterval(27.2, 27.3), WordInterval(33.2, 33.3)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(27.2, 28.4), SilenceInterval(33.2, 34.4)]
    result = window(words, silence)

    assert result.end == pytest.approx(33.7)
    assert (result.end - result.start) > 30


def test_short_recording_falls_back_to_the_whole_recording():
    words = [WordInterval(0.3, 0.5), WordInterval(1.5, 1.7)]
    silence = [SilenceInterval(0.3, 0.5), SilenceInterval(1.7, 1.8)]
    result = window(words, silence, min_seconds=2.0, target_seconds=3.0, max_seconds=5.0)

    assert result.fallback
    assert result.start == pytest.approx(0.3)
    assert result.end == pytest.approx(1.7)


def test_reference_window_rejects_missing_silence():
    with pytest.raises(AudioError, match="Stille"):
        window(make_words(30), [])


def test_reference_window_rejects_missing_word_timestamps():
    with pytest.raises(AudioError, match="Wortzeitmarkierungen"):
        window([], [SilenceInterval(0, 30)])


def test_reference_window_rejects_inverted_word_timestamps():
    with pytest.raises(AudioError, match="Ungueltige Wortzeitmarkierungen"):
        window([WordInterval(2.5, 2.0)], [SilenceInterval(0, 30)])


def test_unsorted_word_hints_are_sorted_internally():
    words = [WordInterval(30.2, 30.3), WordInterval(1.1, 1.6)]
    silence = [SilenceInterval(0.1, 1.3), SilenceInterval(30.2, 31.4)]
    result = window(words, silence)

    assert result.start == pytest.approx(0.7)
    assert result.end == pytest.approx(30.7)


def test_normalize_audio_rejects_unsupported_file_types_before_ffmpeg(tmp_path):
    source = tmp_path / "reference.txt"
    source.write_text("not audio")

    with pytest.raises(AudioError, match="WAV- und MP3"):
        normalize_audio(source, tmp_path / "normalized.wav")


@pytest.mark.parametrize("start,end", [(-1, 1), (2, 1), (float("nan"), 2)])
def test_extract_audio_segment_rejects_invalid_time_ranges(tmp_path, start, end):
    with pytest.raises(AudioError, match="Zeitgrenzen"):
        extract_audio_segment(tmp_path / "source.wav", tmp_path / "clip.wav", start, end)


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="FFmpeg and FFprobe are required for audio integration tests",
)
def test_normalize_and_extract_produce_valid_pcm_wav(tmp_path):
    source = tmp_path / "stereo.wav"
    with wave.open(str(source), "wb") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(48_000)
        wav_file.writeframes(bytes(4_800 * 2 * 2))

    normalized = normalize_audio(source, tmp_path / "normalized.wav")
    sample = extract_audio_segment(normalized.path, tmp_path / "sample.wav", 0.02, 0.08)

    assert normalized.sample_rate == 24_000
    assert normalized.channels == 1
    assert normalized.sample_width == 2
    assert sample.duration == pytest.approx(0.06, abs=0.001)

def test_public_module_keeps_the_legacy_tuple_selector():
    from hoerbuchgenerator.audio import select_reference_window

    result = select_reference_window([WordInterval(1.0, 2.0), WordInterval(24.0, 25.0)])

    assert isinstance(result, tuple)
    assert result == (1.0, 25.0)
