"""Malformed OOXML packaging and unsupported-content edge behavior."""

from io import BytesIO
from zipfile import ZipFile, ZipInfo

import pytest

from folio.contracts import FolioError
from folio.docx_reader import extract_docx
from folio.extraction_models import DEFAULT_INGEST_LIMITS
from tests.source_fixtures import docx_bytes


def test_docx_rejects_zip_without_document_identity() -> None:
    # Given
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", b"<document/>")
    # When / Then
    with pytest.raises(FolioError, match="recognized DOCX"):
        _ = extract_docx(buffer.getvalue(), DEFAULT_INGEST_LIMITS)


def test_docx_rejects_corrupt_zip() -> None:
    # Given
    data = b"PK\x03\x04broken archive"
    # When / Then
    with pytest.raises(FolioError, match="valid DOCX"):
        _ = extract_docx(data, DEFAULT_INGEST_LIMITS)


def test_docx_rejects_xml_entity_in_unsupported_story() -> None:
    # Given
    story = b'<!DOCTYPE header [<!ENTITY value "expanded">]><header>&value;</header>'
    data = docx_bytes("<w:p/>", extra_members=(("word/header1.xml", story),))
    # When / Then
    with pytest.raises(FolioError, match="forbidden"):
        _ = extract_docx(data, DEFAULT_INGEST_LIMITS)


def test_docx_rejects_symlink_members() -> None:
    # Given
    buffer = BytesIO(docx_bytes("<w:p/>"))
    member = ZipInfo("word/link")
    member.create_system = 3
    member.external_attr = 0o120777 << 16
    with ZipFile(buffer, "a") as archive:
        archive.writestr(member, b"/private/source")
    # When / Then
    with pytest.raises(FolioError, match="symlink"):
        _ = extract_docx(buffer.getvalue(), DEFAULT_INGEST_LIMITS)


def test_docx_rejects_duplicate_members() -> None:
    # Given
    buffer = BytesIO(docx_bytes("<w:p/>"))
    with ZipFile(buffer, "a") as archive, pytest.warns(UserWarning, match="Duplicate"):
        archive.writestr("word/document.xml", b"duplicate")
    # When / Then
    with pytest.raises(FolioError, match="duplicate"):
        _ = extract_docx(buffer.getvalue(), DEFAULT_INGEST_LIMITS)


def test_docx_external_relationship_is_unavailable_without_fetching() -> None:
    # Given
    relations = b"""<Relationships
xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="external" Type="hyperlink" TargetMode="External"
Target="https://example.invalid/private"/></Relationships>"""
    data = docx_bytes("<w:p/>", extra_members=(("word/_rels/document.xml.rels", relations),))
    # When
    extracted = extract_docx(data, DEFAULT_INGEST_LIMITS)
    # Then
    assert any(region.reason == "external_reference_not_followed" for region in extracted.regions)
    assert "external_reference_not_followed" in extracted.limitations


def test_docx_simple_fields_are_unavailable_without_evaluating_instructions() -> None:
    # Given
    data = docx_bytes("""<w:p><w:r><w:t>before</w:t></w:r>
<w:fldSimple w:instr="DATE"><w:r><w:t>stale field result</w:t></w:r></w:fldSimple>
<w:r><w:t>after</w:t></w:r></w:p>""")
    # When
    extracted = extract_docx(data, DEFAULT_INGEST_LIMITS)
    # Then
    assert extracted.text == "beforeafter"
    assert "fields_not_evaluated" in extracted.limitations
