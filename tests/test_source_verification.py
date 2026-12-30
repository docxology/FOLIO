"""Operation-owned replay reuse and used-object interference detection."""

from importlib.metadata import version
from pathlib import Path
from typing import Literal, assert_never

import pytest

from folio import source_parsers, source_verification
from folio.contracts import FolioError, Hash, Record, record_id
from folio.extraction_models import ExtractedSource, IngestLimits
from folio.pdf_reader import PDF_PARSER
from folio.source_models import Document, ParserProvenance
from folio.source_parsers import UTF8_PARSER, replay_source
from folio.source_verification import (
    SourceUnavailableError,
    SourceVerification,
    SourceVerificationDeadlineError,
)
from folio.storage import Store

type _Change = Literal["rewrite", "replace", "missing", "symlink", "corrupt"]


def _documents(store: Store, count: int) -> tuple[Document, ...]:
    documents: list[Document] = []
    previous: Hash | None = None
    for index in range(count):
        data = f"document {index}".encode()
        document = Document(
            source_sha256=store.put_blob(data, area="sources"),
            text_sha256=store.put_blob(data, area="texts"),
            parser=UTF8_PARSER,
            revision_of=previous,
        )
        previous = store.put_record(document)
        documents.append(document)
    return tuple(documents)


def test_shared_context_replays_a_hundred_revision_chain_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "library")
    documents = _documents(store, 100)
    calls = 0

    def counted(data: bytes, parser: ParserProvenance, limits: IngestLimits) -> ExtractedSource:
        nonlocal calls
        calls += 1
        return replay_source(data, parser, limits)

    monkeypatch.setattr(source_verification, "replay_source", counted)
    # When
    with SourceVerification(store) as verification:
        for document in reversed(documents):
            _ = verification.document(document)
    # Then
    assert calls == 100


@pytest.mark.parametrize("change", ["rewrite", "replace", "missing", "symlink", "corrupt"])
def test_success_revalidates_every_used_file_after_a_cached_read(
    tmp_path: Path, change: _Change
) -> None:
    # Given
    store = Store(tmp_path / "library")
    document = _documents(store, 1)[0]
    # When / Then
    with pytest.raises(FolioError):
        _verify_with_change(store, document, change)


def _verify_with_change(store: Store, document: Document, change: _Change) -> None:
    source = store.workspace / "sources" / document.source_sha256
    data = source.read_bytes()
    with SourceVerification(store) as verification:
        _ = verification.document(document)
        _ = verification.document(document)
        match change:
            case "rewrite":
                _ = source.write_bytes(data)
            case "replace":
                replacement = source.with_suffix(".replacement")
                _ = replacement.write_bytes(data)
                _ = replacement.replace(source)
            case "missing":
                source.unlink()
            case "symlink":
                original = source.with_suffix(".original")
                _ = source.rename(original)
                source.symlink_to(original)
            case "corrupt":
                _ = source.write_bytes(b"damaged source")
            case _:
                assert_never(change)


def test_snapshot_can_supply_an_unpublished_revision_ancestor(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "library")
    parent = _documents(store, 1)[0]
    identity = record_id(parent)
    (store.workspace / "records" / identity).unlink()
    child = Document(
        source_sha256=parent.source_sha256,
        text_sha256=parent.text_sha256,
        parser=parent.parser,
        revision_of=identity,
    )
    snapshot: dict[Hash, Record] = {identity: parent}
    # When
    with SourceVerification(store, snapshot) as verification:
        result = verification.document(child)
    # Then
    assert result.text == "document 0"


def test_missing_original_is_a_typed_unavailable_outcome(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "library")
    document = _documents(store, 1)[0]
    (store.workspace / "sources" / document.source_sha256).unlink()
    # When / Then
    with pytest.raises(SourceUnavailableError), SourceVerification(store) as verification:
        _ = verification.document(document)


@pytest.mark.parametrize("area", ["texts", "records"])
def test_exit_revalidates_text_and_ancestry_records(tmp_path: Path, area: str) -> None:
    # Given
    store = Store(tmp_path / "library")
    parent, child = _documents(store, 2)
    identity = parent.text_sha256 if area == "texts" else record_id(parent)
    path = store.workspace / area / identity

    def verify_then_rewrite() -> None:
        with SourceVerification(store) as verification:
            _ = verification.document(child)
            _ = path.write_bytes(path.read_bytes())

    # When / Then
    with pytest.raises(FolioError, match="changed"):
        verify_then_rewrite()


def test_cached_extraction_cannot_authorize_different_parser_provenance(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "library")
    document = _documents(store, 1)[0]
    future = Document(
        source_sha256=document.source_sha256,
        text_sha256=document.text_sha256,
        parser=ParserProvenance(name="folio.utf8", version="future"),
    )
    # When / Then
    with SourceVerification(store) as verification:
        _ = verification.document(document)
        with pytest.raises(SourceUnavailableError):
            _ = verification.document(future)


def test_pdf_extraction_policy_matches_the_exact_installed_release() -> None:
    assert ParserProvenance(name="folio.pdf.pypdf", version="7.2.0-policy1") == PDF_PARSER
    assert version("pypdf") == "7.2.0"
    source_parsers.require_replay_backend(PDF_PARSER)


def test_original_pdf_records_are_not_reinterpreted_by_the_new_backend() -> None:
    original = ParserProvenance(name="folio.pdf.pypdf", version="7.0.0-policy1")
    with pytest.raises(SourceUnavailableError, match=r"pypdf==7\.0\.0"):
        _ = replay_source(b"%PDF-1.7", original, IngestLimits())


def test_unavailable_backend_has_a_typed_outcome(monkeypatch: pytest.MonkeyPatch) -> None:
    # Given
    def future_version(_package: str) -> str:
        return "8.0.0"

    monkeypatch.setattr(source_parsers, "version", future_version)
    # When / Then
    with pytest.raises(SourceUnavailableError):
        _ = replay_source(b"%PDF-1.7", PDF_PARSER, IngestLimits())


@pytest.mark.parametrize("fails", [False, True])
def test_replay_uses_the_remaining_budget_and_refuses_late_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, fails: bool
) -> None:
    store = Store(tmp_path / "library")
    document = _documents(store, 1)[0]
    now = 10.0
    deadline = now + 2.0

    def slow_replay(data: bytes, parser: ParserProvenance, limits: IngestLimits) -> ExtractedSource:
        nonlocal now
        assert limits.wall_seconds == 2.0
        now = deadline
        if fails:
            message = "PDF parser exceeded its wall-clock deadline"
            raise FolioError(message)
        return replay_source(data, parser, limits)

    monkeypatch.setattr(source_verification, "monotonic", lambda: now)
    monkeypatch.setattr(source_verification, "replay_source", slow_replay)
    with (
        pytest.raises(SourceVerificationDeadlineError, match="replay deadline"),
        SourceVerification(store, deadline=deadline) as verification,
    ):
        _ = verification.document(document)
