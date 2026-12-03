"""Dependency publication, shared source replay, and record snapshot interference."""

from collections.abc import Mapping
from pathlib import Path
from typing import Literal, assert_never

import pytest

from folio import record_validation, source, source_verification
from folio.assessment import Claim
from folio.contracts import Hash, Record, record_id
from folio.extraction_models import ExtractedSource, IngestLimits
from folio.record_checks import validate_one
from folio.record_types import AnyRecord
from folio.record_validation import RecordValidation
from folio.records import load_records, put_records, verify_workspace
from folio.source_models import Anchor, Document, ParserProvenance
from folio.source_parsers import UTF8_PARSER, SourceFormat, parse_source, replay_source
from folio.source_verification import (
    SourceUnavailableError,
    SourceVerification,
    SourceVerificationDeadlineError,
)
from folio.storage import Store


def _pending_chain(store: Store) -> tuple[Document, Anchor, Claim]:
    document = Document(
        source_sha256=store.put_blob(b"claim", area="sources"),
        text_sha256=store.put_blob(b"claim", area="texts"),
        parser=UTF8_PARSER,
    )
    anchor = Anchor(
        document_id=record_id(document), start=0, end=5, exact="claim", prefix="", suffix=""
    )
    claim = Claim(anchor_id=record_id(anchor), claim_type="empirical", speaker="author")
    return document, anchor, claim


def test_failed_second_write_preserves_a_dependency_complete_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: callers supply consumers before their pending dependencies.
    store = Store(tmp_path / "library")
    document, anchor, claim = _pending_chain(store)
    publish = Store.put_record
    writes = 0

    def fail_second_write(target: Store, record: Record) -> Hash:
        nonlocal writes
        writes += 1
        if writes == 2:
            message = "injected second record write failure"
            raise OSError(message)
        return publish(target, record)

    monkeypatch.setattr(Store, "put_record", fail_second_write)
    # When
    with pytest.raises(OSError, match="injected second record write failure"):
        _ = put_records((claim, anchor, document), store)
    # Then: the retained document has no missing record dependencies.
    assert tuple(load_records(store)) == (record_id(document),)
    assert verify_workspace(store) == ()


def test_successful_reverse_graph_returns_ids_in_caller_order(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "library")
    document, anchor, claim = _pending_chain(store)
    # When
    identities = put_records((claim, anchor, document), store)
    # Then
    assert identities == (record_id(claim), record_id(anchor), record_id(document))
    assert verify_workspace(store) == ()


def test_record_observation_does_not_classify_replay_deadline_as_mismatch(tmp_path: Path) -> None:
    store = Store(tmp_path / "library")
    document, _, _ = _pending_chain(store)
    identity = store.put_record(document)
    graph = {identity: document}
    with SourceVerification(store, graph, deadline=0) as sources:
        validator = RecordValidation(store, graph, sources=sources)
        with pytest.raises(SourceVerificationDeadlineError, match="replay deadline"):
            _ = validator.observe((identity,))


def test_failed_final_source_revalidation_does_not_publish_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: a source is removed after semantic replay and before the final check.
    store = Store(tmp_path / "library")
    document, anchor, claim = _pending_chain(store)
    source = store.workspace / "sources" / document.source_sha256

    def validate_then_remove(
        record: AnyRecord,
        target: Store,
        records: Mapping[Hash, AnyRecord],
        sources: SourceVerification,
    ) -> None:
        validate_one(record, target, records, sources)
        if record == claim:
            source.unlink()

    monkeypatch.setattr(record_validation, "validate_one", validate_then_remove)
    # When
    with pytest.raises(SourceUnavailableError, match="Source object unavailable"):
        _ = put_records((claim, anchor, document), store)
    # Then: validation failure is not a publication failure and writes nothing.
    assert tuple(store.iter_record_bytes()) == ()


@pytest.mark.parametrize("structured", [False, True])
def test_revision_ingest_never_publishes_after_predecessor_revalidation_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, structured: bool
) -> None:
    # Given: both old and new inputs are valid before predecessor interference.
    store = Store(tmp_path / "library")
    previous_path = tmp_path / "original.txt"
    revised_path = tmp_path / "revision.txt"
    _ = previous_path.write_bytes(b"original")
    _ = revised_path.write_bytes(b"revision")
    previous_id, previous = source.ingest(previous_path, store)
    before = tuple(store.iter_record_bytes())

    def parse_then_remove(
        data: bytes, source_format: SourceFormat, limits: IngestLimits
    ) -> ExtractedSource:
        extracted = parse_source(data, source_format, limits)
        (store.workspace / "sources" / previous.source_sha256).unlink()
        return extracted

    monkeypatch.setattr(source, "parse_source", parse_then_remove)
    operation = source.ingest_structured if structured else source.ingest
    # When
    with pytest.raises(SourceUnavailableError, match="Source object unavailable"):
        _ = operation(revised_path, store, revision_of=previous_id)
    # Then: the failed revision did not add source, extracted text or record bytes.
    assert tuple(store.iter_record_bytes()) == before
    assert tuple((store.workspace / "sources").iterdir()) == ()
    assert {path.name for path in (store.workspace / "texts").iterdir()} == {previous.text_sha256}


def test_workspace_verification_extracts_a_hundred_revision_documents_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: each document has distinct bytes, so extraction reuse cannot hide a missing replay.
    store = Store(tmp_path / "library")
    parent: Hash | None = None
    for index in range(100):
        data = f"revision {index}".encode()
        document = Document(
            source_sha256=store.put_blob(data, area="sources"),
            text_sha256=store.put_blob(data, area="texts"),
            parser=UTF8_PARSER,
            revision_of=parent,
        )
        parent = store.put_record(document)
    extractions = 0

    def counted_replay(
        data: bytes, parser: ParserProvenance, limits: IngestLimits
    ) -> ExtractedSource:
        nonlocal extractions
        extractions += 1
        return replay_source(data, parser, limits)

    monkeypatch.setattr(source_verification, "replay_source", counted_replay)
    # When
    failures = verify_workspace(store)
    # Then
    assert failures == ()
    assert extractions == 100


@pytest.mark.parametrize("change", ["rewrite", "remove"])
def test_workspace_verification_refuses_a_changed_record_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: Literal["rewrite", "remove"]
) -> None:
    # Given: the stored closure is intact before the semantic validator starts.
    store = Store(tmp_path / "library")
    document, anchor, claim = _pending_chain(store)
    _ = put_records((claim, anchor, document), store)
    identity = record_id(document)
    path = store.workspace / "records" / identity
    changed = False

    def validate_then_change(
        record: AnyRecord,
        target: Store,
        records: Mapping[Hash, AnyRecord],
        sources: SourceVerification,
    ) -> None:
        nonlocal changed
        validate_one(record, target, records, sources)
        if record_id(record) == identity and not changed:
            changed = True
            match change:
                case "rewrite":
                    _ = path.write_bytes(path.read_bytes())
                case "remove":
                    path.unlink()
                case _:
                    assert_never(change)

    monkeypatch.setattr(record_validation, "validate_one", validate_then_change)
    # When
    failures = verify_workspace(store)
    # Then: already checked source bytes cannot revive the changed record's proof.
    assert changed
    assert any(identity in failure for failure in failures)
