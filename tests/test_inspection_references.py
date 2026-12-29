"""Compare real inspection diagnostics with what a saved inspection may claim."""

import json
from collections.abc import Mapping, Sequence
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.action_inspection_models import ActionInspection
from folio.action_models import ActionSpec, InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.actions import inspect_action, propose_action, record_action_outcome, review_action
from folio.contracts import FolioError, Hash
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.storage import Store
from tests.action_fixtures import action_fixture, outcome_spec, review_spec


def _inspect(store: Store, identity: Hash) -> ActionInspection:
    before = tuple(store.iter_record_bytes())
    result = inspect_action(store, identity)
    assert tuple(store.iter_record_bytes()) == before
    assert ActionInspection.model_validate_json(result.model_dump_json()) == result
    return result


def _promote(result: ActionInspection, identity: Hash) -> Sequence[Mapping[str, object]]:
    return [
        row.model_dump(mode="json") | {"eligibility": {"state": "verified"}}
        if row.id == identity
        else row.model_dump(mode="json")
        for row in result.history_eligibility
    ]


@pytest.mark.parametrize(
    "case",
    ["original-v2", "revision-v1", "inquiry-is-frame", "parent-is-inquiry", "parent-is-frame"],
)
def test_impossible_verified_action_cannot_authorize_a_review(tmp_path: Path, case: str) -> None:
    store, spec, _ = action_fixture(tmp_path)
    frame = spec.alternatives[0].position.frame_id
    if case == "revision-v1":
        parent, _ = propose_action(store, spec)
        changes: Mapping[str, object] = {"revision_of": parent}
    else:
        changes = {
            "original-v2": {"version": 2},
            "inquiry-is-frame": {"inquiry_id": frame},
            "parent-is-inquiry": {"version": 2, "revision_of": spec.inquiry_id},
            "parent-is-frame": {"version": 2, "revision_of": frame},
        }[case]
    # Store real canonical records below semantic admission, as a damaged workspace could.
    action_id = store.put_record(InquiryAction.model_validate({**spec.model_dump(), **changes}))
    review_id = store.put_record(
        InquiryActionReview.model_validate(review_spec().model_dump() | {"action_id": action_id})
    )
    result = _inspect(store, action_id)
    assert result.source_eligibility.state == "mismatch"
    assert result.review_ids == (review_id,)
    assert result.history_eligibility[0].eligibility.state == "mismatch"
    assert result.status == "unreviewed"

    # Only the claims change. All bytes inside the action and review, and their IDs, stay exact.
    edited = result.model_dump(mode="json") | {
        "source_eligibility": {"state": "verified"},
        "history_eligibility": _promote(result, review_id),
        "status": "accepted",
    }
    with pytest.raises(ValidationError, match="verified action"):
        _ = ActionInspection.model_validate_json(json.dumps(edited))


@pytest.mark.parametrize("role", ["action", "parent", "review", "outcome", "inquiry", "frame"])
def test_verified_outcome_cannot_reuse_known_non_evidence_ids(tmp_path: Path, role: str) -> None:
    store, spec, evidence = action_fixture(tmp_path)
    parent, _ = propose_action(store, spec)
    # Context may legitimately contain evidence. The action predecessor is external to the report.
    successor = ActionSpec.model_validate(
        spec.model_dump() | {"version": 2, "revision_of": parent, "context_ids": (evidence,)}
    )
    action_id, action = propose_action(store, successor)
    review_id, _ = review_action(store, action_id, review_spec())
    outcome_id, _ = record_action_outcome(store, action_id, outcome_spec(action, evidence))
    wrong_id = {
        "action": action_id,
        "parent": parent,
        "review": review_id,
        "outcome": outcome_id,
        "inquiry": spec.inquiry_id,
        "frame": spec.alternatives[0].position.frame_id,
    }[role]
    bad_id = store.put_record(
        InquiryActionOutcome.model_validate(
            outcome_spec(action, wrong_id).model_dump()
            | {
                "key": "wrong-evidence",
                "action_id": action_id,
                "review_ids": (review_id,),
                "review_status_at_recording": "accepted",
            }
        )
    )
    result = _inspect(store, action_id)
    assert result.status == "accepted"
    assert {row.id: row.eligibility.state for row in result.history_eligibility} == {
        review_id: "verified",
        outcome_id: "verified",
        bad_id: "mismatch",
    }
    edited = result.model_dump(mode="json") | {"history_eligibility": _promote(result, bad_id)}
    with pytest.raises(ValidationError, match="evidence"):
        _ = ActionInspection.model_validate_json(json.dumps(edited))


