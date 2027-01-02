"""Retained DOCX policies preserve their recorded text and citation paths."""

from pathlib import Path

import pytest

from folio.contracts import FolioError, record_id
from folio.docx_reader import DOCX_PARSER, DOCX_POLICY1_PARSER, DOCX_POLICY2_PARSER
from folio.extraction_models import DEFAULT_INGEST_LIMITS
from folio.source import read_document_text, read_source_structure, validate_source
from folio.source_models import Document, ParserProvenance
from folio.source_parsers import parse_source, replay_source
from folio.storage import Store
from tests.source_fixtures import document_xml, docx_bytes, docx_package


def test_safe_policy1_replay_preserves_document_identity_and_foreign_locators(
    tmp_path: Path,
) -> None:
    # Given: exact records previously accepted by policy1.
    data = docx_bytes('<x:item xmlns:x="urn:old"/><w:p><w:r><w:t>Exact é</w:t></w:r></w:p>')
    store = Store(tmp_path / "library")
    document = Document(
        source_sha256=store.put_blob(data, area="sources"),
        text_sha256=store.put_blob("Exact é".encode(), area="texts"),
        parser=DOCX_POLICY1_PARSER,
    )
    identity = store.put_record(document)
    # When
    structure = read_source_structure(store, identity)
    # Then
    assert read_document_text(store, identity) == "Exact é"
    assert structure.parser == DOCX_POLICY1_PARSER
    assert structure.regions[0].locator == "/word/document.xml/body/{urn:old}item/1"
    assert structure.regions[0].reason == "unsupported_body_element:{urn:old}item"
    assert validate_source(store, identity).document_id == record_id(document)


def test_unsafe_policy1_input_fails_hardened_admission() -> None:
    # Given
    main = document_xml("<x:item/>").replace(
        b"<w:body>", b'<w:body xmlns:x="urn:' + b"x" * 8192 + b'">'
    )
    # When / Then
    with pytest.raises(FolioError, match="budget"):
        _ = replay_source(docx_package(main), DOCX_POLICY1_PARSER, DEFAULT_INGEST_LIMITS)


@pytest.mark.parametrize("legacy_parser", [DOCX_POLICY1_PARSER, DOCX_POLICY2_PARSER])
def test_docx_paragraph_tab_stops_keep_old_offsets_only_on_replay(
    legacy_parser: ParserProvenance,
) -> None:
    properties = '<w:pPr><w:tabs><w:tab w:val="left" w:pos="720"/></w:tabs></w:pPr>'
    run = "<w:r><w:t>Alpha</w:t><w:tab/><w:t>Beta</w:t></w:r>"
    data = docx_bytes(f"<w:p>{properties}{run}</w:p>")

    legacy = replay_source(data, legacy_parser, DEFAULT_INGEST_LIMITS)
    current = parse_source(data, ".docx", DEFAULT_INGEST_LIMITS)

    assert legacy.parser == legacy_parser
    assert legacy.text == "\tAlpha\tBeta"
    assert legacy.regions[0].end == len(legacy.text)
    assert current.parser == DOCX_PARSER
    assert current.text == "Alpha\tBeta"
    assert current.regions[0].locator == legacy.regions[0].locator
    assert current.regions[0].end == len(current.text)
    assert replay_source(data, current.parser, DEFAULT_INGEST_LIMITS) == current
