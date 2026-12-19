"""One-page PDF of the ride summary (#176), written without a third-party library.

Only the 14 standard fonts are used (Helvetica, Helvetica-Bold, WinAnsiEncoding), so no font is
embedded. Text from the route (untrusted GPX names) is escaped and limited in length.
"""

from collections.abc import Sequence

PAGE_WIDTH_PT = 595  # A4
PAGE_HEIGHT_PT = 842
MARGIN_PT = 60
TITLE_SIZE_PT = 20
TEXT_SIZE_PT = 12
ROW_SIZE_PT = 14
LINE_GAP_PT = 8
VALUE_COLUMN_PT = 300
MAX_TEXT_CHARS = 90


def _text(value: str) -> str:
    """A PDF string literal in WinAnsi (cp1252); unknown characters become "?"."""
    clean = "".join(ch if ch.isprintable() else " " for ch in value)[:MAX_TEXT_CHARS]
    raw = clean.encode("cp1252", errors="replace")
    escaped = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return "(" + escaped.decode("latin-1") + ")"


def summary_pdf(
    title: str, header: Sequence[str], rows: Sequence[tuple[str, str]], notes: Sequence[str]
) -> bytes:
    """Builds the PDF: a title, header lines, a two-column table and closing notes."""
    commands: list[str] = []
    y = PAGE_HEIGHT_PT - MARGIN_PT - TITLE_SIZE_PT

    def line(font: str, size: int, x: int, text: str) -> None:
        commands.append(f"BT /{font} {size} Tf {x} {y} Td {_text(text)} Tj ET")

    line("F2", TITLE_SIZE_PT, MARGIN_PT, title)
    y -= TITLE_SIZE_PT + LINE_GAP_PT
    for text in header:
        line("F1", TEXT_SIZE_PT, MARGIN_PT, text)
        y -= TEXT_SIZE_PT + LINE_GAP_PT // 2
    y -= LINE_GAP_PT * 2
    for label, value in rows:
        line("F1", ROW_SIZE_PT, MARGIN_PT, label)
        line("F2", ROW_SIZE_PT, VALUE_COLUMN_PT, value)
        y -= ROW_SIZE_PT + LINE_GAP_PT
    y -= LINE_GAP_PT
    for text in notes:
        line("F1", TEXT_SIZE_PT - 2, MARGIN_PT, text)
        y -= TEXT_SIZE_PT + LINE_GAP_PT // 2
    stream = "\n".join(commands).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH_PT} {PAGE_HEIGHT_PT}] "
            "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>"
        ).encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(output)
