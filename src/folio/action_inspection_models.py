"""Read-only action inspection output with independent integrity and freshness."""

from folio.action_models import (
    ActionStatus,
    InquiryAction,
    InquiryActionOutcome,
    InquiryActionReview,
)
from folio.contracts import Hash, Record
from folio.report_eligibility import RecordEligibility
from folio.report_models import Freshness


class ActionHistoryEligibility(Record):
    """Closure integrity for an exact retained review or outcome."""

    id: Hash
    eligibility: RecordEligibility


class ActionInspection(Record):
    """A proposal and its full retained history, with no implied execution authority."""

    action_id: Hash
    action: InquiryAction
    status: ActionStatus
    review_ids: tuple[Hash, ...]
    reviews: tuple[InquiryActionReview, ...]
    outcome_ids: tuple[Hash, ...]
    outcomes: tuple[InquiryActionOutcome, ...]
    input_freshness: Freshness
    freshness_reasons: tuple[str, ...] = ()
    source_eligibility: RecordEligibility
    history_eligibility: tuple[ActionHistoryEligibility, ...] = ()
