"""Textaufbereitung für die Hörbuchsynthese.

Der Text wird zuerst in Absätze, dann in sprechbare Abschnitte zerlegt. Ein Chunk
ist die Arbeitseinheit, die Qwen3-TTS pro Aufruf erhält: zu lange Abschnitte
verschlechtern die Aussprache und verlängern die Laufzeit.
"""

import re


_ABBREVIATIONS = re.compile(
    r"(?<!\w)(?:"
    r"prof|dr|dipl|ing|nr|bzw|ca|vgl|sog|"
    r"mr|mrs|ms|mme|m|"
    r"z\s*\.\s*b|d\s*\.\s*h|u\s*\.\s*a|u\s*\.\s*ä|"
    r"u\s*\.\s*u|i\s*\.\s*d\s*\.\s*r|z\s*\.\s*t"
    r")\.",
    re.IGNORECASE,
)
_DATE = re.compile(
    r"(?<!\w)(?:0?[1-9]|[12]\d|3[01])\.\s*"
    r"(?:"
    r"(?:januar|februar|märz|april|mai|juni|juli|august|september|"
    r"oktober|november|dezember)\b|"
    r"(?:jan|feb|mär|apr|jun|jul|aug|sep|sept|okt|nov|dez)\.\s*\d{4}\b|"
    r"(?:0?[1-9]|1[0-2])\.\s*\d{4}\b"
    r")",
    re.IGNORECASE,
)
_INITIALS = re.compile(
    r"(?<!\w)(?:[A-ZÄÖÜ]\.\s*)+(?=[A-ZÄÖÜ][a-zäöüß]+)",
)
_SENTENCE_END = re.compile(
    r"""[.!?]+["'“”‘’»«›」』）)\]}]*(?=\s|$)|[。！？]["'“”‘’»«›」』）)\]}]*"""
)


def _sentence_ends(text: str) -> list[int]:
    protected = set()
    for pattern in (_ABBREVIATIONS, _DATE, _INITIALS):
        for match in pattern.finditer(text):
            protected.update(
                index for index in range(match.start(), match.end()) if text[index] == "."
            )

    return [
        match.end()
        for match in _SENTENCE_END.finditer(text)
        if match.start() not in protected or match.end() == len(text)
    ]


def split_sentences(text: str) -> list[str]:
    """Erkennt Satzenden, ohne bekannte Abkürzungen oder Daten zu teilen."""
    sentences = []
    start = 0
    for end in _sentence_ends(text):
        sentences.append(text[start:end].strip())
        start = end
    remainder = text[start:].strip()
    if remainder:
        sentences.append(remainder)
    return sentences


def split_paragraphs(text: str) -> list[str]:
    """Fasst zusammenhängende Zeilen zu je einem Absatz zusammen.

    Leere Zeilen beenden einen Absatz. Innerhalb eines Absatzes werden die Zeilen
    mit Leerzeichen verbunden, weil Zeilenumbrüche in Vorlagen meist typographisch
    und nicht inhaltlich gemeint sind (Siebseite-Umbruch statt Satzgrenze).
    """
    paragraphs: list[str] = []
    lines: list[str] = []

    for line in text.splitlines():
        line = line.strip()
        if line:
            lines.append(line)
        elif lines:
            # Leerzeile: der gesammelte Absatz ist vollständig.
            paragraphs.append(" ".join(lines))
            lines = []

    # Der letzte Absatz wird durch keine abschliessende Leerzeile beendet.
    if lines:
        paragraphs.append(" ".join(lines))
    return paragraphs


def chunk_text(text: str, min_chars: int, max_chars: int) -> list[str]:
    """Absätze an Satzenden innerhalb oder nach dem gewünschten Bereich teilen."""
    if min_chars < 1 or min_chars >= max_chars:
        raise ValueError("Ungueltige Chunk-Grenzen")

    paragraphs = split_paragraphs(text)
    if not paragraphs:
        raise ValueError("Der Text darf nicht leer sein")

    chunks: list[str] = []
    for paragraph in paragraphs:
        ends = _sentence_ends(paragraph)
        start = 0
        index = 0
        while start < len(paragraph):
            while index < len(ends) and ends[index] - start < min_chars:
                index += 1
            last_in_range = None
            while index < len(ends) and ends[index] - start <= max_chars:
                last_in_range = ends[index]
                index += 1
            if last_in_range is not None:
                end = last_in_range
            elif index < len(ends):
                end = ends[index]
                index += 1
            else:
                end = len(paragraph)
            chunks.append(paragraph[start:end])
            start = end
            while start < len(paragraph) and paragraph[start].isspace():
                start += 1
    return chunks
