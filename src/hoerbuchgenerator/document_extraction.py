"""Text aus TXT-, PDF- und EPUB-Dateien gewinnen.

Ziel ist reiner Text für die Synthese. Dabei geht es nicht nur um das Lesen, sondern auch
um das Weglassen: Kopfzeilen, Fußzeilen, Seitenzahlen und verborgene Inhalte gehören nicht
zum Hörbuchtext.

Alle Grenzen werden beim Lesen geprüft, nicht danach. Eine Archivdatei könnte sonst zuerst
ihren Inhalt entpacken und erst im Anschluss auffallen, dass sie zu groß ist.
"""

from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import math
import posixpath
import re
from pathlib import Path
import unicodedata
from urllib.parse import unquote, urlsplit
import zipfile
import xml.etree.ElementTree as ET

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

from hoerbuchgenerator.synthesis import MAX_TEXT_BYTES


SUPPORTED_SYNTHESIS_INPUTS = {".txt", ".pdf", ".epub"}
# pdfplumber sammelt Wörter nach Lage; die Anteile beziehen sich auf die Seitenhöhe.
_PDF_MARGIN_RATIO = 0.08
# Ein etwas weiterer Bereich: hier wird nur geprüft, ob eine Zeile eine wiederkehrende
# Kopf- oder Fußzeile sein könnte. Entschieden wird das erst über die Häufigkeit.
_PDF_EDGE_CANDIDATE_RATIO = 0.12
_PDF_MAX_SCAN_BYTES = MAX_TEXT_BYTES * 2
_EPUB_MAX_ENTRIES = 5000
_EPUB_MAX_CONTENT_FILES = 1000
_EPUB_MAX_METADATA_BYTES = 1024 * 1024
_EPUB_MAX_CONTENT_BYTES = MAX_TEXT_BYTES * 2
# Seitenzahlen können Zahlen oder römische Zahlen sein, auch mit Bindestrich und dem
# Zusatz "Seite x von y".
_PAGE_NUMBER = re.compile(
    r"^(?:(?:page|seite)\s*)?(?:[-–—]\s*)?"
    r"(?:\d{1,5}|[ivxlcdm]{1,8})"
    r"(?:\s*(?:/|von|of)\s*\d{1,5})?(?:\s*[-–—])?$",
    re.IGNORECASE,
)
# Tags, die einen eigenen Absatz beginnen; hier wird ein Zeilenumbruch eingefügt.
_BLOCK_TAGS = {
    "address",
    "article",
    "blockquote",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "p",
    "section",
    "tr",
}
# Tags ohne gesprochenen Inhalt.
_SKIP_TAGS = {
    "footer",
    "head",
    "header",
    "link",
    "meta",
    "nav",
    "noscript",
    "script",
    "style",
    "svg",
    "title",
}
# Klassen, die auf Kopf- und Fußzeilen deuten; diese Zeilen gehören nicht zum Text.
_SKIP_CLASSES = {
    "footer",
    "header",
    "page-footer",
    "page-header",
    "page-number",
    "pagenum",
    "running-footer",
    "running-header",
}


