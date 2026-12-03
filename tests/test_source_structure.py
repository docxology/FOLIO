"""Shared structured-ingest identity, read-only retrieval and model invariants."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError
from folio.extraction_models import (
    IngestLimits,
    SourceRegion,
    SourceStructure,
    validate_structure_text,
)
from folio.source import (
    ingest,
    ingest_structured,
    read_document_text,
    read_source_structure,
    validate_source,
)
from folio.source_parsers import UTF8_PARSER
from folio.storage import Store
from tests.source_fixtures import docx_bytes


def test_legacy_source_readers_reconstruct_structure_without_writes(tmp_path: Path) -> None:
    # Given
    path = tmp_path / "legacy.txt"
    _ = path.write_bytes("A😀é\r\nΩ".encode())
    store = Store(tmp_path / "workspace")
    document_id, _ = ingest(path, store)
    before = tuple(store.iter_record_bytes())
    # When
    text = read_document_text(store, document_id)
    structure = read_source_structure(store, document_id)
    validation = validate_source(store, document_id)
    # Then
    assert text == "A😀é\r\nΩ"
    assert structure.regions == (SourceRegion(locator="utf8/text", available=True, start=0, end=7),)
    assert validation.text_length == 7
    assert tuple(store.iter_record_bytes()) == before


def test_structured_utf8_ingestion_retains_legacy_document_id(tmp_path: Path) -> None:
    # Given
    path = tmp_path / "legacy.txt"
    _ = path.write_bytes("A😀é\r\nΩ".encode())
    store = Store(tmp_path / "workspace")
    legacy_id, legacy_document = ingest(path, store)
    # When
    receipt = ingest_structured(path, store)
    # Then
    assert receipt.document_id == legacy_id
    assert receipt.document == legacy_document
    assert store.get_record(receipt.structure_id, SourceStructure) == receipt.structure


def test_docx_identity_ignores_filename(tmp_path: Path) -> None:
    # Given
    original = tmp_path / "first.docx"
    renamed = tmp_path / "second.DOCX"
    data = docx_bytes("<w:p><w:r><w:t>same bytes</w:t></w:r></w:p>")
    _ = original.write_bytes(data)
    _ = renamed.write_bytes(data)
    store = Store(tmp_path / "workspace")
    original_id, _ = ingest(original, store)
    # When
    renamed_id, _ = ingest(renamed, store)
    # Then
    assert renamed_id == original_id


def test_input_budget_refuses_before_record_publication(tmp_path: Path) -> None:
    # Given
    path = tmp_path / "large.txt"
    _ = path.write_bytes(b"four")
    store = Store(tmp_path / "workspace")
    # When / Then
    with pytest.raises(FolioError, match="input byte budget"):
        _ = ingest_structured(path, store, limits=IngestLimits(max_input_bytes=3))
    assert tuple(store.iter_record_bytes()) == ()


def test_structure_bounds_use_unicode_codepoints() -> None:
    # Given
    structure = SourceStructure(
        document_id="a" * 64,
        parser=UTF8_PARSER,
        regions=(SourceRegion(locator="utf8/text", available=True, start=0, end=4),),
    )
    # When
    errors = validate_structure_text(structure, "A😀Ω")
    # Then
    assert len(errors) == 1


def test_structure_rejects_duplicate_locators() -> None:
    # Given
    region = SourceRegion(locator="same", available=True, start=0, end=1)
    structure = SourceStructure(document_id="a" * 64, parser=UTF8_PARSER, regions=(region, region))
    # When
    errors = validate_structure_text(structure, "a")
    # Then
    assert len(errors) == 1


@pytest.mark.parametrize(
    ("available", "start", "end", "reason"),
    [
        (True, None, None, None),
        (True, 2, 1, None),
        (True, 0, 1, "unknown"),
        (False, 0, 1, "unknown"),
        (False, None, None, None),
    ],
)
def test_source_region_model_separates_spans_from_unavailable_content(
    available: bool, start: int | None, end: int | None, reason: str | None
) -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = SourceRegion(locator="region", available=available, start=start, end=end, reason=reason)
