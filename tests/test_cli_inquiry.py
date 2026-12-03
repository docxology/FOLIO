"""Cross-layer regression checks through the command interface."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from folio.assessment import Observation, Run
from folio.cli import ObjectList
from folio.contracts import Hash, canonical_bytes, record_id
from folio.demo import create_demo
from folio.record_validation import RecordValidation
from folio.records import load_records
from folio.report_eligibility import RecordEligibility
from folio.report_models import Report
from folio.source import Anchor, ingest
from folio.storage import Store
from tests.domain_fixtures import inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment
from tests.test_cli import run_cli


def test_demo_when_run_resolves_distinct_claims_and_missingness(tmp_path: Path) -> None:
    # Given
    workspace = tmp_path / "demo"
    # When
    result = run_cli("demo", "--workspace", str(workspace))
    # Then
    assert result.exit_code == 0, result.exception
    report = Report.model_validate_json(result.stdout)
    assert report.current_assessments == 3
    assert len({cell.quote for cell in report.cells}) == 3
    recovery = [cell for cell in report.cells if cell.position_key == "recovery"]
    assert all(cell.state == "not_observed" for cell in recovery)
    assert any(cell.state == "not_assessed" for cell in report.cells)
    assert report.issues == ()


def test_report_when_document_revised_excludes_historical_annotations(tmp_path: Path) -> None:
    # Given
    workspace = tmp_path / "demo"
    store = Store(workspace)
    create_demo(store)
    report = Report.model_validate_json(run_cli("report", "--workspace", str(workspace)).stdout)
    source = tmp_path / "revision.md"
    _ = source.write_text("The trial report has been revised.\n", encoding="utf-8")
    _ = ingest(source, store, revision_of=report.cells[0].document_id)
    # When
    result = run_cli("report", "--workspace", str(workspace))
    # Then
    assert result.exit_code == 0, result.exception
    revised = Report.model_validate_json(result.stdout)
    assert revised.current_assessments == 0
    assert revised.historical_assessments == 3
    assert all(summary.position_coverage is None for summary in revised.summaries)


def test_report_when_forged_records_arrive_after_verification_uses_verified_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _, assessment = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    anchor = store.get_record(assessment.anchor_id, Anchor)
    run = store.get_record(assessment.run_id, Run)
    observe = RecordValidation.observe

    def insert_after_observing(
        validation: RecordValidation, root_ids: tuple[Hash, ...]
    ) -> Mapping[Hash, RecordEligibility]:
        observations = observe(validation, root_ids)
        forged_anchor = anchor.model_copy(update={"exact": "WRONG"})
        anchor_id = store.put_record(forged_anchor)
        forged_run = run.model_copy(update={"input_ids": (anchor_id, assessment.frame_id)})
        run_id = store.put_record(forged_run)
        forged_assessment = assessment.model_copy(update={"anchor_id": anchor_id, "run_id": run_id})
        _ = store.put_record(forged_assessment)
        return observations

    monkeypatch.setattr(RecordValidation, "observe", insert_after_observing)
    # When
    result = run_cli("report", "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    assert Report.model_validate_json(result.stdout).current_assessments == 1


def test_put_when_quote_context_forged_preserves_store(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "library")
    create_demo(store)
    originals = [record for record in load_records(store).values() if isinstance(record, Anchor)]
    original = originals[0]
    forged = Anchor(
        document_id=original.document_id,
        start=original.start,
        end=original.end,
        exact=original.exact,
        prefix="Forged prefix",
        suffix=original.suffix,
    )
    path = tmp_path / "forged.json"
    _ = path.write_bytes(canonical_bytes(forged))
    # When
    result = run_cli("put", str(path), "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 1
    assert not (store.workspace / "records" / record_id(forged)).exists()


def test_objects_when_demo_replayed_lists_same_retained_identities(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "demo")
    create_demo(store)
    before = set(load_records(store))
    create_demo(store)
    # When
    result = run_cli("objects", "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    assert {entry.id for entry in ObjectList.model_validate_json(result.stdout).objects} == before
