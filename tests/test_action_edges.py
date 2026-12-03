"""Qualified membership, chronological snapshots, and exact revision boundaries."""

from pathlib import Path

import pytest

from folio.action_models import ActionAlternative, ActionOutcomeSpec, ActionSpec, OutcomeObservation
from folio.actions import propose_action, record_action_outcome, review_action
from folio.composition import Option
from folio.contracts import FolioError
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.records import verify_workspace
from tests.action_fixtures import action_fixture, outcome_spec, review_spec
from tests.domain_fixtures import frame


@pytest.mark.parametrize("position", ["a", "unknown"])
def test_alternative_rejects_unselected_frame_when_labels_match(
    tmp_path: Path, position: str
) -> None:
    # Given: another saved frame has a matching label but is outside the selected inquiry.
    store, spec, _ = action_fixture(tmp_path)
    other_id = store.put_record(frame("other"))
    alternative = ActionAlternative.model_validate(
        spec.alternatives[0].model_dump()
        | {"position": Option(frame_id=other_id, position_key=position)}
    )
    invalid = ActionSpec.model_validate(
        spec.model_dump() | {"alternatives": (alternative, spec.alternatives[1])}
    )
    # When / Then: frame qualification cannot be bypassed through a matching position name.
    with pytest.raises(FolioError):
        _ = propose_action(store, invalid)


def test_context_keeps_outside_record_when_membership_is_unchanged(tmp_path: Path) -> None:
    # Given: an action explicitly consults a saved frame outside its inquiry.
    store, spec, _ = action_fixture(tmp_path)
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    outside_id = store.put_record(frame("context-only"))
    request = ActionSpec.model_validate(spec.model_dump() | {"context_ids": (outside_id,)})
    # When: the proposal is retained.
    _, action = propose_action(store, request)
    # Then: context is preserved without enlarging inquiry membership.
    assert action.context_ids == (outside_id,)
    assert store.get_record(spec.inquiry_id, InquiryObject) == inquiry
    assert outside_id not in inquiry.frame_ids


def test_action_revision_accepts_explicit_inquiry_successor_when_lineage_matches(
    tmp_path: Path,
) -> None:
    # Given: an action's inquiry has a separately retained same-key revision.
    store, spec, _ = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    request = InquirySpec.model_validate(
        inquiry.model_dump(exclude={"kind"})
        | {"revision_of": spec.inquiry_id, "version": 2, "question": "What changed?"}
    )
    inquiry_id, _ = create_inquiry(store, request)
    revision = ActionSpec.model_validate(
        spec.model_dump() | {"version": 2, "revision_of": action_id, "inquiry_id": inquiry_id}
    )
    # When: a new action revision explicitly selects the inquiry revision.
    _, updated = propose_action(store, revision)
    # Then: both original and successor preserve a verified exact lineage.
    assert updated.inquiry_id == inquiry_id
    assert verify_workspace(store) == ()


def test_action_revision_rejects_other_inquiry_when_members_match(tmp_path: Path) -> None:
    # Given: another inquiry selects identical records under a distinct inquiry key.
    store, spec, _ = action_fixture(tmp_path)
    action_id, _ = propose_action(store, spec)
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    other_id, _ = create_inquiry(
        store, InquirySpec.model_validate(inquiry.model_dump(exclude={"kind"}) | {"key": "other"})
    )
    invalid = ActionSpec.model_validate(
        spec.model_dump() | {"version": 2, "revision_of": action_id, "inquiry_id": other_id}
    )
    # When / Then: matching members cannot substitute for exact inquiry-key lineage.
    with pytest.raises(FolioError):
        _ = propose_action(store, invalid)


def test_outcome_rejects_review_of_another_action_when_recorded(tmp_path: Path) -> None:
    # Given: a decision belongs to a different saved action.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    other_id, _ = propose_action(
        store, ActionSpec.model_validate(spec.model_dump() | {"key": "other-action"})
    )
    review_id, _ = review_action(store, other_id, review_spec())
    invalid = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": (review_id,)}
    )
    # When / Then: a decision about a different proposal cannot supply approval.
    with pytest.raises(FolioError):
        _ = record_action_outcome(store, action_id, invalid)


def test_outcome_revision_keeps_exact_action_when_proposals_are_related(tmp_path: Path) -> None:
    # Given: an outcome exists for an action that now has a revision.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    outcome_id, outcome = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    revised_id, _ = propose_action(
        store,
        ActionSpec.model_validate(spec.model_dump() | {"version": 2, "revision_of": action_id}),
    )
    invalid = ActionOutcomeSpec.model_validate(
        outcome.model_dump(exclude={"kind", "action_id", "review_status_at_recording"})
        | {"version": 2, "revision_of": outcome_id}
    )
    # When / Then: outcome revisions cannot silently move to another exact proposal.
    with pytest.raises(FolioError):
        _ = record_action_outcome(store, revised_id, invalid)


def test_outcome_accepts_rejected_review_when_observation_is_explicit(tmp_path: Path) -> None:
    # Given: an action was rejected by a separately retained reviewer.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    review_id, _ = review_action(store, action_id, review_spec("rejected"))
    request = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": (review_id,)}
    )
    # When: an attributable observation is still recorded.
    _, outcome = record_action_outcome(store, action_id, request)
    # Then: retention preserves rejection rather than inventing approval.
    assert outcome.review_status_at_recording == "rejected"


def test_outcome_rejects_unproposed_position_when_frame_is_selected(tmp_path: Path) -> None:
    # Given: an outcome observation names an option absent from the exact action alternatives.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    observation = OutcomeObservation(
        position=Option(frame_id=spec.alternatives[0].position.frame_id, position_key="unknown"),
        observation="A manually supplied result.",
        implication="A manually supplied implication.",
    )
    invalid = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"observations": (observation,)}
    )
    # When / Then: source-frame membership cannot substitute for a proposed alternative.
    with pytest.raises(FolioError):
        _ = record_action_outcome(store, action_id, invalid)


@pytest.mark.parametrize("version", [1, 3])
def test_outcome_revision_rejects_non_next_version_when_recorded(
    tmp_path: Path, version: int
) -> None:
    # Given: a successor references a real outcome but repeats or skips its next version.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    request = outcome_spec(action, evidence_id)
    outcome_id, _ = record_action_outcome(store, action_id, request)
    invalid = ActionOutcomeSpec.model_validate(
        request.model_dump() | {"version": version, "revision_of": outcome_id}
    )
    # When / Then: exact next-version ancestry is required before publication.
    with pytest.raises(FolioError):
        _ = record_action_outcome(store, action_id, invalid)
