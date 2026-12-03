"""Synthetic OOXML fixtures with no private source content."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

_CONTENT_TYPES = b"""<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml"
ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_RELATIONSHIPS = b"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1"
Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
Target="word/document.xml"/>
</Relationships>"""
WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def document_xml(body: str) -> bytes:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<w:document xmlns:w="{WORD_NAMESPACE}"><w:body>{body}</w:body></w:document>'
    ).encode()


def docx_bytes(
    body: str,
    *,
    extra_members: tuple[tuple[str, bytes], ...] = (),
    compressed: bool = False,
) -> bytes:
    return docx_package(document_xml(body), extra_members=extra_members, compressed=compressed)


def docx_package(
    main_xml: bytes,
    *,
    extra_members: tuple[tuple[str, bytes], ...] = (),
    compressed: bool = False,
) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED if compressed else ZIP_STORED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _RELATIONSHIPS)
        archive.writestr("word/document.xml", main_xml)
        for name, payload in extra_members:
            archive.writestr(name, payload)
    return buffer.getvalue()
