"""Publish validated proposals, decisions, and outcomes without executing actions."""

from folio.action_inspection import inspect_action
from folio.action_models import (
    ActionOutcomeSpec,
    ActionReviewSpec,
    ActionSpec,
    InquiryAction,
    InquiryActionOutcome,
    InquiryActionReview,
)
from folio.action_status import action_review_status
from folio.contracts import Hash
from folio.records import put_record
from folio.storage import Store

__all__ = ["inspect_action", "propose_action", "record_action_outcome", "review_action"]


def propose_action(store: Store, spec: ActionSpec) -> tuple[Hash, InquiryAction]:
    """Retain an explicit proposal after validating its complete reference closure."""
    action = InquiryAction.model_validate(spec.model_dump())
    return put_record(action, store), action


def review_action(
    store: Store, action_id: Hash, spec: ActionReviewSpec
) -> tuple[Hash, InquiryActionReview]:
    """Append one independent decision while retaining every earlier decision."""
    review = InquiryActionReview.model_validate(spec.model_dump() | {"action_id": action_id})
    return put_record(review, store), review


def record_action_outcome(
    store: Store, action_id: Hash, spec: ActionOutcomeSpec
) -> tuple[Hash, InquiryActionOutcome]:
    """Record observations with a computed snapshot of the exact consulted decisions."""
    reviews = tuple(store.get_record(identity, InquiryActionReview) for identity in spec.review_ids)
    outcome = InquiryActionOutcome.model_validate(
        spec.model_dump()
        | {
            "action_id": action_id,
            "review_status_at_recording": action_review_status(reviews),
        }
    )
    return put_record(outcome, store), outcome
