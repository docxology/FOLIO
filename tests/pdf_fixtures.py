"""Small standards-shaped synthetic PDFs with independent literal text inputs."""

from contextlib import closing
from io import BytesIO

from pypdf import PdfWriter


def text_run(text: str, x: int = 72, y: int = 720) -> bytes:
    """Encode one literal text run drawn at a page position."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /F1 12 Tf {x} {y} Td ({escaped}) Tj ET".encode("latin-1")


def pdf_bytes(*pages: str) -> bytes:
    """Build a PDF with a catalog, page tree, Helvetica font, streams and xref."""
    return pdf_stream_bytes(*(text_run(text) for text in pages))


def pdf_stream_bytes(*streams: bytes) -> bytes:
    """Build the same PDF from one caller-supplied content stream per page."""
    kids = " ".join(f"{4 + 2 * index} 0 R" for index in range(len(streams)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(streams)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, content in enumerate(streams):
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> "
                f"/Contents {5 + 2 * index} 0 R >>"
            ).encode()
        )
        objects.append(
            f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream"
        )
    result = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(result))
        result.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(result)
    result.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        result.extend(f"{offset:010d} 00000 n \n".encode())
    result.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
        ).encode()
    )
    return bytes(result)


def encrypted_pdf() -> bytes:
    """Use the pinned writer's supported RC4 fixture without crypto extras."""
    with (
        BytesIO(pdf_bytes("Private synthetic fixture")) as source,
        BytesIO() as output,
        closing(PdfWriter(clone_from=source)) as writer,
    ):
        writer.encrypt("fixture-password", algorithm="RC4-128")
        _ = writer.write(output)
        return output.getvalue()