class DocumentExtractionError(ValueError):
    """Fachlicher Extraktionsfehler mit Fehlercode für die API.

    Der Code bleibt stabil, die Botschaft ist für Leser geschrieben.
    """

    def __init__(self, message: str, *, code: str = "document_extraction_failed"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SynthesisInput:
    """Eine Textquelle für die Synthese.

    `read_chunk` ist eine Funktion statt eines Dateipfads, weil die Quelle ein Formularwort,
    eine hochgeladene Datei oder ein Archivteil sein kann.
    """

    name: str
    filename: str
    read_chunk: Callable[[int], Awaitable[bytes]]


def extract_document_text(path: Path, *, max_bytes: int = MAX_TEXT_BYTES) -> str:
    """Text einer Datei lesen, säubern und auf die Größe prüfen.

    utf-8-sig überspringt die Bytefolge am Dateianfang, die manche Editoren voranstellen;
    ohne sie wäre sie Teil des Textes.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SYNTHESIS_INPUTS:
        raise DocumentExtractionError(
            "Erlaubt sind TXT-, PDF- und EPUB-Dateien."
        )
    if max_bytes < 0:
        raise ValueError("max_bytes darf nicht negativ sein")

    try:
        if suffix == ".txt":
            text = path.read_text(encoding="utf-8-sig")
        elif suffix == ".pdf":
            text = _extract_pdf(path)
        else:
            text = _extract_epub(path, max_bytes=max_bytes)
    except UnicodeDecodeError as error:
        raise DocumentExtractionError(
            "Die TXT-Datei ist nicht als UTF-8 lesbar."
        ) from error
    except OSError as error:
        raise DocumentExtractionError(
            "Die Dokumentdatei konnte nicht gelesen werden."
        ) from error

    text = _clean_text(text)
    if not text:
        raise DocumentExtractionError(
            "Aus der Datei konnte kein Text extrahiert werden."
        )
    if len(text.encode("utf-8")) > max_bytes:
        raise DocumentExtractionError(
            "Der extrahierte Text ueberschreitet das Uploadlimit.",
            code="text_too_large",
        )
    return text


def _extract_pdf(path: Path) -> str:
    """PDF lesen und wiederkehrende Kopf- und Fußzeilen entfernen.

    Erste Runde: Zeilen je Seite sammeln. Zweite Runde: was auf der Hälfte oder mehr der
    Seiten an derselben Stelle wiederkehrt, gilt als Kopf- oder Fußzeile. Eine Zeile, die
    nur einmal vorkommt, bleibt stehen - sie wäre inhaltlicher Text.
    """
    try:
        with pdfplumber.open(path) as document:
            pages = []
            scanned_bytes = 0
            for page in document.pages:
                lines = _pdf_page_lines(page)
                scanned_bytes += sum(
                    len(str(line["text"]).encode("utf-8"))
                    for line in lines
                )
                if scanned_bytes > _PDF_MAX_SCAN_BYTES:
                    # Abbruch während des Lesens, nicht nach dem Lesen des ganzen PDF.
                    raise DocumentExtractionError(
                        "Das PDF enthaelt zu viel extrahierbaren Text.",
                        code="text_too_large",
                    )
                pages.append(lines)
    except DocumentExtractionError:
        # Fachliche Fehler bleiben erhalten; eine allgemeine PDF-Fehlermeldung würde den
        # Grund verschleiern.
        raise
    except (OSError, ValueError, PdfminerException) as error:
        raise DocumentExtractionError(
            "Das PDF ist beschaedigt, verschluesselt oder nicht lesbar."
        ) from error

    if not pages:
        return ""

    # Kopfzeilen werden über ihre Häufigkeit erkannt, nicht über ihre Lage allein: eine echte
    # Überschrift auf der ersten Seite bleibt erhalten.
    repeated_edges: dict[str, set[int]] = defaultdict(set)
    for page_index, lines in enumerate(pages):
        for line in lines:
            if line["edge_candidate"]:
                repeated_edges[_header_key(line["text"])].add(page_index)
    # Schwelle: mindestens zwei Seiten, sonst wäre eine einzelne Seite schon "wiederkehrend".
    repeat_threshold = max(2, math.ceil(len(pages) / 2))
    repeated_keys = {
        key
        for key, page_indices in repeated_edges.items()
        if len(page_indices) >= repeat_threshold
    }

    page_texts = []
    for lines in pages:
        kept = []
        for line in lines:
            if line["in_margin"]:
                continue
            if line["edge_candidate"] and (
                _PAGE_NUMBER.fullmatch(line["text"].strip())
                or _header_key(line["text"]) in repeated_keys
            ):
                continue
            kept.append(line["text"])
        page_texts.append("\n".join(kept))
    return "\n\n".join(page_texts)


def _pdf_page_lines(page) -> list[dict[str, object]]:
    """Wörter zu Zeilen gruppieren und ihre Lage merken.

    Zwei Wörter gehören zur selben Zeile, wenn ihr Höhenabstand kleiner als drei Punkte ist.
    Ohne diese Gruppierung hinge die Reihenfolge des Textes von der Zeichenordnung ab, nicht
    vom Satz auf der Seite.
    """
    words = page.extract_words(
        x_tolerance=3,
        y_tolerance=3,
        keep_blank_chars=False,
        use_text_flow=False,
    )
    grouped: list[list[dict[str, object]]] = []
    for word in sorted(words, key=lambda item: (item["top"], item["x0"])):
        if not grouped or abs(word["top"] - grouped[-1][0]["top"]) > 3:
            grouped.append([word])
        else:
            grouped[-1].append(word)

    lines = []
    for group in grouped:
        text = " ".join(str(word["text"]) for word in group).strip()
        if not text:
            continue
        top = min(float(word["top"]) for word in group)
        bottom = max(float(word["bottom"]) for word in group)
        height = float(page.height)
        lines.append(
            {
                "text": text,
                "in_margin": (
                    top <= height * _PDF_MARGIN_RATIO
                    or bottom >= height * (1 - _PDF_MARGIN_RATIO)
                ),
                "edge_candidate": (
                    top <= height * _PDF_EDGE_CANDIDATE_RATIO
                    or bottom >= height * (1 - _PDF_EDGE_CANDIDATE_RATIO)
                ),
            }
        )
    return lines


def _extract_epub(path: Path, *, max_bytes: int) -> str:
    """EPUB lesen: Inhaltsdateien in der Lesereihenfolge.

    Die Lesereihenfolge steht im spine, nicht in der Ordnung des Archivs. Ein EPUB kann viele
    Dateien enthalten, die nicht gelesen werden (Bilder, Styles, Navigation); nur die
    xhtml-Einträge des spine werden gelesen.
    """
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > _EPUB_MAX_ENTRIES:
                raise DocumentExtractionError(
                    "Das EPUB enthaelt zu viele Archiveintraege."
                )
            # Ohne diese Datei ist das Archiv kein EPUB; der Verweis auf die Inhaltsdatei fehlt.
            if "META-INF/container.xml" not in archive.namelist():
                raise DocumentExtractionError(
                    "Das EPUB enthaelt keine gueltige Containerdatei."
                )

            container = ET.fromstring(
                _read_zip_member(
                    archive,
                    "META-INF/container.xml",
                    _EPUB_MAX_METADATA_BYTES,
                )
            )
            rootfile = next(
                (
                    element.get("full-path")
                    for element in container.iter()
                    if _local_name(element.tag) == "rootfile"
                    and element.get("full-path")
                ),
                None,
            )
            if rootfile is None:
                raise DocumentExtractionError(
                    "Das EPUB verweist auf keine Inhaltsdatei."
                )
            package_path = _safe_archive_path(rootfile)
            package = ET.fromstring(
                _read_zip_member(
                    archive,
                    package_path,
                    _EPUB_MAX_METADATA_BYTES,
                )
            )
            manifest = {
                element.get("id"): element
                for element in package.iter()
                if _local_name(element.tag) == "item" and element.get("id")
            }
            spine = next(
                (
                    element
                    for element in package.iter()
                    if _local_name(element.tag) == "spine"
                ),
                None,
            )
            if spine is None:
                raise DocumentExtractionError(
                    "Das EPUB enthaelt keine gueltige Lesereihenfolge."
                )

            # Nonlineare Einträge sind Anhänge; zur Lesereihenfolge gehören die linearen.
            itemrefs = [
                itemref
                for itemref in spine
                if _local_name(itemref.tag) == "itemref"
                and itemref.get("linear", "yes").lower() != "no"
            ]
            if len(itemrefs) > _EPUB_MAX_CONTENT_FILES:
                raise DocumentExtractionError(
                    "Das EPUB enthaelt zu viele Inhaltsdateien."
                )

            documents: list[str] = []
            total_content_bytes = 0
            base_path = posixpath.dirname(package_path)
            for itemref in itemrefs:
                item = manifest.get(itemref.get("idref"))
                if item is None:
                    continue
                # Navigation und Nicht-XHTML gehören nicht zum gesprochenen Text.
                properties = set((item.get("properties") or "").split())
                media_type = item.get("media-type", "").lower()
                if "nav" in properties or media_type not in {
                    "application/xhtml+xml",
                    "text/html",
                }:
                    continue
                href = item.get("href")
                if not href:
                    continue
                content_path = _safe_archive_path(href, base_path)
                # Das Restbudget wird pro Datei berechnet, damit die Summe die Grenze hält.
                available = _EPUB_MAX_CONTENT_BYTES - total_content_bytes
                content = _read_zip_member(archive, content_path, available)
                total_content_bytes += len(content)
                root = ET.fromstring(content)
                text = _extract_xhtml(root)
                if text:
                    documents.append(text)
            return _join_epub_documents(documents, max_bytes)
    except DocumentExtractionError:
        raise
    except (
        OSError,
        KeyError,
        RuntimeError,
        UnicodeDecodeError,
        ET.ParseError,
        zipfile.BadZipFile,
    ) as error:
        raise DocumentExtractionError(
            "Das EPUB ist beschaedigt oder enthaelt unlesbare Inhalte."
        ) from error


def _read_zip_member(
    archive: zipfile.ZipFile,
    name: str,
    max_bytes: int,
) -> bytes:
    """Ein Archivteil lesen, ohne über die Grenze zu lesen.

    Ein Teil kann im Archiv größer sein als sein gepackter Wert; deshalb wird ein Zeichen
    mehr als die Grenze erlaubt und dann geprüft.
    """
    if max_bytes < 0:
        raise DocumentExtractionError(
            "Der extrahierte EPUB-Inhalt ueberschreitet das Uploadlimit.",
            code="text_too_large",
        )
    info = archive.getinfo(name)
    # Das Bit 0x1 bedeutet verschlüsselt; ohne Passwort ist ein solcher Inhalt nicht lesbar.
    if info.flag_bits & 0x1:
        raise DocumentExtractionError("Verschluesselte EPUB-Inhalte werden nicht unterstuetzt.")
    if info.file_size > max_bytes:
        raise DocumentExtractionError(
            "Der EPUB-Inhalt ueberschreitet das Verarbeitungsgrenzlimit.",
            code="text_too_large",
        )
    with archive.open(info) as member:
        content = member.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise DocumentExtractionError(
            "Der EPUB-Inhalt ueberschreitet das Verarbeitungsgrenzlimit.",
            code="text_too_large",
        )
    return content


def _safe_archive_path(reference: str, base_path: str = "") -> str:
    """Archivpfad prüfen.

    Ein EPUB kann auf eine Adresse außerhalb des Archivs verweisen: ein URL, ein absoluter
    Pfad oder ein Pfad, der mit `..` aus dem Archiv herausführt. Solche Verweise werden
    abgelehnt, sonst läge ein Lesen außerhalb des Archivs nahe.
    """
    parsed = urlsplit(reference)
    if parsed.scheme or parsed.netloc:
        raise DocumentExtractionError(
            "Das EPUB verweist auf unzulaessige externe Inhalte."
        )
    path = unquote(parsed.path)
    if not path or path.startswith("/"):
        raise DocumentExtractionError("Das EPUB enthaelt einen ungueltigen Archivpfad.")
    normalized = posixpath.normpath(posixpath.join(base_path, path))
    if normalized in {"", ".", ".."} or normalized.startswith("../"):
        raise DocumentExtractionError("Das EPUB enthaelt einen ungueltigen Archivpfad.")
    return normalized


def _extract_xhtml(root: ET.Element) -> str:
    """XHTML in Text umwandeln, ohne verborgene Inhalte.

    Der Besucher folgt dem Baum und überspringt Markierung, die kein gesprochener Inhalt ist:
    Kopf- und Fußzeilen, Navigation, Inhaltsverzeichnis, Seitenumbrüche und alles, was über
    aria-hidden oder das hidden-Merkmal versteckt ist.
    """
    fragments: list[str] = []

    def visit(element: ET.Element) -> None:
        tag = _local_name(element.tag)
        attributes = {
            _local_name(key): value
            for key, value in element.attrib.items()
        }
        # Diese Merkmale kennzeichnen Blöcke, die beim Lesen übersprungen werden.
        classes = set((attributes.get("class") or "").lower().split())
        roles = set((attributes.get("role") or "").lower().split())
        epub_types = set((attributes.get("type") or "").lower().split())
        if (
            tag in _SKIP_TAGS
            or classes.intersection(_SKIP_CLASSES)
            or roles.intersection({"doc-pagebreak", "doc-toc"})
            or "pagebreak" in epub_types
            or "hidden" in attributes
            or attributes.get("aria-hidden", "").lower() == "true"
        ):
            return

        block = tag in _BLOCK_TAGS
        if block:
            fragments.append("\n")
        if element.text:
            fragments.append(element.text)
        for child in element:
            visit(child)
            if child.tail:
                fragments.append(child.tail)
        if tag == "br" or block:
            fragments.append("\n")

    visit(root)
    return _clean_text("".join(fragments))


def _join_epub_documents(documents: list[str], max_bytes: int) -> str:
    """Einzelne Inhaltsdateien verbinden und wiederkehrende Kopf- und Fußzeilen entfernen.

    Das gleiche Verfahren wie beim PDF, aber auf Dokumentebene: eine Zeile, die in der Hälfte
    oder mehr der Inhaltsdateien an erster oder letzter Stelle steht, ist eine Wiederholung
    und kein Inhalt.
    """
    if not documents:
        return ""
    repeat_threshold = max(2, math.ceil(len(documents) / 2))
    first_counts: dict[str, int] = defaultdict(int)
    last_counts: dict[str, int] = defaultdict(int)
    for text in documents:
        paragraphs = [line.strip() for line in text.splitlines() if line.strip()]
        if paragraphs:
            first_counts[_header_key(paragraphs[0])] += 1
            last_counts[_header_key(paragraphs[-1])] += 1
    repeated_first = {
        key for key, count in first_counts.items() if count >= repeat_threshold
    }
    repeated_last = {
        key for key, count in last_counts.items() if count >= repeat_threshold
    }

    cleaned = []
    for text in documents:
        paragraphs = [
            paragraph.strip()
            for paragraph in re.split(r"\n\s*\n+", text)
            if paragraph.strip()
        ]
        if paragraphs and _header_key(paragraphs[0]) in repeated_first:
            paragraphs.pop(0)
        if paragraphs and _header_key(paragraphs[-1]) in repeated_last:
            paragraphs.pop()
        if paragraphs:
            cleaned.append("\n".join(paragraphs))
    result = "\n\n".join(cleaned)
    if len(result.encode("utf-8")) > max_bytes:
        raise DocumentExtractionError(
            "Der extrahierte Text ueberschreitet das Uploadlimit.",
            code="text_too_large",
        )
    return result


def _header_key(text: str) -> str:
    """Vergleichsschlüssel für eine Kopfzeile.

    Zahlen werden durch `#` ersetzt, damit "Seite 12" und "Seite 13" als dieselbe
    Wiederholung zählen. casefold und NFKC holen verschiedene Schreibweisen desselben Wortes
    auf eine Form.
    """
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"\d+", "#", normalized)
    return " ".join(normalized.split())


def _local_name(tag: str) -> str:
    """Name eines XML-Tags ohne Namensraum und ohne Präfix, in kleiner Schreibweise."""
    return tag.rsplit("}", 1)[-1].split(":")[-1].lower()


def _clean_text(text: str) -> str:
    """Zeilenumbrüche einheitlich machen und mehrere Leerzeilen zu einer zusammenziehen."""
    lines = [
        line.strip()
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    cleaned: list[str] = []
    blank_lines = 0
    for line in lines:
        if line:
            cleaned.append(line)
            blank_lines = 0
        elif cleaned and blank_lines == 0:
            cleaned.append("")
            blank_lines = 1
    return "\n".join(cleaned).strip()
