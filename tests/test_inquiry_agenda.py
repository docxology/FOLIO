"""Agenda projection inventories existing work without mutating records or choosing science."""

from pathlib import Path

from folio.actions import propose_action, record_action_outcome
from folio.inquiry_agenda import build_agenda
from folio.inquiry_report import inspect_inquiry
from tests.action_fixtures import action_fixture, outcome_spec


def test_agenda_projects_coverage_and_action_work_when_records_exist(tmp_path: Path) -> None:
    # Given: a partly selected source has no assessments, an unreviewed action, and an outcome.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    outcome_id, _ = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    inspection = inspect_inquiry(store, spec.inquiry_id)
    before = tuple(store.iter_record_bytes())
    # When: the administrative agenda is projected from the inspection snapshot.
    agenda = build_agenda(inspection)
    # Then: source coverage, unreviewed action, and exact outcome history remain traceable.
    categories = {item.category for item in agenda.items}
    assert categories >= {
        "selected_unassessed",
        "unselected_text",
        "action_review",
        "outcome_history",
    }
    assert any(outcome_id in item.record_ids for item in agenda.items)
    assert any(item.spans for item in agenda.items if item.category == "unselected_text")
    assert agenda.interpretation == "administrative_review"
    assert tuple(store.iter_record_bytes()) == before


def test_agenda_preserves_unavailable_source_when_bytes_are_missing(tmp_path: Path) -> None:
    # Given: a selected source object is unavailable.
    store, spec, _ = action_fixture(tmp_path)
    inspection = inspect_inquiry(store, spec.inquiry_id)
    document = inspection.documents[0].document
    assert document is not None
    (store.workspace / "sources" / document.source_sha256).unlink()
    unavailable = inspect_inquiry(store, spec.inquiry_id)
    # When: an administrative agenda is projected from that failed observation.
    agenda = build_agenda(unavailable)
    # Then: source problems remain explicit rather than becoming unobserved positions.
    assert any(item.category == "source_problem" for item in agenda.items)
