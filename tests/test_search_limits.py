"""Bounded scope and exact matching refuse incomplete or malformed source evidence."""

from pathlib import Path

import pytest

from folio import search
from folio.contracts import FolioError, Hash
from folio.extraction_models import ExtractedSource
from folio.literal_matcher import DocumentMatches, match_extracted
from folio.search import search_literal
from folio.source import ingest
from folio.storage import Store


@pytest.mark.parametrize("budget", ["MAX_SEARCH_DOCUMENTS", "MAX_SEARCH_RECORDS"])
def test_scope_budget_refuses_when_all_document_enumeration_exceeds_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, budget: str
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    for index in range(2):
        source = tmp_path / f"source{index}.txt"
        _ = source.write_bytes(f"source {index}".encode())
        _ = ingest(source, store)
    monkeypatch.setattr(search, budget, 1)
    before = tuple(store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="budget"):
        _ = search_literal(store, "missing")
    assert tuple(store.iter_record_bytes()) == before


def test_text_budget_refuses_when_multiple_documents_exceed_total_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes(b"five!")
    identity, _ = ingest(source, store)
    monkeypatch.setattr(search, "MAX_SEARCH_CODEPOINTS", 4)
    before = tuple(store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="budget"):
        _ = search_literal(store, "missing", (identity,))
    assert tuple(store.iter_record_bytes()) == before


def test_regex_characters_remain_literal_when_query_contains_a_dot(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes(b"a.b axb")
    identity, _ = ingest(source, store)
    # When
    result = search_literal(store, "a.b", (identity,))
    # Then
    assert [(hit.start, hit.exact) for hit in result.hits] == [(0, "a.b")]


def test_unicode_normalization_is_preserved_when_only_decomposed_form_matches(
    tmp_path: Path,
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes("é e\u0301".encode())
    identity, _ = ingest(source, store)
    # When
    result = search_literal(store, "e\u0301", (identity,))
    # Then
    assert [(hit.start, hit.end) for hit in result.hits] == [(2, 4)]


def test_corrupt_source_refuses_when_extracted_text_still_contains_query(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes(b"find me")
    identity, document = ingest(source, store)
    _ = (store.workspace / "sources" / document.source_sha256).write_bytes(b"tampered")
    # When / Then
    with pytest.raises(FolioError, match="SHA-256"):
        _ = search_literal(store, "find me", (identity,))


def test_invalid_later_reference_refuses_when_first_document_already_exceeds_limit(
    tmp_path: Path,
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    source = tmp_path / "source.txt"
    _ = source.write_bytes(b"aaa")
    identity, _ = ingest(source, store)
    # When / Then
    with pytest.raises(FolioError):
        _ = search_literal(store, "a", (identity, "f" * 64), limit=1)


def test_search_rechecks_earlier_sources_after_matching_later_documents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "workspace")
    path = tmp_path / "source.txt"
    sources: dict[Hash, Path] = {}
    for data in (b"first source", b"second source"):
        _ = path.write_bytes(data)
        identity, document = ingest(path, store)
        sources[identity] = store.workspace / "sources" / document.source_sha256
    earlier, later = sorted(sources)
    earlier_path = sources[earlier]

    def match_then_change(
        document_id: Hash, extracted: ExtractedSource, query: str, *, limit: int
    ) -> DocumentMatches:
        result = match_extracted(document_id, extracted, query, limit=limit)
        if document_id == later:
            replacement = tmp_path / "replacement"
            _ = replacement.write_bytes(earlier_path.read_bytes())
            _ = replacement.replace(earlier_path)
        return result

    monkeypatch.setattr(search, "match_extracted", match_then_change)
    with pytest.raises(FolioError, match="changed during source verification"):
        _ = search_literal(store, "source")
