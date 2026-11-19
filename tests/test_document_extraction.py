from pathlib import Path

import pytest

from document_fixtures import make_epub_bytes, make_pdf_bytes
from hoerbuchgenerator.document_extraction import (
    DocumentExtractionError,
    extract_document_text,
)


def test_pdf_extraction_removes_margin_and_repeated_running_headers(tmp_path):
    source = tmp_path / "book.pdf"
    source.write_bytes(
        make_pdf_bytes(
            [
                [
                    ("Publisher Header", 780),
                    ("Running Header 1", 715),
                    ("First body sentence.", 680),
                    ("Publisher Footer", 18),
                    ("Page 1 of 2", 30),
                ],
                [
                    ("Publisher Header", 780),
                    ("Running Header 2", 715),
                    ("Second body sentence.", 680),
                    ("Publisher Footer", 18),
                    ("Page 2 of 2", 30),
                ],
            ]
        )
    )

    text = extract_document_text(source)

    assert "First body sentence." in text
    assert "Second body sentence." in text
    assert text.index("First body sentence.") < text.index("Second body sentence.")
    assert "Publisher Header" not in text
    assert "Running Header" not in text
    assert "Publisher Footer" not in text
    assert "Page 1" not in text
    assert "Page 2" not in text


def test_pdf_without_text_layer_is_rejected_without_ocr(tmp_path):
    source = tmp_path / "scanned.pdf"
    source.write_bytes(make_pdf_bytes([[]]))

    with pytest.raises(DocumentExtractionError, match="kein Text extrahiert"):
        extract_document_text(source)


def test_pdf_keeps_repeated_body_text_just_outside_margin_band(tmp_path):
    source = tmp_path / "body-near-margin.pdf"
    source.write_bytes(
        make_pdf_bytes(
            [
                [("Repeated body sentence.", 670)],
                [("Repeated body sentence.", 670)],
            ]
        )
    )

    text = extract_document_text(source)

    assert text.count("Repeated body sentence.") == 2


def test_epub_extraction_uses_spine_and_omits_navigation_and_page_furniture(
    tmp_path,
):
    chapter_template = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:epub="http://www.idpf.org/2007/ops">
  <head><title>Metadata title</title></head>
  <body>
    <nav><p>Navigation must not be read.</p></nav>
    <p>Running book header</p>
    <header>Semantic header must not be read.</header>
    <h1>{heading}</h1>
    <p>{body}</p>
    <span epub:type="pagebreak" role="doc-pagebreak">12</span>
    <footer>Semantic footer must not be read.</footer>
    <p>Running book footer {page}</p>
  </body>
</html>"""
    source = tmp_path / "book.EPUB"
    source.write_bytes(
        make_epub_bytes(
            [
                chapter_template.format(
                    heading="Chapter One",
                    body="First EPUB body sentence.",
                    page=1,
                ),
                chapter_template.format(
                    heading="Chapter Two",
                    body="Second EPUB body sentence.",
                    page=2,
                ),
            ]
        )
    )

    text = extract_document_text(source)

    assert text.index("Chapter One") < text.index("First EPUB body sentence.")
    assert text.index("First EPUB body sentence.") < text.index("Chapter Two")
    assert text.index("Chapter Two") < text.index("Second EPUB body sentence.")
    for excluded in (
        "Metadata title",
        "Navigation must not be read",
        "Running book header",
        "Running book footer",
        "Semantic header",
        "Semantic footer",
        "doc-pagebreak",
        "12",
    ):
        assert excluded not in text


def test_epub_enforces_extracted_text_byte_limit(tmp_path):
    source = tmp_path / "book.epub"
    source.write_bytes(
        make_epub_bytes(
            [
                "<html><body><p>Long extracted content.</p></body></html>",
            ]
        )
    )

    with pytest.raises(DocumentExtractionError) as error:
        extract_document_text(source, max_bytes=8)

    assert error.value.code == "text_too_large"


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("bad.pdf", b"not a PDF", "PDF ist beschaedigt"),
        ("bad.epub", b"not a ZIP", "EPUB ist beschaedigt"),
        ("empty.epub", make_epub_bytes([]), "kein Text extrahiert"),
    ],
)
def test_unreadable_or_empty_documents_are_rejected(
    filename,
    content,
    message,
    tmp_path,
):
    source = Path(tmp_path) / filename
    source.write_bytes(content)

    with pytest.raises(DocumentExtractionError, match=message):
        extract_document_text(source)


def test_txt_extraction_keeps_existing_utf8_bom_behavior(tmp_path):
    source = tmp_path / "chapter.txt"
    source.write_bytes(b"\xef\xbb\xbfFirst paragraph.\n\nSecond paragraph.")

    assert extract_document_text(source) == "First paragraph.\n\nSecond paragraph."
