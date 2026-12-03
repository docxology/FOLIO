"""Action services preserve decisions and observations without executing proposals."""

import fcntl
from datetime import timedelta
from pathlib import Path

import pytest

from folio.action_models import ActionOutcomeSpec, ActionSpec, InquiryActionOutcome
from folio.action_status import action_review_status
from folio.actions import propose_action, record_action_outcome, review_action
from folio.assessment import Assessment, Policy
from folio.bundle_files import directory_handle
from folio.contracts import FolioError
from folio.records import load_records, verify_workspace
from tests.action_fixtures import action_fixture, outcome_spec, review_spec


def test_action_and_outcome_share_lineage_publication_admission(tmp_path: Path) -> None:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    next_spec = spec.model_copy(update={"key": "another-action"})
    result_spec = outcome_spec(action, evidence_id)
    before = tuple(store.iter_record_bytes())
    with directory_handle(store.workspace / "records") as directory:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(FolioError, match="already being published"):
            _ = propose_action(store, next_spec)
        with pytest.raises(FolioError, match="already being published"):
            _ = record_action_outcome(store, action_id, result_spec)
    assert tuple(store.iter_record_bytes()) == before
    _ = propose_action(store, next_spec)
    _ = record_action_outcome(store, action_id, result_spec)
    assert verify_workspace(store) == ()


def test_action_outcome_remains_unreviewed_when_no_decisions_consulted(tmp_path: Path) -> None:
    # Given: a proposal has no reviews and a manual outcome has real evidence.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    before = tuple(
        item for item in load_records(store).values() if isinstance(item, Assessment | Policy)
    )
    # When: the caller records an observation without any consulted decisions.
    _, outcome = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    # Then: unreviewed remains explicit and no assessment or policy is generated.
    assert outcome.review_status_at_recording == "unreviewed"
    assert (
        tuple(
            item for item in load_records(store).values() if isinstance(item, Assessment | Policy)
        )
        == before
    )
    assert verify_workspace(store) == ()


def test_outcome_retains_historical_snapshot_when_later_review_disagrees(tmp_path: Path) -> None:
    # Given: an outcome consulted the sole accepted review.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    accepted_id, accepted = review_action(store, action_id, review_spec())
    request = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": (accepted_id,)}
    )
    outcome_id, outcome = record_action_outcome(store, action_id, request)
    # When: a later independent decision rejects that same proposal.
    _, rejected = review_action(store, action_id, review_spec("rejected"))
    # Then: current disagreement cannot rewrite the earlier outcome's consulted history.
    assert action_review_status((accepted, rejected)) == "conflicting"
    assert store.get_record(outcome_id, InquiryActionOutcome) == outcome
    assert outcome.review_status_at_recording == "accepted"


def test_outcome_records_conflicting_reviews_when_both_are_consulted(tmp_path: Path) -> None:
    # Given: retained decisions disagree about one exact action.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    identities = tuple(
        review_action(store, action_id, review_spec(decision))[0]
        for decision in ("accepted", "rejected")
    )
    request = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": identities}
    )
    # When: a manual outcome explicitly consults both retained decisions.
    _, outcome = record_action_outcome(store, action_id, request)
    # Then: conflicting status permits observation retention without implying approval.
    assert outcome.review_status_at_recording == "conflicting"
    assert outcome.review_ids == identities


@pytest.mark.parametrize("version", [1, 3])
def test_action_revision_rejects_non_next_version_when_proposed(
    tmp_path: Path, version: int
) -> None:
    # Given: a successor points at an existing action but skips exact next-version rules.
    store, spec, _ = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    invalid = ActionSpec.model_validate(
        spec.model_dump() | {"revision_of": action_id, "version": version}
    )
    before = tuple(store.iter_record_bytes())
    # When / Then: no invalid successor or partial publication is retained.
    with pytest.raises(FolioError):
        _ = propose_action(store, invalid)
    assert tuple(store.iter_record_bytes()) == before


def test_outcome_rejects_predating_consulted_review_when_recorded(tmp_path: Path) -> None:
    # Given: a consulted review is later than the proposed outcome timestamp.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    later = review_spec().model_copy(update={"reviewed_at": spec.authored_at + timedelta(days=1)})
    review_id, _ = review_action(store, action_id, later)
    invalid = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": (review_id,)}
    )
    # When / Then: the outcome cannot claim consultation before the decision existed.
    with pytest.raises(FolioError):
        _ = record_action_outcome(store, action_id, invalid)


def test_multiple_outcomes_survive_when_distinct_keys_are_recorded(tmp_path: Path) -> None:
    # Given: two manually recorded results concern the same action.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    first_id, first = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    later = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"key": "second-result"}
    )
    # When: the second independent result is retained.
    second_id, second = record_action_outcome(store, action_id, later)
    # Then: both exact observations remain addressable.
    assert first_id != second_id
    assert store.get_record(first_id, InquiryActionOutcome) == first
    assert store.get_record(second_id, InquiryActionOutcome) == second
