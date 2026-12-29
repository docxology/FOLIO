"""Action inspection uses shared freshness and source eligibility while retaining history."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.action_inspection import inspect_action
from folio.action_inspection_models import ActionInspection
from folio.action_models import (
    ActionOutcomeSpec,
    ActionReviewSpec,
    ActionSpec,
    InquiryActionOutcome,
    InquiryActionReview,
)
from folio.actions import propose_action, record_action_outcome, review_action
from folio.contracts import record_id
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
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result


def test_action_inspection_binds_serialized_status_to_exact_review_history(tmp_path: Path) -> None:
    store, spec, _ = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    _ = review_action(store, action_id, review_spec("accepted"))
    rejected_id, _ = review_action(store, action_id, review_spec("rejected"))
    result = inspect_action(store, action_id)
    payload = result.model_dump(mode="json")
    first_id, second_id = result.review_ids
    first_review, second_review = result.reviews
    first_history, second_history = result.history_eligibility

    # A verified action can have damaged review closures; review eligibility is keyed by ID.
    mixed_history: list[dict[str, object]] = []
    for entry in reversed(result.history_eligibility):
        wire_entry = entry.model_dump(mode="json")
        if entry.id == rejected_id:
            wire_entry["eligibility"] = {"state": "unavailable"}
        mixed_history.append(wire_entry)
    mixed_payload = payload | {"history_eligibility": mixed_history}
    mixed = ActionInspection.model_validate_json(json.dumps(mixed_payload | {"status": "accepted"}))
    assert mixed.reviews == result.reviews
    assert mixed.review_ids == result.review_ids
    assert mixed.status == "accepted"

    other_id, other_action = propose_action(
        store, ActionSpec.model_validate(spec.model_dump() | {"key": "other-action"})
    )
    foreign_id, foreign_review = review_action(store, other_id, review_spec(first_review.decision))
    first_review_wire = first_review.model_dump(mode="json")
    second_review_wire = second_review.model_dump(mode="json")
    first_history_wire = first_history.model_dump(mode="json")
    second_history_wire = second_history.model_dump(mode="json")
    invalid_cases: tuple[tuple[dict[str, object], str], ...] = (
        ({"action": other_action.model_dump(mode="json")}, "action identity"),
        ({"status": "accepted"}, "status does not match"),
        ({"history_eligibility": mixed_history}, "status does not match"),
        ({"reviews": [first_review_wire]}, "one-to-one"),
        ({"review_ids": [second_id, first_id]}, "review identity"),
        (
            {
                "review_ids": [first_id, first_id],
                "reviews": [first_review_wire, first_review_wire],
                "history_eligibility": [first_history_wire],
                "status": first_review.decision,
            },
            "duplicate retained history ID",
        ),
        (
            {"history_eligibility": [first_history_wire, first_history_wire, second_history_wire]},
            "duplicate",
        ),
        (
            {
                "history_eligibility": [first_history_wire],
                "status": first_review.decision,
            },
            "missing a history eligibility",
        ),
        ({"review_ids": [], "reviews": [], "status": "unreviewed"}, "unretained history ID"),
        (
            {
                "review_ids": [foreign_id, second_id],
                "reviews": [foreign_review.model_dump(mode="json"), second_review_wire],
                "history_eligibility": [
                    first_history_wire | {"id": foreign_id},
                    second_history_wire,
                ],
            },
            "review identity",
        ),
    )
    for overrides, message in invalid_cases:
        with pytest.raises(ValidationError, match=message):
            _ = ActionInspection.model_validate_json(json.dumps(payload | overrides))


def test_action_inspection_requires_exact_outcomes_and_their_eligibility(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    for key in ("first-result", "second-result"):
        request = ActionOutcomeSpec.model_validate(
            outcome_spec(action, evidence_id).model_dump() | {"key": key}
        )
        _ = record_action_outcome(store, action_id, request)
    result = inspect_action(store, action_id)
    payload = result.model_dump(mode="json")
    assert result.status == "unreviewed"
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result

    first_id, second_id = result.outcome_ids
    first_outcome, second_outcome = (item.model_dump(mode="json") for item in result.outcomes)
    first_history, second_history = (
        item.model_dump(mode="json") for item in result.history_eligibility
    )
    other_id, other_action = propose_action(
        store, ActionSpec.model_validate(spec.model_dump() | {"key": "other-action"})
    )
    foreign_id, foreign_outcome = record_action_outcome(
        store, other_id, outcome_spec(other_action, evidence_id)
    )
    invalid_cases: tuple[tuple[dict[str, object], str], ...] = (
        ({"outcomes": []}, "one-to-one"),
        ({"outcome_ids": [second_id, first_id]}, "outcome identity"),
        (
            {
                "outcome_ids": [foreign_id, second_id],
                "outcomes": [foreign_outcome.model_dump(mode="json"), second_outcome],
                "history_eligibility": [first_history | {"id": foreign_id}, second_history],
            },
            "outcome identity",
        ),
        (
            {
                "outcome_ids": [first_id, first_id],
                "outcomes": [first_outcome, first_outcome],
                "history_eligibility": [first_history],
            },
            "duplicate retained history ID",
        ),
        ({"history_eligibility": [first_history]}, "missing a history eligibility"),
        ({"outcomes": [], "outcome_ids": []}, "unretained history ID"),
        (
            {"source_eligibility": {"state": "unavailable"}},
            "verified outcome requires verified action",
        ),
    )
    for overrides, message in invalid_cases:
        with pytest.raises(ValidationError, match=message):
            _ = ActionInspection.model_validate_json(json.dumps(payload | overrides))


def test_verified_outcome_requires_exact_eligible_consulted_reviews(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    accepted_id, _ = review_action(store, action_id, review_spec())
    request = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": (accepted_id,)}
    )
    outcome_id, outcome = record_action_outcome(store, action_id, request)
    later_request = ActionReviewSpec.model_validate(
        review_spec("rejected").model_dump()
        | {"reviewed_at": outcome.recorded_at + timedelta(seconds=1)}
    )
    later_id, later_review = review_action(store, action_id, later_request)
    result = inspect_action(store, action_id)
    payload = result.model_dump(mode="json")
    assert result.status == "conflicting"
    assert result.outcomes[0].review_status_at_recording == "accepted"
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result

    history = {entry.id: entry.model_dump(mode="json") for entry in result.history_eligibility}
    other_history = [history[later_id], history[outcome_id]]
    without_consulted = payload | {
        "review_ids": [later_id],
        "reviews": [later_review.model_dump(mode="json")],
        "status": "rejected",
    }
    mismatched_review = history[accepted_id] | {"eligibility": {"state": "mismatch"}}
    with_mismatched_review = payload | {
        "history_eligibility": [*other_history, mismatched_review],
        "status": "rejected",
    }
    for contradictory in (
        without_consulted | {"history_eligibility": other_history},
        with_mismatched_review,
    ):
        with pytest.raises(ValidationError, match="requires verified consulted reviews"):
            _ = ActionInspection.model_validate_json(json.dumps(contradictory))

    unavailable_outcome = history[outcome_id] | {"eligibility": {"state": "unavailable"}}
    diagnostic = ActionInspection.model_validate_json(
        json.dumps(
            without_consulted | {"history_eligibility": [history[later_id], unavailable_outcome]}
        )
    )
    assert diagnostic.outcomes == (outcome,)

    variants: tuple[tuple[dict[str, object], str], ...] = (
        ({"review_status_at_recording": "conflicting"}, "snapshot does not match"),
        (
            {"review_ids": (later_id,), "review_status_at_recording": "rejected"},
            "cannot predate a consulted review",
        ),
    )
    for changes, message in variants:
        altered = InquiryActionOutcome.model_validate(outcome.model_dump() | changes)
        altered_id = record_id(altered)
        with pytest.raises(ValidationError, match=message):
            _ = ActionInspection.model_validate_json(
                json.dumps(
                    payload
                    | {
                        "outcomes": [altered.model_dump(mode="json")],
                        "outcome_ids": [altered_id],
                        "history_eligibility": [
                            history[accepted_id],
                            history[later_id],
                            history[outcome_id] | {"id": altered_id},
                        ],
                    }
                )
            )


def test_predating_history_is_retained_but_cannot_be_marked_verified(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    predates_action = action.authored_at - timedelta(seconds=1)
    review_id = store.put_record(
        InquiryActionReview.model_validate(
            review_spec().model_dump() | {"action_id": action_id, "reviewed_at": predates_action}
        )
    )
    outcome_id = store.put_record(
        InquiryActionOutcome.model_validate(
            outcome_spec(action, evidence_id).model_dump()
            | {
                "action_id": action_id,
                "recorded_at": predates_action,
                "review_status_at_recording": "unreviewed",
            }
        )
    )
    result = inspect_action(store, action_id)
    assert result.review_ids == (review_id,)
    assert result.outcome_ids == (outcome_id,)
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result

    payload = result.model_dump(mode="json")
    for identity, kind, status in (
        (review_id, "review", "accepted"),
        (outcome_id, "outcome", "unreviewed"),
    ):
        history = [
            entry.model_dump(mode="json") | {"eligibility": {"state": "verified"}}
            if entry.id == identity
            else entry.model_dump(mode="json")
            for entry in result.history_eligibility
        ]
        with pytest.raises(ValidationError, match=rf"verified {kind} cannot predate its action"):
            _ = ActionInspection.model_validate_json(
                json.dumps(payload | {"history_eligibility": history, "status": status})
            )


def test_verified_outcome_revision_requires_a_verified_earlier_predecessor(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    original = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump()
        | {"recorded_at": action.authored_at + timedelta(seconds=1)}
    )
    original_id, _ = record_action_outcome(store, action_id, original)
    revision = ActionOutcomeSpec.model_validate(
        original.model_dump() | {"version": 2, "revision_of": original_id}
    )
    revision_id, valid_revision = record_action_outcome(store, action_id, revision)
    predating_revision = InquiryActionOutcome.model_validate(
        valid_revision.model_dump() | {"recorded_at": action.authored_at}
    )
    predating_id = store.put_record(predating_revision)

    result = inspect_action(store, action_id)
    assert set(result.outcome_ids) == {original_id, revision_id, predating_id}
    assert {entry.id: entry.eligibility.state for entry in result.history_eligibility} == {
        original_id: "verified",
        revision_id: "verified",
        predating_id: "mismatch",
    }
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result

    # Change only the eligibility claims; the embedded records keep their exact IDs.
    payload = result.model_dump(mode="json")
    for identity, eligibility, message in (
        (predating_id, "verified", "outcome revision cannot predate its predecessor"),
        (original_id, "mismatch", "outcome predecessor is missing"),
    ):
        history = [
            entry.model_dump(mode="json") | {"eligibility": {"state": eligibility}}
            if entry.id == identity
            else entry.model_dump(mode="json")
            for entry in result.history_eligibility
        ]
        with pytest.raises(ValidationError, match=message):
            _ = ActionInspection.model_validate_json(
                json.dumps(payload | {"history_eligibility": history})
            )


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
    assert result.status == "unreviewed"
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result


def test_action_inspection_keeps_history_when_source_bytes_are_damaged(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    review_id, review = review_action(store, action_id, review_spec())
    outcome_id, outcome = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    verified_payload = inspect_action(store, action_id).model_dump(mode="json")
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
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result

    for source_eligibility in (
        result.source_eligibility.model_dump(mode="json"),
        {"state": "unavailable"},
    ):
        with pytest.raises(ValidationError, match="verified review requires verified action"):
            _ = ActionInspection.model_validate_json(
                json.dumps(verified_payload | {"source_eligibility": source_eligibility})
            )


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
