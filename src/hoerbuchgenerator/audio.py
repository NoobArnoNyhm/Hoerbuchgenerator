"""Gemeinsamer Zugang zur Audioverarbeitung.

Dieses Modul sammelt die Namen, die von außen benutzt werden. Der Zugriff geschieht über
diese Datei, damit die Stelle der Umsetzung wechseln kann, ohne die Aufrufe zu ändern.

Die Namen kommen aus vier Bereichen: Messung und Grenzen (audio_types), Umsetzung in Dateien
(audio_ffmpeg), Ruhezeiten erkennen und prüfen (audio_gates), ein Fenster auswählen
(audio_reference, audio_reference_window).
"""

from hoerbuchgenerator.audio_ffmpeg import extract_audio_segment, normalize_audio
from hoerbuchgenerator.audio_gates import SilenceInterval, detect_silence_intervals
from hoerbuchgenerator.audio_reference import select_reference_window
from hoerbuchgenerator.audio_reference_window import (
    ReferenceWindowSelection,
    select_silence_verified_window,
)
from hoerbuchgenerator.audio_types import (
    AudioError,
    AudioMetadata,
    MAX_AUDIO_SECONDS,
    MAX_UPLOAD_BYTES,
    TARGET_SAMPLE_RATE,
    WordInterval,
)

# Die Liste legt fest, was von hier genommen werden darf. Sie ist bewusster als ein Stern:
# nur die vereinbarten Namen gehören zur öffentlichen Fläche.
__all__ = [
    "AudioError",
    "AudioMetadata",
    "MAX_AUDIO_SECONDS",
    "MAX_UPLOAD_BYTES",
    "TARGET_SAMPLE_RATE",
    "WordInterval",
    "ReferenceWindowSelection",
    "SilenceInterval",
    "detect_silence_intervals",
    "extract_audio_segment",
    "normalize_audio",
    "select_reference_window",
    "select_silence_verified_window",
]
