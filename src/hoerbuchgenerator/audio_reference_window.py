"""Silence-verified window selection for reference sample boundaries.

Whisper word timestamps are DTW estimates and can be 0.1-0.5 seconds away from the
audible word boundary. They are only hints. A boundary is accepted only when it lies
inside a measured silence interval and keeps at least MIN_EDGE_GAP_MS distance to the
word. Inside the interval the most robust position is chosen: the position where the
smaller of "distance to the word" and "distance to the interval edge" is largest,
because such a position survives small measurement errors.
"""

import math
from dataclasses import dataclass
from typing import Iterable

from hoerbuchgenerator.audio_gates import (
    FRAME_MS,
    MIN_EDGE_GAP_MS,
    SNAP_TOLERANCE_MS,
    SOURCE_ENERGY,
    SilenceInterval,
)
from hoerbuchgenerator.audio_types import AudioError, WordInterval

QUALITY_CLEAN = "clean"      # Wortgrenze liegt selbst innerhalb der nachgewiesenen Stille
QUALITY_SNAPPED = "snapped"  # Wortgrenze liegt außerhalb, Grenze wurde in das Intervall gezogen
QUALITY_FALLBACK = "fallback"  # keine zulässige Grenze, Notfenster aus Wortgrenzen
QUALITY_REJECTED = "rejected"  # Grenzvorschlag verworfen (Abstand oder Rand zu klein)


@dataclass(frozen=True)
class BoundaryCandidate:
    """Ein möglicher Schnittgrenzenplatz samt seiner Bewertung.

    `gap_ms` ist der Abstand zur Wortgrenze, `margin_ms` der Abstand zum nächsten
    Rand des Stilleintervalls. `robustness_ms` ist das Minimum von beiden und damit
    die Entscheidungsgroesse: sie sagt, wie viel Messfehler die Grenze verkraftet.
    """

    position_ms: int
    quality: str
    word_hint_ms: int
    gap_ms: int
    margin_ms: int
    robustness_ms: int
    interval_start_ms: int
    interval_end_ms: int
    source: str = SOURCE_ENERGY


@dataclass(frozen=True)
class ReferenceWindowSelection:
    """Endgültige Fensterauswahl für das Referenzsample."""

    start: float
    end: float
    start_quality: str
    end_quality: str
    start_gap_ms: int
    end_gap_ms: int
    fallback: bool = False
    word_count: int = 0
    start_hint: float | None = None
    end_hint: float | None = None
    start_margin_ms: int = 0
    end_margin_ms: int = 0
    start_interval: tuple[float, float] | None = None
    end_interval: tuple[float, float] | None = None
    start_source: str = SOURCE_ENERGY
    end_source: str = SOURCE_ENERGY


def select_silence_verified_window(
    word_hints: Iterable[WordInterval],
    silence_intervals: Iterable[SilenceInterval],
    *,
    min_seconds: float,
    target_seconds: float,
    max_seconds: float,
    snap_tolerance_ms: int = SNAP_TOLERANCE_MS,
    min_edge_gap_ms: int = MIN_EDGE_GAP_MS,
    frame_ms: int = FRAME_MS,
) -> ReferenceWindowSelection:
    """Waehlt das Referenzfenster aus Wortvorschlaegen und nachgewiesener Stille.

    Es werden alle moeglichen Start-/Endpaarungen bewertet, nicht nur das naehkste.
    Die Bewertungsreihenfolge `key` entscheidet: zuerst saubere Grenzen, dann die
    geringste Robustheit beider Grenzen, dann die Nahe zum Zielzeitfenster.
    """
    if not 0 < min_seconds <= target_seconds <= max_seconds:
        raise ValueError("Ungueltige Dauergrenzen fuer das Referenzsample")
    if frame_ms <= 0 or min_edge_gap_ms < 0 or snap_tolerance_ms < 0:
        raise ValueError("Ungueltige Frame- oder Abstandsparameter fuer das Referenzsample")

    words = sorted(word_hints, key=lambda item: item.start)
    intervals = sorted(silence_intervals, key=lambda item: (item.start, item.end))

    # Beides wird gebraucht: ohne Woerter kein Anhalt, ohne Stille keine zulässige Grenze.
    if not words:
        raise AudioError("Keine Wortzeitmarkierungen fuer die Referenzauswahl")
    if not intervals:
        raise AudioError("Keine nachgewiesene Stille fuer die Referenzgrenzen")
    for word in words:
        if (
            not math.isfinite(word.start)
            or not math.isfinite(word.end)
            or word.start < 0
            or word.end <= word.start
        ):
            raise AudioError("Ungueltige Wortzeitmarkierungen (Start nach Ende)")
    for interval in intervals:
        if (
            not math.isfinite(interval.start)
            or not math.isfinite(interval.end)
            or interval.start < 0
            or interval.end <= interval.start
        ):
            raise AudioError("Ungueltige Stilleintervalle fuer die Referenzgrenzen")

    # Zu kurzer Anteil: hier hilft kein Fenster, weil jede Grenze eine Wortgrenze waere.
    if _to_ms(words[-1].end) - _to_ms(words[0].start) < min_seconds * 1000:
        return _fallback(words, intervals, frame_ms=frame_ms, min_edge_gap_ms=min_edge_gap_ms)

    starts = _candidates(words, intervals, frame_ms, snap_tolerance_ms, min_edge_gap_ms, side="start")
    ends = _candidates(words, intervals, frame_ms, snap_tolerance_ms, min_edge_gap_ms, side="end")

    if not starts or not ends:
        raise AudioError(
            "Keine zulaessige Schnittgrenze in nachgewiesener Stille gefunden "
            f"(mindestens {min_edge_gap_ms} ms Stille an der Wortgrenze)"
        )

    target_ms = round(target_seconds * 1000)
    min_ms = min_seconds * 1000
    max_ms = max_seconds * 1000
    best: ReferenceWindowSelection | None = None
    best_key: tuple[int, ...] | None = None

    for start in starts:
        for end in ends:
            duration_ms = end.position_ms - start.position_ms
            if duration_ms < min_ms or duration_ms > max_ms or duration_ms <= 0:
                continue
            # Sortierschluessel in fallender Guete: sauber vor snapped, robust vor
            # unrobust, Zielzeit vor Zeitabweichung. Der letzte Wert bricht Gleichstand.
            key = (
                1 if start.quality == QUALITY_CLEAN else 0,
                1 if end.quality == QUALITY_CLEAN else 0,
                min(start.robustness_ms, end.robustness_ms),
                -abs(duration_ms - target_ms),
                duration_ms,
            )
            if best is None or key > best_key:
                best = _selection(start, end, words)
                best_key = key

    if best is None:
        raise AudioError(
            "Kein Referenzfenster mit nachgewiesener Stille an beiden Grenzen gefunden "
            f"({min_seconds}-{max_seconds} s, mindestens {min_edge_gap_ms} ms Stille an der Grenze)"
        )

    return best


