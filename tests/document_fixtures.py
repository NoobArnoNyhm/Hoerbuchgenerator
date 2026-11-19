from io import BytesIO
import zipfile


def make_pdf_bytes(pages: list[list[tuple[str, int]]]) -> bytes:
    page_count = len(pages)
    font_number = 3 + page_count * 2
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: (
            f"<< /Type /Pages /Kids "
            f"[{' '.join(f'{3 + index} 0 R' for index in range(page_count))}] "
            f"/Count {page_count} >>"
        ).encode("ascii"),
        font_number: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }

    for index, lines in enumerate(pages):
        page_number = 3 + index
        content_number = 3 + page_count + index
        commands = []
        for text, y in lines:
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            commands.append(
                f"BT /F1 12 Tf 72 {y} Td ({escaped}) Tj ET"
            )
        content = "\n".join(commands).encode("latin-1")
        objects[page_number] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_number} 0 R >> >> "
            f"/Contents {content_number} 0 R >>"
        ).encode("ascii")
        objects[content_number] = (
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content
            + b"\nendstream"
        )

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number in range(1, font_number + 1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(objects[number])
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {font_number + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer\n<< /Size {font_number + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def make_epub_bytes(chapters: list[str]) -> bytes:
    manifest_items = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" '
        'properties="nav"/>'
    ]
    spine_items = []
    files = {
        "mimetype": b"application/epub+zip",
        "META-INF/container.xml": b"""<?xml version="1.0"?>
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
  <rootfiles><rootfile full-path="OPS/package.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>""",
        "OPS/nav.xhtml": b"""<html xmlns="http://www.w3.org/1999/xhtml"><body>
<nav><h1>Navigation must not be read.</h1></nav></body></html>""",
    }
    for index, chapter in enumerate(chapters, start=1):
        item_id = f"chapter-{index}"
        href = f"text/chapter-{index}.xhtml"
        manifest_items.append(
            f'<item id="{item_id}" href="{href}" '
            'media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{item_id}"/>')
        files[f"OPS/{href}"] = chapter.encode("utf-8")

    package = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
        'unique-identifier="book-id"><metadata>'
        '<dc:identifier xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'id="book-id">test-book</dc:identifier></metadata>'
        f'<manifest>{"".join(manifest_items)}</manifest>'
        f'<spine>{"".join(spine_items)}</spine></package>'
    )
    files["OPS/package.opf"] = package.encode("utf-8")

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "mimetype",
            files.pop("mimetype"),
            compress_type=zipfile.ZIP_STORED,
        )
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()
