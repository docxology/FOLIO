"""Immutable source extraction and exact Unicode quotation behavior."""

from os import stat_result
from pathlib import Path

import pytest
from pydantic import ValidationError

from folio import source_verification
from folio.contracts import FolioError
from folio.extraction_models import ExtractedSource, IngestLimits
from folio.source import (
    Anchor,
    Document,
    ParserProvenance,
    ingest,
    make_anchor,
    resolve_anchor,
    validate_anchor,
    validate_document,
)
from folio.source_parsers import replay_source
from folio.storage import Store


def test_identity_ignores_filename_and_keeps_exact_bytes(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    data = "café\r\nCafe\u0301\r😀".encode()
    first = tmp_path / "first.txt"
    second = tmp_path / "second.md"
    _ = first.write_bytes(data)
    _ = second.write_bytes(data)
    identity, original = ingest(first, store)
    # When
    repeated_id, repeated = ingest(second, store)
    # Then
    assert repeated_id == identity
    assert repeated == original
    assert store.read_blob(original.source_sha256, area="sources") == data
    assert store.read_blob(original.text_sha256, area="texts") == data


def test_anchor_offsets_count_unicode_codepoints(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes("A😀e\u0301ΩB".encode())
    document_id, _ = ingest(path, store)
    # When
    anchor_id, anchor = make_anchor(store, document_id, 1, 4)
    # Then
    assert anchor.exact == "😀e\u0301"
    assert anchor.prefix == "A"
    assert anchor.suffix == "ΩB"
    assert resolve_anchor(store, anchor_id) == "😀e\u0301"


def test_previous_anchor_resolves_after_changed_revision(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"the old quotation")
    old_id, _ = ingest(path, store)
    anchor_id, _ = make_anchor(store, old_id, 4, 7)
    _ = path.write_bytes(b"a replacement document")
    # When
    new_id, revision = ingest(path, store, revision_of=old_id)
    # Then
    assert new_id != old_id
    assert revision.revision_of == old_id
    assert resolve_anchor(store, anchor_id) == "old"


@pytest.mark.parametrize(("start", "end"), [(-1, 1), (0, 0), (2, 1), (0, 6), (5, 5)])
def test_rejects_invalid_anchor_range(tmp_path: Path, start: int, end: int) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"hello")
    document_id, _ = ingest(path, store)
    # When / Then
    with pytest.raises(FolioError, match="range"):
        _ = make_anchor(store, document_id, start, end)


@pytest.mark.parametrize(
    ("field", "value"), [("exact", "WRONG"), ("prefix", "bad"), ("suffix", "bad")]
)
def test_rejects_changed_quote_or_context(tmp_path: Path, field: str, value: str) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"before hello after")
    document_id, _ = ingest(path, store)
    _, anchor = make_anchor(store, document_id, 7, 12)
    changed = Anchor.model_validate(anchor.model_dump() | {field: value})
    changed_id = store.put_record(changed)
    # When / Then
    with pytest.raises(FolioError, match="quotation or context"):
        _ = resolve_anchor(store, changed_id)


def test_detects_tampered_original_bytes(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"hello")
    document_id, document = ingest(path, store)
    anchor_id, _ = make_anchor(store, document_id, 0, 5)
    _ = (store.workspace / "sources" / document.source_sha256).write_bytes(b"other")
    # When / Then
    with pytest.raises(FolioError, match="SHA-256"):
        _ = resolve_anchor(store, anchor_id)


def test_rejects_unbound_extracted_text(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"original")
    _, original = ingest(path, store)
    changed = Document(
        source_sha256=original.source_sha256,
        text_sha256=store.put_blob(b"normalized", area="texts"),
        parser=original.parser,
    )
    # When / Then
    with pytest.raises(FolioError, match="differs"):
        validate_document(store, changed)


def test_rejects_unrecognized_parser_version(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"original")
    _, original = ingest(path, store)
    changed = Document(
        source_sha256=original.source_sha256,
        text_sha256=original.text_sha256,
        parser=ParserProvenance(name=original.parser.name, version="future"),
    )
    # When / Then
    with pytest.raises(FolioError, match="provenance"):
        validate_document(store, changed)


def test_revision_requires_a_valid_retained_document(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"original")
    document_id, _ = ingest(path, store)
    anchor_id, _ = make_anchor(store, document_id, 0, 1)
    # When / Then
    with pytest.raises(FolioError, match="Document"):
        _ = ingest(path, store, revision_of=anchor_id)


@pytest.mark.parametrize("data", [b"\xff\xfeh\x00i\x00", b"\x80"])
def test_rejects_unsupported_encoding(tmp_path: Path, data: bytes) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(data)
    # When / Then
    with pytest.raises(FolioError, match="UTF-8"):
        _ = ingest(path, store)
    assert tuple(store.iter_record_bytes()) == ()


def test_rejects_unsupported_format(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.pdf"
    _ = path.write_bytes(b"hello")
    # When / Then
    with pytest.raises(FolioError, match="formats"):
        _ = ingest(path, store)


def test_anchor_model_rejects_empty_span() -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = Anchor(document_id="a" * 64, start=1, end=1, exact="a", prefix="", suffix="")


def test_validates_context_before_anchor_publication(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"before hello after")
    document_id, _ = ingest(path, store)
    candidate = Anchor(
        document_id=document_id, start=7, end=12, exact="hello", prefix="incorrect", suffix=" after"
    )
    # When / Then
    with pytest.raises(FolioError, match="quotation or context"):
        _ = validate_anchor(store, candidate)


def test_ingest_refuses_an_input_path_replaced_during_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    replacement = tmp_path / "replacement.txt"
    _ = path.write_bytes(b"the original")
    _ = replacement.write_bytes(b"the replacement")
    stat = Path.stat

    def replace_before_stat(self: Path, *, follow_symlinks: bool = True) -> stat_result:
        if self == path:
            _ = replacement.replace(path)
        return stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", replace_before_stat)
    with pytest.raises(FolioError, match="Source changed during intake"):
        _ = ingest(path, store)
    assert tuple(store.iter_record_bytes()) == ()


def test_resolve_rechecks_retained_anchor_after_replaying_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "vault")
    path = tmp_path / "source.txt"
    _ = path.write_bytes(b"exact quotation")
    document_id, _ = ingest(path, store)
    anchor_id, _ = make_anchor(store, document_id, 0, 5)
    saved = store.workspace / "records" / anchor_id

    def replay_then_change(
        data: bytes, parser: ParserProvenance, limits: IngestLimits
    ) -> ExtractedSource:
        extracted = replay_source(data, parser, limits)
        replacement = tmp_path / "replacement"
        _ = replacement.write_bytes(saved.read_bytes())
        _ = replacement.replace(saved)
        return extracted

    monkeypatch.setattr(source_verification, "replay_source", replay_then_change)
    with pytest.raises(FolioError, match="changed during source verification"):
        _ = resolve_anchor(store, anchor_id)
