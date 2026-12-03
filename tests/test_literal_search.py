"""Exact local search reports citable offsets, finite scope and unavailable content."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError
from folio.search import search_literal
from folio.source import ingest, make_anchor
from folio.storage import Store
from tests.source_fixtures import docx_bytes


def test_literal_unicode_offsets_are_exact_when_source_has_combining_marks(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "unicode.txt"
    _ = source.write_bytes("A😀e\u0301Ω😀e\u0301".encode())
    identity, _ = ingest(source, store)
    before = tuple(store.iter_record_bytes())
    # When
    result = search_literal(store, "😀e\u0301", (identity,))
    # Then
    assert [(hit.start, hit.end, hit.exact) for hit in result.hits] == [
        (1, 4, "😀e\u0301"),
        (5, 8, "😀e\u0301"),
    ]
    assert result.hits[0].prefix == "A"
    assert result.hits[0].suffix == "Ω😀e\u0301"
    assert result.hits[0].locators == ("utf8/text",)
    assert result.scope_complete
    assert not result.truncated
    assert tuple(store.iter_record_bytes()) == before


def test_literal_search_preserves_overlap_when_matches_repeat(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "overlap.txt"
    _ = source.write_bytes(b"aaaa")
    identity, _ = ingest(source, store)
    # When
    result = search_literal(store, "aa", (identity,))
    # Then
    assert [hit.start for hit in result.hits] == [0, 1, 2]


@pytest.mark.parametrize(("text", "truncated"), [("aaa", True), ("aa", False)])
def test_limit_reports_actual_truncation_when_limit_is_reached(
    tmp_path: Path, text: str, truncated: bool
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "repeat.txt"
    _ = source.write_bytes(text.encode())
    identity, _ = ingest(source, store)
    # When
    result = search_literal(store, "a", (identity,), limit=2)
    # Then
    assert len(result.hits) == 2
    assert result.truncated is truncated
    assert result.scope_complete is not truncated


def test_all_documents_sort_by_hash_when_sources_have_multiple_matches(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    identities: list[str] = []
    for index, text in enumerate(("z z", "a z")):
        source = tmp_path / f"source{index}.txt"
        _ = source.write_bytes(text.encode())
        identity, _ = ingest(source, store)
        identities.append(identity)
    # When
    result = search_literal(store, "z")
    # Then
    assert result.scope == "all_documents"
    assert result.document_ids == tuple(sorted(identities))
    assert [(hit.document_id, hit.start) for hit in result.hits] == sorted(
        (hit.document_id, hit.start) for hit in result.hits
    )
    assert len(result.scanned_documents) == 2


@pytest.mark.parametrize(("query", "limit"), [("", 5), ("a", 0), ("a", 1001)])
def test_invalid_search_boundary_refuses_when_query_or_limit_is_invalid(
    tmp_path: Path, query: str, limit: int
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    # When / Then
    with pytest.raises(ValidationError):
        _ = search_literal(store, query, limit=limit)
    assert tuple(store.iter_record_bytes()) == ()


def test_wrong_document_refuses_when_an_anchor_identity_is_selected(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes(b"hello")
    identity, _ = ingest(source, store)
    anchor_id, _ = make_anchor(store, identity, 0, 5)
    # When / Then
    with pytest.raises(FolioError):
        _ = search_literal(store, "hello", (anchor_id,))


def test_missing_source_is_unavailable_when_selected_with_other_documents(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    # When / Then
    with pytest.raises(FolioError):
        _ = search_literal(store, "anything", ("a" * 64,))


def test_source_case_is_preserved_when_query_uses_different_case(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes(b"Quote quote")
    identity, _ = ingest(source, store)
    # When
    result = search_literal(store, "quote", (identity,))
    # Then
    assert [hit.start for hit in result.hits] == [6]


def test_search_exposes_unavailable_docx_regions_when_no_text_matches(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.docx"
    _ = source.write_bytes(
        docx_bytes(
            "<w:p><w:r><w:t>visible</w:t></w:r></w:p>",
            extra_members=(("word/header1.xml", b"<header>not extracted</header>"),),
        )
    )
    identity, _ = ingest(source, store)
    # When
    result = search_literal(store, "not extracted", (identity,))
    # Then
    assert result.hits == ()
    assert result.scanned_documents[0].limitations
    assert result.scanned_documents[0].unavailable_regions
