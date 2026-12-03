"""Inspect action histories through shared reference and source authorities."""

from folio.action_inspection_models import ActionHistoryEligibility, ActionInspection
from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.action_status import observed_action_review_status
from folio.bounded_records import RECORD_READ_LIMITS, load_bounded_records
from folio.contracts import FolioError, Hash
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.record_validation import RecordValidation
from folio.report_freshness import record_freshness
from folio.source_verification import SourceVerification
from folio.storage import Store, digest_filename


def inspect_action(store: Store, action_id: Hash) -> ActionInspection:
    """Return all exact decisions and outcomes without publishing or rewriting history."""
    action_id = digest_filename(action_id)
    records = load_bounded_records(store, INSPECTION_LIMITS.workspace_records)
    action = records.get(action_id)
    if not isinstance(action, InquiryAction):
        message = f"Action is missing or has the wrong kind: {action_id}"
        raise FolioError(message)
    reviews = tuple(
        (identity, record)
        for identity, record in sorted(records.items())
        if isinstance(record, InquiryActionReview) and record.action_id == action_id
    )
    outcomes = tuple(
        (identity, record)
        for identity, record in sorted(records.items())
        if isinstance(record, InquiryActionOutcome) and record.action_id == action_id
    )
    review_ids = tuple(identity for identity, _ in reviews)
    outcome_ids = tuple(identity for identity, _ in outcomes)
    history_ids = (*review_ids, *outcome_ids)
    freshness, reasons = record_freshness(action_id, records)
    with SourceVerification(store, records) as sources:
        eligibility = RecordValidation(
            store, records, sources=sources, read_limits=RECORD_READ_LIMITS
        ).observe((action_id, *history_ids))
    return ActionInspection(
        action_id=action_id,
        action=action,
        status=observed_action_review_status(
            (review, eligibility[identity]) for identity, review in reviews
        ),
        review_ids=review_ids,
        reviews=tuple(record for _, record in reviews),
        outcome_ids=outcome_ids,
        outcomes=tuple(record for _, record in outcomes),
        input_freshness=freshness,
        freshness_reasons=reasons,
        source_eligibility=eligibility[action_id],
        history_eligibility=tuple(
            ActionHistoryEligibility(id=identity, eligibility=eligibility[identity])
            for identity in history_ids
        ),
    )