@pytest.mark.parametrize("missing", ["inquiry", "predecessor", "context"])
def test_missing_action_inputs_withhold_review_authority(tmp_path: Path, missing: str) -> None:
    store, spec, _ = action_fixture(tmp_path)
    absent = "f" * 64
    changes = {
        "inquiry": {"inquiry_id": absent},
        "predecessor": {"revision_of": absent, "version": 2},
        "context": {"context_ids": (absent,)},
    }[missing]
    action_id = store.put_record(InquiryAction.model_validate({**spec.model_dump(), **changes}))
    review_id = store.put_record(
        InquiryActionReview.model_validate(review_spec().model_dump() | {"action_id": action_id})
    )
    result = _inspect(store, action_id)
    assert result.source_eligibility.state == "unavailable"
    assert result.review_ids == (review_id,)
    assert result.history_eligibility[0].eligibility.state == "unavailable"
    assert result.status == "unreviewed"
    edited = result.model_dump(mode="json") | {
        "history_eligibility": _promote(result, review_id),
        "status": "accepted",
    }
    with pytest.raises(ValidationError, match="requires verified action"):
        _ = ActionInspection.model_validate_json(json.dumps(edited))


@pytest.mark.parametrize("case", ["absent", "wrong-kind", "superseded", "predating"])
def test_broken_consultation_cannot_vote_or_receive_verification(tmp_path: Path, case: str) -> None:
    store, spec, evidence = action_fixture(tmp_path)
    original, _ = propose_action(store, spec)
    old_review, _ = review_action(store, original, review_spec())
    revision = ActionSpec.model_validate(
        spec.model_dump() | {"revision_of": original, "version": 2}
    )
    current, action = propose_action(store, revision)
    old = _inspect(store, original)
    assert (old.input_freshness, old.status) == ("stale", "accepted")
    assert _inspect(store, current).status == "unreviewed"
    rejected, _ = review_action(store, current, review_spec("rejected"))
    if case == "predating":
        consulted = store.put_record(
            InquiryActionReview.model_validate(
                review_spec().model_dump()
                | {"action_id": current, "reviewed_at": action.authored_at - timedelta(seconds=1)}
            )
        )
    else:
        consulted = {"absent": "f" * 64, "wrong-kind": current, "superseded": old_review}[case]
    outcome_id = store.put_record(
        InquiryActionOutcome.model_validate(
            outcome_spec(action, evidence).model_dump()
            | {
                "action_id": current,
                "review_ids": (consulted,),
                "review_status_at_recording": "accepted",
            }
        )
    )
    result = _inspect(store, current)
    assert (result.input_freshness, result.status) == ("current", "rejected")
    assert result.outcomes[0].review_status_at_recording == "accepted"
    states = {row.id: row.eligibility.state for row in result.history_eligibility}
    assert states == {
        rejected: "verified",
        outcome_id: "unavailable" if case == "absent" else "mismatch",
        **({consulted: "mismatch"} if case == "predating" else {}),
    }
    edited = result.model_dump(mode="json") | {"history_eligibility": _promote(result, outcome_id)}
    with pytest.raises(ValidationError, match="requires verified consulted reviews"):
        _ = ActionInspection.model_validate_json(json.dumps(edited))


def test_missing_and_wrong_kind_action_targets_do_not_supply_reviews(tmp_path: Path) -> None:
    store, spec, evidence = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    for target in ("f" * 64, evidence):
        _ = store.put_record(
            InquiryActionReview.model_validate(review_spec().model_dump() | {"action_id": target})
        )
        with pytest.raises(FolioError, match="missing or has the wrong kind"):
            _ = inspect_action(store, target)
    with pytest.raises(FolioError, match="Invalid SHA-256 identifier"):
        _ = inspect_action(store, "not-an-id")
    result = _inspect(store, action_id)
    assert result.status == "unreviewed"
    assert result.review_ids == ()


def test_superseded_inquiry_preserves_verified_conflict(tmp_path: Path) -> None:
    store, spec, _ = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    for decision in ("accepted", "rejected"):
        _ = review_action(store, action_id, review_spec(decision))
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    successor = InquirySpec.model_validate(
        inquiry.model_dump(exclude={"kind"}) | {"version": 2, "revision_of": spec.inquiry_id}
    )
    _ = create_inquiry(store, successor)
    result = _inspect(store, action_id)
    assert result.input_freshness == "stale"
    assert result.source_eligibility.state == "verified"
    assert result.status == "conflicting"


def test_competing_action_revisions_do_not_pool_their_reviews(tmp_path: Path) -> None:
    store, spec, _ = action_fixture(tmp_path)
    original, _ = propose_action(store, spec)
    branches: dict[str, Hash] = {}
    for decision in ("accepted", "rejected"):
        branch = ActionSpec.model_validate(
            spec.model_dump() | {"version": 2, "revision_of": original, "rationale": decision}
        )
        identity, _ = propose_action(store, branch)
        _ = review_action(store, identity, review_spec(decision))
        branches[decision] = identity
    for decision, identity in branches.items():
        result = _inspect(store, identity)
        assert result.input_freshness == "ambiguous"
        assert result.status == decision
        assert len(result.review_ids) == 1
    assert _inspect(store, original).status == "unreviewed"
