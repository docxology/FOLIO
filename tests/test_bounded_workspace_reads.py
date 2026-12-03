"""Reader admission occurs before opening stored object bodies."""

import hashlib
import os
from pathlib import Path

import pytest

from folio.contracts import FolioError, Hash, canonical_bytes
from folio.inquiry import create_inquiry
from folio.inquiry_report_models import InquiryInspection
from folio.source_models import Document
from folio.source_objects import ObjectReadBudgetError, ObjectReadLimits, SourceObjects
from folio.storage import Store
from folio.trace_models import ProvenanceTrace
from tests.domain_fixtures import inquiry_fixture
from tests.test_cli import run_cli


def _track_object_opens(monkeypatch: pytest.MonkeyPatch) -> list[Hash]:
    original = os.open
    opened: list[Hash] = []

    def tracked(path: str | bytes | Path, flags: int, mode: int = 0o777, **options: int) -> int:
        if isinstance(path, str) and len(path) == 64:
            opened.append(path)
        return original(path, flags, mode, **options)

    monkeypatch.setattr(os, "open", tracked)
    return opened


@pytest.mark.parametrize("command", [("provenance", "trace"), ("inquiry", "inspect")])
@pytest.mark.parametrize("sizes", [(16 * 1024 * 1024 + 1,), (16 * 1024 * 1024,) * 5])
def test_cli_rejects_record_byte_overage_before_opening_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: tuple[str, str],
    sizes: tuple[int, ...],
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    inquiry_id, _ = create_inquiry(store, spec)
    for index, size in enumerate(sizes):
        path = store.workspace / "records" / f"{index:064x}"
        with path.open("wb") as stream:
            _ = stream.truncate(size)
    opened = _track_object_opens(monkeypatch)
    # When
    result = run_cli(*command, inquiry_id, "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert "read byte limit" in str(result.exception)
    assert not opened


def test_cli_trace_rejects_record_count_before_opening_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    for index in range(10_001):
        (store.workspace / "records" / f"{index:064x}").touch()
    opened = _track_object_opens(monkeypatch)
    # When
    result = run_cli(
        "provenance", "trace", spec.document_ids[0], "--workspace", str(store.workspace)
    )
    # Then
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert "records exceed" in str(result.exception)
    assert not opened


def test_cli_trace_leaves_blob_objects_unchecked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    document_id = spec.document_ids[0]
    document = store.get_record(document_id, Document)
    _ = (store.workspace / "sources" / document.source_sha256).write_bytes(b"tampered source")
    opened = _track_object_opens(monkeypatch)
    # When
    result = run_cli("provenance", "trace", document_id, "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    trace = ProvenanceTrace.model_validate_json(result.stdout)
    assert trace.integrity_checked is False
    assert document.source_sha256 not in opened
    assert {(node.target_kind, node.available) for node in trace.nodes} == {
        ("record", True),
        ("source_blob", None),
        ("text_blob", None),
    }


def test_cli_trace_rejects_a_correctly_addressed_noncanonical_record(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    document = store.get_record(spec.document_ids[0], Document)
    noncanonical = b" " + canonical_bytes(document)
    identity = hashlib.sha256(noncanonical).hexdigest()
    _ = (store.workspace / "records" / identity).write_bytes(noncanonical)
    # When
    result = run_cli("provenance", "trace", identity, "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert "Noncanonical record" in str(result.exception)


def test_cli_inspection_when_referenced_blob_mismatches_retains_diagnostics(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    identity, _ = create_inquiry(store, spec)
    document = store.get_record(spec.document_ids[0], Document)
    _ = (store.workspace / "sources" / document.source_sha256).write_bytes(b"tampered source")
    # When
    result = run_cli("inquiry", "inspect", identity, "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    inspected = InquiryInspection.model_validate_json(result.stdout).documents[0]
    assert (inspected.citation_eligibility, inspected.text) == ("mismatch", None)


def test_cli_inspection_refuses_oversized_replay_blob_as_budget_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    inquiry_id, _ = create_inquiry(store, spec)
    document = store.get_record(spec.document_ids[0], Document)
    path = store.workspace / "sources" / document.source_sha256
    with path.open("r+b") as stream:
        _ = stream.truncate(32 * 1024 * 1024 + 1)
    opened = _track_object_opens(monkeypatch)
    # When
    result = run_cli("inquiry", "inspect", inquiry_id, "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert "read byte limit" in str(result.exception)
    assert result.stdout == ""
    assert document.source_sha256 not in opened


def test_source_reads_refuse_aggregate_overage_before_opening_next_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    first = store.put_blob(b"first", area="sources")
    second = store.put_blob(b"second", area="sources")
    reader = SourceObjects(store, limits=ObjectReadLimits(object_bytes=6, total_bytes=10))
    _ = reader.read("sources", first)
    opened = _track_object_opens(monkeypatch)
    # When / Then
    with pytest.raises(ObjectReadBudgetError, match="aggregate"):
        _ = reader.read("sources", second)
    assert not opened
