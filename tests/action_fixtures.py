"""Real saved inquiry sources and accountable action inputs for focused tests."""

from pathlib import Path

from folio.action_models import (
    ActionAlternative,
    ActionOutcomeSpec,
    ActionReviewSpec,
    ActionSpec,
    InquiryAction,
    OutcomeObservation,
)
from folio.assessment import Claim, Evidence
from folio.composition import Option
from folio.contracts import Hash
from folio.inquiry import create_inquiry
from folio.records import put_records
from folio.storage import Store
from tests.domain_fixtures import AUTHORED_AT, inquiry_fixture


def action_fixture(path: Path) -> tuple[Store, ActionSpec, Hash]:
    store, inquiry = inquiry_fixture(path)
    inquiry_id, _ = create_inquiry(store, inquiry)
    claim = Claim(anchor_id=inquiry.anchor_ids[0], claim_type="empirical", speaker="author")
    claim_id = store.put_record(claim)
    evidence = Evidence(
        claim_id=claim_id,
        document_id=inquiry.document_ids[0],
        anchor_id=inquiry.anchor_ids[0],
        locator="source passage",
        access="available",
    )
    evidence_id = put_records((evidence,), store)[0]
    return (
        store,
        ActionSpec(
            key="sample-observation",
            version=1,
            inquiry_id=inquiry_id,
            alternatives=tuple(
                ActionAlternative(
                    position=Option(frame_id=inquiry.frame_ids[0], position_key=key),
                    predicted_outcome=f"predicted {key}",
                    implication=f"implication {key}",
                )
                for key in ("a", "b")
            ),
            context_ids=(inquiry.anchor_ids[0],),
            proposed_observation="Read the preserved source for a discriminating observation.",
            falsification_conditions=("The proposed distinction fails in the supplied context.",),
            rationale="Preserve competing expectations.",
            author="researcher",
            authored_at=AUTHORED_AT,
        ),
        evidence_id,
    )


def review_spec(decision: str = "accepted") -> ActionReviewSpec:
    return ActionReviewSpec.model_validate(
        {
            "decision": decision,
            "reviewer": "reader",
            "rationale": "reviewed the stated distinction",
            "reviewed_at": AUTHORED_AT,
        }
    )


def outcome_spec(action: InquiryAction, evidence_id: Hash) -> ActionOutcomeSpec:
    return ActionOutcomeSpec(
        key="sample-result",
        version=1,
        summary="A manually recorded observation.",
        observations=(
            OutcomeObservation(
                position=action.alternatives[0].position,
                observation="The source contains the stated pattern.",
                implication="This observation bears on the first alternative.",
            ),
        ),
        evidence_ids=(evidence_id,),
        author="researcher",
        recorded_at=AUTHORED_AT,
    )
