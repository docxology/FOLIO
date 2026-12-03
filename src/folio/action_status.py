"""Aggregate separately retained decisions without replacing disagreement."""

from collections.abc import Iterable

from folio.action_models import ActionStatus, InquiryActionReview
from folio.report_eligibility import RecordEligibility


def action_review_status(reviews: tuple[InquiryActionReview, ...]) -> ActionStatus:
    """Return an aggregate over exactly the supplied decisions."""
    decisions = frozenset(review.decision for review in reviews)
    if not decisions:
        return "unreviewed"
    if len(decisions) > 1:
        return "conflicting"
    return reviews[0].decision


def observed_action_review_status(
    reviews: Iterable[tuple[InquiryActionReview, RecordEligibility | None]],
) -> ActionStatus:
    """Give authority only to decisions with verified required closures."""
    return action_review_status(
        tuple(review for review, observed in reviews if observed and observed.state == "verified")
    )
