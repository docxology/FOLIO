"""Previously accepted source history and nonconventional OOXML part names."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from folio.contracts import FolioError
from folio.docx_reader import extract_docx
from folio.extraction_models import DEFAULT_INGEST_LIMITS
from folio.source import ingest, resolve_anchor
from folio.source_models import Anchor, Document, ParserProvenance
from folio.storage import Store
from tests.source_fixtures import WORD_NAMESPACE, docx_bytes


@pytest.mark.parametrize("size", [8 * 1024 * 1024 + 1, 32 * 1024 * 1024 + 1])
def test_retained_v01_utf8_anchor_resolves_beyond_new_admission_caps(
    tmp_path: Path, size: int
) -> None:
    # Given: v0.1 accepted these exact UTF-8 records without admission size caps.
    store = Store(tmp_path / "library")
    data = b"x" * size
    document = Document(
        source_sha256=store.put_blob(data, area="sources"),
        text_sha256=store.put_blob(data, area="texts"),
        parser=ParserProvenance(name="folio.utf8", version="1"),
    )
    document_id = store.put_record(document)
    anchor_id = store.put_record(
        Anchor(
            document_id=document_id, start=size - 1, end=size, exact="x", prefix="x" * 32, suffix=""
        )
    )
    # When / Then: replay preserves history while new admission stays bounded.
    assert resolve_anchor(store, anchor_id) == "x"
    source = tmp_path / "new.txt"
    _ = source.write_bytes(data)
    with pytest.raises(FolioError, match="budget"):
        _ = ingest(source, store)


@pytest.mark.parametrize("name", ["word/story1.xml", "word/story1.dat"])
def test_content_types_identify_unsupported_header_with_arbitrary_part_name(name: str) -> None:
    # Given: package parts have content types and relationships, not fixed filenames.
    body = (
        "<w:p><w:r><w:t>BODY TEXT</w:t></w:r></w:p>"
        '<w:sectPr><w:headerReference xmlns:r="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships" w:type="default" r:id="rId2"/></w:sectPr>'
    )
    header_body = "<w:p><w:r><w:t>HEADER TEXT</w:t></w:r></w:p>"
    header = f'<w:hdr xmlns:w="{WORD_NAMESPACE}">{header_body}</w:hdr>'
    relations = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/'
        f'2006/relationships/header" Target="{name.removeprefix("word/")}"/>'
        "</Relationships>"
    )
    original = docx_bytes(
        body,
        extra_members=(
            (name, header.encode()),
            ("word/_rels/document.xml.rels", relations.encode()),
        ),
    )
    result = BytesIO()
    with ZipFile(BytesIO(original)) as incoming, ZipFile(result, "w") as outgoing:
        for member in incoming.infolist():
            data = incoming.read(member)
            if member.filename == "[Content_Types].xml":
                override = (
                    f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-'
                    'officedocument.wordprocessingml.header+xml"/>'
                )
                data = data.replace(b"</Types>", override.encode() + b"</Types>")
            outgoing.writestr(member, data)
    # When
    extracted = extract_docx(result.getvalue(), DEFAULT_INGEST_LIMITS)
    # Then
    assert extracted.text == "BODY TEXT"
    assert "unsupported_story" in extracted.limitations
    assert any(
        region.locator == "/" + name and not region.available for region in extracted.regions
    )
