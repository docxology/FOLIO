"""Action inspection uses shared freshness and source eligibility while retaining history."""

from pathlib import Path

from folio.action_inspection import inspect_action
from folio.action_models import ActionOutcomeSpec, ActionSpec
from folio.actions import propose_action, record_action_outcome, review_action
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.source_models import Document
from tests.action_fixtures import action_fixture, outcome_spec, review_spec


def test_action_inspection_retains_all_decisions_and_outcomes_when_status_conflicts(
    tmp_path: Path,
) -> None:
    # Given: one action has independent disagreement and two manually recorded results.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    for decision in ("accepted", "rejected"):
        _ = review_action(store, action_id, review_spec(decision))
    for key in ("first-result", "second-result"):
        request = ActionOutcomeSpec.model_validate(
            outcome_spec(action, evidence_id).model_dump() | {"key": key}
        )
        _ = record_action_outcome(store, action_id, request)
    # When: the read-only inspection projects the retained history.
    result = inspect_action(store, action_id)
    # Then: disagreement and every result remain explicit beside independent eligibility.
    assert result.status == "conflicting"
    assert len(result.reviews) == len(result.review_ids) == 2
    assert len(result.outcomes) == len(result.outcome_ids) == 2
    assert result.input_freshness == "current"
    assert result.source_eligibility.state == "verified"


def test_action_inputs_become_stale_when_selected_inquiry_has_successor(tmp_path: Path) -> None:
    # Given: an action retains an earlier exact inquiry selection.
    store, spec, _ = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    request = InquirySpec.model_validate(
        inquiry.model_dump(exclude={"kind"})
        | {"version": 2, "revision_of": spec.inquiry_id, "question": "A later question?"}
    )
    _ = create_inquiry(store, request)
    # When: freshness is observed after that revision.
    result = inspect_action(store, action_id)
    # Then: historical inputs remain verifiable while their revision freshness is stale.
    assert result.input_freshness == "stale"
    assert result.source_eligibility.state == "verified"


def test_action_inspection_keeps_history_when_source_bytes_are_damaged(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    review_id, review = review_action(store, action_id, review_spec())
    outcome_id, outcome = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    document = store.get_record(inquiry.document_ids[0], Document)
    _ = (store.workspace / "sources" / document.source_sha256).write_bytes(b"altered")

    result = inspect_action(store, action_id)
    assert result.reviews == (review,)
    assert result.outcomes == (outcome,)
    assert result.status == "unreviewed"
    assert result.source_eligibility.state == "mismatch"
    assert {item.id: item.eligibility.state for item in result.history_eligibility} == {
        review_id: "mismatch",
        outcome_id: "mismatch",
    }


def test_action_revision_is_current_when_predecessor_is_lineage_only(tmp_path: Path) -> None:
    # Given: a properly linked action successor retains the same exact semantic inputs.
    store, spec, _ = action_fixture(tmp_path)
    first_id, _ = propose_action(store, spec)
    successor_id, _ = propose_action(
        store,
        ActionSpec.model_validate(spec.model_dump() | {"version": 2, "revision_of": first_id}),
    )
    # When: freshness classifies the successor using typed edge roles.
    result = inspect_action(store, successor_id)
    # Then: a superseded lineage predecessor does not make the successor historical.
    assert result.input_freshness == "current"
