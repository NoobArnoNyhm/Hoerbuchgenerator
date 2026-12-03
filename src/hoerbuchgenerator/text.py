"""Textaufbereitung für die Hörbuchsynthese.

Der Text wird zuerst in Absätze, dann in sprechbare Abschnitte zerlegt. Ein Chunk
ist die Arbeitseinheit, die Qwen3-TTS pro Aufruf erhält: zu lange Abschnitte
verschlechtern die Aussprache und verlängern die Laufzeit.
"""

import re


def _split_long_segment(segment: str, max_chars: int) -> list[str]:
    """Zerlegt einen Abschnitt in Stücke bis maximal max_chars Zeichen.

    Einzelne Wörter, die länger als max_chars sind, werden hart nach max_chars
    Zeichen abgeschnitten. Das ist die einzige Möglichkeit, die Obergrenze
    einzuhalten, wenn ein Wort nicht weiter teilbar ist.
    """
    words = segment.split()
    pieces: list[str] = []
    current = ""

    for word in words:
        if len(word) > max_chars:
            # Das Wort allein sprengt das Limit: vorheriges Stück sichern, Wort hart teilen.
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(word[index:index + max_chars] for index in range(0, len(word), max_chars))
            continue

        candidate = f"{current} {word}" if current else word
        if len(candidate) > max_chars:
            # Grenze erreicht: aktuelles Stück ablegen, Wort beginnt ein neues Stück.
            pieces.append(current)
            current = word
        else:
            current = candidate

    if current:
        pieces.append(current)
    return pieces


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


def chunk_text(text: str, max_chars: int = 600, min_chars: int = 5) -> list[str]:
    """Absätze in sprechbare Chunks aufteilen.

    Reihenfolge: Absatz -> Satz -> Wortstück. Anschließend werden sehr kurze
    Chunks mit dem Folgechunk verschmolzen, wenn die Kombination noch in
    max_chars passt.
    """
    if max_chars < 1 or min_chars < 0 or min_chars > max_chars:
        raise ValueError("Ungueltige Chunk-Grenzen")

    paragraphs = split_paragraphs(text)
    if not paragraphs:
        raise ValueError("Der Text darf nicht leer sein")

    segments: list[str] = []
    for paragraph in paragraphs:
        # Lookbehind trennt nach Satzzeichen, ohne das Satzzeichen zu verlieren.
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        for sentence in sentences:
            segments.extend(_split_long_segment(sentence.strip(), max_chars))

    # Gierig zu Chunks füllen: ein Segment ist ein Satz oder ein Wortstück.
    chunks: list[str] = []
    current = ""
    for segment in segments:
        candidate = f"{current} {segment}" if current else segment
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = segment
    if current:
        chunks.append(current)

    # Nacharbeit: einzelne zu kurze Chunks mit dem Nachbarchunk verbinden.
    index = 0
    while index < len(chunks) - 1:
        if len(chunks[index]) < min_chars and len(chunks[index]) + 1 + len(chunks[index + 1]) <= max_chars:
            # Das Zusammenziehen verkürzt die Liste, index bleibt daher auf derselben Stelle.
            chunks[index:index + 2] = [f"{chunks[index]} {chunks[index + 1]}"]
        else:
            index += 1

    return chunks
