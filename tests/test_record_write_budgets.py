"""Record writes enforce the same size and count budget as bounded readers."""

from pathlib import Path

import pytest

from folio import bounded_records
from folio.bounded_records import load_bounded_records
from folio.contracts import FolioError, canonical_bytes, record_id
from folio.records import put_record
from folio.source_objects import ObjectReadBudgetError, ObjectReadLimits
from folio.storage import Store
from tests.domain_fixtures import frame
from tests.test_cli import run_cli


def test_cli_put_refuses_oversized_record_input_before_publication(tmp_path: Path) -> None:
    # Given
    oversized = frame()
    oversized = oversized.model_copy(
        update={"definition": "x" * (bounded_records.RECORD_READ_LIMITS.object_bytes + 1)}
    )
    path = tmp_path / "oversized-frame.json"
    _ = path.write_bytes(canonical_bytes(oversized))
    workspace = tmp_path / "workspace"
    # When
    result = run_cli("put", str(path), "--workspace", str(workspace))
    # Then
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert "read byte limit" in str(result.exception)
    assert not workspace.exists()


def test_put_record_refuses_candidate_exceeding_object_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    kept = frame("kept")
    kept_id = put_record(kept, store)
    candidate = frame("too-large")
    # When / Then
    with monkeypatch.context() as patch:
        patch.setattr(
            bounded_records,
            "RECORD_READ_LIMITS",
            ObjectReadLimits(object_bytes=1, total_bytes=1),
        )
        with pytest.raises(ObjectReadBudgetError, match=record_id(candidate)) as failure:
            _ = put_record(candidate, store)
        assert "read byte limit (1)" in str(failure.value)
    assert {identity for identity, _ in store.iter_record_bytes()} == {kept_id}
    assert set(load_bounded_records(store, 10_000)) == {kept_id}


def test_put_record_refuses_aggregate_byte_overage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    kept = frame("kept")
    retained = store.put_record(kept)
    retained_size = len(canonical_bytes(kept))
    monkeypatch.setattr(
        bounded_records,
        "RECORD_READ_LIMITS",
        ObjectReadLimits(object_bytes=retained_size * 2, total_bytes=retained_size),
    )
    candidate = frame("aggregate-overage")
    # When / Then
    with pytest.raises(ObjectReadBudgetError, match="aggregate read byte limit"):
        _ = put_record(candidate, store)
    assert {identity for identity, _ in store.iter_record_bytes()} == {retained}


def test_put_record_refuses_count_overage_and_keeps_workspace_readable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    monkeypatch.setattr(bounded_records, "RECORD_COUNT_LIMIT", 2)
    written = tuple(put_record(frame(f"item-{index}"), store) for index in range(2))
    # When / Then
    with pytest.raises(FolioError, match="input limit \\(2\\)"):
        _ = put_record(frame("item-2"), store)
    assert {identity for identity, _ in store.iter_record_bytes()} == set(written)
    assert set(load_bounded_records(store, 2)) == set(written)
