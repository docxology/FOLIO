"""Exercise operator counts against bounded real inquiry observations."""

from pathlib import Path

from folio.actions import propose_action, record_action_outcome, review_action
from folio.assessment import Observation
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import Span
from folio.operator_analytics import build_operator_analytics
from folio.operator_models import OperatorBurden
from folio.source import Document, ingest, make_anchor
from tests.action_fixtures import action_fixture, outcome_spec, review_spec
from tests.domain_fixtures import inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment


def test_operator_counts_partition_cells_and_union_overlapping_intervals(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    overlap_id, _ = make_anchor(store, spec.document_ids[0], 3, 8)
    selected = InquirySpec.model_validate(
        spec.model_dump() | {"anchor_ids": (*spec.anchor_ids, overlap_id)}
    )
    _ = save_assessment(store, selected, (Observation(position_key="a", state="observed"),))
    inquiry_id, _ = create_inquiry(store, selected)
    before = tuple(store.iter_record_bytes())

    snapshot = build_operator_analytics(inspect_inquiry(store, inquiry_id))

    assert len(snapshot.passages) == 2
    assert len(snapshot.cells) == 4
    contexts = {row.position_key: row for row in snapshot.positions}
    assert contexts.keys() == {"a", "b"}
    assert all(row.total_cells == row.verified_citations == 2 for row in contexts.values())
    assert {state.status: state.count for state in contexts["a"].states} == {
        "observed": 1,
        "no_assessment": 1,
    }
    assert {state.status: state.count for state in contexts["b"].states} == {
        "not_assessed": 1,
        "no_assessment": 1,
    }
    gaps = {item.position_key: item for item in snapshot.gaps}
    assert gaps["a"].outside_selected == OperatorBurden(intervals=1, codepoints=4)
    assert gaps["a"].selected_unassessed == OperatorBurden(intervals=1, codepoints=3)
    assert gaps["b"].selected_unassessed == OperatorBurden(intervals=1, codepoints=8)
    queue = next(
        item
        for item in snapshot.queue
        if item.category == "selected_unassessed" and item.position_key == "a"
    )
    assert queue.spans == (Span(start=5, end=8),)
    assert (queue.intervals, queue.codepoints) == (1, 3)
    assert tuple(store.iter_record_bytes()) == before


def test_operator_keeps_historical_rows_and_unavailable_source_explicit(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    _ = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    inquiry_id, _ = create_inquiry(store, spec)
    replacement = tmp_path / "replacement.txt"
    _ = replacement.write_text("a new reading", encoding="utf-8")
    _ = ingest(replacement, store, revision_of=spec.document_ids[0])

    historical = build_operator_analytics(inspect_inquiry(store, inquiry_id))
    assert {cell.status for cell in historical.cells} == {"historical_only"}
    assert all(
        cell.current_judgments == 0 and cell.historical_judgments == 1 for cell in historical.cells
    )
    assert all(cell.citation_eligibility == "verified" for cell in historical.cells)

    original = store.get_record(spec.document_ids[0], Document)
    _ = (store.workspace / "sources" / original.source_sha256).rename(tmp_path / "original-source")
    unavailable = build_operator_analytics(inspect_inquiry(store, inquiry_id))
    assert unavailable.documents[0].text_codepoints is None
    assert unavailable.passages[0].citation_eligibility == "unavailable"
    assert all(row.verified_citations == 0 for row in unavailable.positions)
    assert all(
        not gap.source_available
        and gap.outside_selected is None
        and gap.selected_unassessed is None
        for gap in unavailable.gaps
    )
    assert any(item.category == "source_problem" for item in unavailable.queue)


def test_operator_keeps_review_status_and_historical_outcomes_separate(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    outcome_id, _ = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    unreviewed = build_operator_analytics(inspect_inquiry(store, spec.inquiry_id))
    history = next(item for item in unreviewed.queue if item.category == "outcome_history")
    assert unreviewed.actions[0].status == "unreviewed"
    assert unreviewed.actions[0].outcome_count == unreviewed.actions[0].verified_outcome_count == 1
    assert history.record_ids == (outcome_id, action_id)

    _ = review_action(store, action_id, review_spec())
    reviewed = build_operator_analytics(inspect_inquiry(store, spec.inquiry_id))
    assert reviewed.actions[0].status == "accepted"
    assert not any(item.category == "action_review" for item in reviewed.queue)
    assert next(item for item in reviewed.queue if item.category == "outcome_history") == history