def _to_ms(seconds: float) -> int:
    """Sekunden in ganze Millisekunden umrechnen.

    Auf Millisekundenbasis wird gerechnet, damit Fluktuationen durch
    Fließkommarundung die Fenstergrenzen nicht verschieben.
    """
    return int(round(seconds * 1000))


def _candidates(
    words: list[WordInterval],
    intervals: list[SilenceInterval],
    frame_ms: int,
    snap_tolerance_ms: int,
    min_edge_gap_ms: int,
    *,
    side: str,
) -> list[BoundaryCandidate]:
    """Zulaessige Grenzkandidaten fuer Start oder Ende sammeln.

    Die zulaessige Zone ist der Uberlappungsbereich von Stilleintervall und
    Toleranzband um die Wortgrenze: am Start muss die Grenze vor dem Wort liegen
    (mindestens min_edge_gap_ms davor), am Ende danach. dict verhindert doppelte
    Kandidaten auf derselben Position; pro Wortpaar wird nur der robusteste behalten.
    """
    candidates: dict[int, BoundaryCandidate] = {}

    for word in words:
        hint_ms = _to_ms(word.start if side == "start" else word.end)
        for interval in intervals:
            interval_lo_ms = _to_ms(interval.start)
            interval_hi_ms = _to_ms(interval.end)
            if side == "start":
                # Start: Wort liegt innerhalb des Intervalls, Grenze muss davor bleiben.
                lo_ms = max(interval_lo_ms, hint_ms - snap_tolerance_ms)
                hi_ms = min(interval_hi_ms, hint_ms - min_edge_gap_ms)
            else:
                # Ende: Grenze muss mindestens min_edge_gap_ms nach dem Wort liegen.
                lo_ms = max(interval_lo_ms, hint_ms + min_edge_gap_ms)
                hi_ms = min(interval_hi_ms, hint_ms + snap_tolerance_ms)
            if lo_ms > hi_ms:
                continue

            quality = QUALITY_CLEAN if interval_lo_ms <= hint_ms <= interval_hi_ms else QUALITY_SNAPPED
            # integer millisecond grid: no float drift between the frame index and the
            # allowed range, so a candidate can never leave the measured interval
            best_for_pair: BoundaryCandidate | None = None
            for frame in range(-(-lo_ms // frame_ms), hi_ms // frame_ms + 1):
                candidate = _candidate(frame * frame_ms, hint_ms, quality, interval, side, frame_ms)
                if candidate.gap_ms < min_edge_gap_ms or candidate.margin_ms < 0:
                    continue
                if best_for_pair is None or _tie_break(candidate) > _tie_break(best_for_pair):
                    best_for_pair = candidate

            if best_for_pair is None:
                continue
            if best_for_pair.position_ms not in candidates or best_for_pair.robustness_ms > candidates[best_for_pair.position_ms].robustness_ms:
                candidates[best_for_pair.position_ms] = best_for_pair

    return sorted(candidates.values(), key=lambda item: item.position_ms)


def _tie_break(candidate: BoundaryCandidate) -> tuple[int, int, int]:
    """Vergleichsschluessel innerhalb eines Wort-Intervall-Paares.

    Zuerst Robustheit, dann Randabstand, dann die Nahe zur eigentlichen Wortgrenze.
    """
    return (
        candidate.robustness_ms,
        candidate.margin_ms,
        -abs(candidate.word_hint_ms - candidate.position_ms),
    )


def _candidate(
    position_ms: int,
    hint_ms: int,
    quality: str,
    interval: SilenceInterval,
    side: str,
    frame_ms: int,
) -> BoundaryCandidate:
    """Einen Kandidaten auf einer Frameposition bewerten.

    `gap_ms` ist immer der Abstand zur Wortgrenze (Richtung seitabhängig),
    `margin_ms` der kleinste Abstand zum Intervallrand.
    """
    gap_ms = hint_ms - position_ms if side == "start" else position_ms - hint_ms
    margin_ms = min(position_ms - _to_ms(interval.start), _to_ms(interval.end) - position_ms)

    return BoundaryCandidate(
        position_ms=position_ms,
        quality=quality,
        word_hint_ms=hint_ms,
        gap_ms=gap_ms,
        margin_ms=margin_ms,
        robustness_ms=min(gap_ms, margin_ms),
        interval_start_ms=_to_ms(interval.start),
        interval_end_ms=_to_ms(interval.end),
        source=interval.source,
    )


def _selection(start: BoundaryCandidate, end: BoundaryCandidate, words: list[WordInterval]) -> ReferenceWindowSelection:
    """Kandidatenpaar in die Ergebnisform umwandeln.

    `word_count` zaehlt nur Woerter, die vollstaendig im Fenster liegen - ein
    angeschnittenes Wort waehre im ausgeschnittenen Sample nicht mehr hoerbar.
    """
    start_ms, end_ms = start.position_ms, end.position_ms
    word_count = sum(
        1
        for word in words
        if start_ms <= _to_ms(word.start) and _to_ms(word.end) <= end_ms
    )
    return ReferenceWindowSelection(
        start=start_ms / 1000.0,
        end=end_ms / 1000.0,
        start_quality=start.quality,
        end_quality=end.quality,
        start_gap_ms=start.gap_ms,
        end_gap_ms=end.gap_ms,
        fallback=False,
        word_count=word_count,
        start_hint=start.word_hint_ms / 1000.0,
        end_hint=end.word_hint_ms / 1000.0,
        start_margin_ms=start.margin_ms,
        end_margin_ms=end.margin_ms,
        start_interval=(start.interval_start_ms / 1000.0, start.interval_end_ms / 1000.0),
        end_interval=(end.interval_start_ms / 1000.0, end.interval_end_ms / 1000.0),
        start_source=start.source,
        end_source=end.source,
    )


def _fallback(
    words: list[WordInterval],
    intervals: list[SilenceInterval],
    *,
    frame_ms: int,
    min_edge_gap_ms: int,
) -> ReferenceWindowSelection:
    """Notfenster, wenn kein zulässiges Stillefenster existiert.

    Hier werden die Wortgrenzen selbst benutzt. Das Ergebnis ist als `fallback`
    gekennzeichnet, damit die Anwendung die Grenzen nicht als nachgewiesene Stille
    ausgibt. Der Qualitaetsvermerk bleibt nur erhalten, wenn der Abstand zum
    Intervallrand gross genug ist.
    """
    first, last = words[0], words[-1]
    start_ms = _align_ms(_to_ms(first.start), frame_ms)
    end_ms = _align_ms(_to_ms(last.end), frame_ms)
    start_gap_ms, end_gap_ms = 0, 0
    start_quality, end_quality = QUALITY_FALLBACK, QUALITY_FALLBACK
    start_source, end_source = SOURCE_ENERGY, SOURCE_ENERGY

    for interval in intervals:
        interval_lo_ms, interval_hi_ms = _to_ms(interval.start), _to_ms(interval.end)
        if interval_lo_ms <= _to_ms(first.start) <= interval_hi_ms:
            start_quality = QUALITY_CLEAN
            start_source = interval.source
            start_gap_ms = max(start_gap_ms, _to_ms(first.start) - interval_lo_ms)
        if interval_lo_ms <= _to_ms(last.end) <= interval_hi_ms:
            end_quality = QUALITY_CLEAN
            end_source = interval.source
            end_gap_ms = max(end_gap_ms, interval_hi_ms - _to_ms(last.end))

    return ReferenceWindowSelection(
        start=start_ms / 1000.0,
        end=end_ms / 1000.0,
        start_quality=start_quality if start_gap_ms >= min_edge_gap_ms else QUALITY_FALLBACK,
        end_quality=end_quality if end_gap_ms >= min_edge_gap_ms else QUALITY_FALLBACK,
        start_gap_ms=start_gap_ms,
        end_gap_ms=end_gap_ms,
        fallback=True,
        word_count=len(words),
        start_hint=first.start,
        end_hint=last.end,
        start_margin_ms=0,
        end_margin_ms=0,
        start_interval=None,
        end_interval=None,
        start_source=start_source,
        end_source=end_source,
    )


def _align_ms(seconds_ms: int, frame_ms: int) -> int:
    """Auf die naechste Frameposition runden, damit Grenzen zu Messblöcken passen."""
    return int(round(seconds_ms / frame_ms)) * frame_ms
