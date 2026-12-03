"""Actual DOCX extraction, exact citations and hostile-package boundaries."""

from pathlib import Path

import pytest

from folio.contracts import FolioError
from folio.docx_reader import extract_docx
from folio.extraction_models import (
    DEFAULT_INGEST_LIMITS,
    IngestLimits,
    SourceRegion,
    SourceStructure,
)
from folio.source import (
    ingest_structured,
    make_anchor,
    read_document_text,
    read_source_structure,
    resolve_anchor,
    validate_source,
    validate_source_structure,
)
from folio.storage import Store
from tests.source_fixtures import docx_bytes, docx_package


def test_docx_split_runs_tables_and_unicode_have_exact_citations(tmp_path: Path) -> None:
    # Given
    path = tmp_path / "synthetic.docx"
    _ = path.write_bytes(
        docx_bytes(
            """<w:p><w:r><w:t>Caf</w:t></w:r><w:r><w:t>é😀é</w:t><w:tab/>
<w:t>Ω</w:t><w:br/><w:t>after</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell</w:t></w:r></w:p></w:tc>
<w:tc><w:p><w:r><w:t>two</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"""
        )
    )
    store = Store(tmp_path / "workspace")
    # When
    receipt = ingest_structured(path, store)
    # Then
    assert read_document_text(store, receipt.document_id) == "Café😀é\tΩ\nafter\ncell\ntwo"
    regions = receipt.structure.regions
    assert tuple(region.locator for region in regions) == (
        "/word/document.xml/body/p/1",
        "/word/document.xml/body/tbl/1/tr/1/tc/1/p/1",
        "/word/document.xml/body/tbl/1/tr/1/tc/2/p/1",
    )
    assert (regions[1].start, regions[1].end) == (16, 20)
    assert read_source_structure(store, receipt.document_id) == receipt.structure
    assert validate_source(store, receipt.document_id).structure_id == receipt.structure_id


def test_docx_anchor_retains_split_run_quote(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "synthetic.docx"
    _ = source.write_bytes(
        docx_bytes("<w:p><w:r><w:t>one</w:t></w:r><w:r><w:t>😀two</w:t></w:r></w:p>")
    )
    store = Store(tmp_path / "workspace")
    document_id = ingest_structured(source, store).document_id
    # When
    anchor_id, _ = make_anchor(store, document_id, 1, 5)
    # Then
    assert resolve_anchor(store, anchor_id) == "ne😀t"


def test_docx_stories_and_tracked_changes_are_explicitly_unavailable() -> None:
    # Given
    data = docx_bytes(
        """<w:p><w:r><w:t>visible</w:t></w:r><w:ins><w:r><w:t>added</w:t>
</w:r></w:ins><w:r><w:instrText>DATE</w:instrText></w:r></w:p>""",
        extra_members=(("word/header1.xml", b"<header/>"),),
    )
    # When
    result = extract_docx(data, DEFAULT_INGEST_LIMITS)
    # Then
    assert result.text == "visible"
    assert {
        (region.reason, region.available) for region in result.regions if not region.available
    } == {("ins", False), ("unsupported_story", False)}
    assert "fields_not_evaluated" in result.limitations


def test_structure_replay_rejects_fabricated_in_range_locator(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "synthetic.docx"
    _ = source.write_bytes(docx_bytes("<w:p><w:r><w:t>quote</w:t></w:r></w:p>"))
    store = Store(tmp_path / "workspace")
    original = ingest_structured(source, store).structure
    fabricated = SourceStructure(
        document_id=original.document_id,
        parser=original.parser,
        regions=(SourceRegion(locator="invented", available=True, start=0, end=5),),
        limitations=original.limitations,
    )
    # When / Then
    with pytest.raises(FolioError, match="parser replay"):
        validate_source_structure(store, fabricated)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-32"])
def test_docx_dtd_refusal_cannot_be_bypassed_by_xml_encoding(encoding: str) -> None:
    # Given
    declaration = f'<?xml version="1.0" encoding="{encoding}"?>'
    malicious = (
        declaration + '<!DOCTYPE x [<!ENTITY steal SYSTEM "file:///private/source">]><x>&steal;</x>'
    )
    data = docx_package(malicious.encode(encoding))
    # When / Then
    with pytest.raises(FolioError, match=r"forbidden|malformed"):
        _ = extract_docx(data, DEFAULT_INGEST_LIMITS)


@pytest.mark.parametrize("name", ["../escape", "/escape", "word\\evil", "word/Document.xml"])
def test_docx_rejects_unsafe_or_case_aliased_member(name: str) -> None:
    # Given
    data = docx_bytes("<w:p/>", extra_members=((name, b"hostile"),))
    # When / Then
    with pytest.raises(FolioError, match=r"unsafe|ambiguous"):
        _ = extract_docx(data, DEFAULT_INGEST_LIMITS)


def test_docx_compression_bomb_is_refused_before_extraction() -> None:
    # Given
    data = docx_bytes("<w:p/>", extra_members=(("padding", b"x" * 100_000),), compressed=True)
    # When / Then
    with pytest.raises(FolioError, match="ratio"):
        _ = extract_docx(data, DEFAULT_INGEST_LIMITS)


@pytest.mark.parametrize(
    "limits",
    [
        IngestLimits(max_xml_depth=4),
        IngestLimits(max_xml_nodes=5),
        IngestLimits(max_xml_text_bytes=3),
        IngestLimits(max_text_bytes=3),
        IngestLimits(max_regions=1),
    ],
)
def test_docx_resource_budgets_fail_explicitly(limits: IngestLimits) -> None:
    # Given
    data = docx_bytes(
        "<w:p><w:r><w:t>abcdefgh</w:t></w:r></w:p><w:p><w:r><w:t>more</w:t></w:r></w:p>"
    )
    # When / Then
    with pytest.raises(FolioError, match="budget"):
        _ = extract_docx(data, limits)


def test_docx_source_extension_does_not_identify_plain_bytes(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "fake.docx"
    _ = source.write_bytes(b"plain text")
    store = Store(tmp_path / "workspace")
    # When / Then
    with pytest.raises(FolioError, match="signature"):
        _ = ingest_structured(source, store)
    assert tuple(store.iter_record_bytes()) == ()
