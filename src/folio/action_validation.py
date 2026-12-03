"""Pure model-only integrity checks for accountable inquiry action records."""

from collections.abc import Mapping
from typing import assert_never

from folio.action_lineage import action_lineage_failures, outcome_lineage_failures
from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.action_status import action_review_status
from folio.assessment import Evidence
from folio.contracts import Hash, Record
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame


def _action_failures(action: InquiryAction, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    failures = list(action_lineage_failures(action, records))
    inquiry = records.get(action.inquiry_id)
    match inquiry:
        case InquiryObject():
            for alternative in action.alternatives:
                option = alternative.position
                frame = records.get(option.frame_id)
                match frame:
                    case Frame():
                        if option.frame_id not in inquiry.frame_ids:
                            failures.append(
                                "action alternative frame is outside the selected inquiry"
                            )
                        if option.position_key not in {item.key for item in frame.positions}:
                            failures.append("action alternative refers to an unknown position")
                    case Record() | None:
                        failures.append("action alternative frame is missing or has the wrong kind")
                    case _:
                        assert_never(frame)
        case Record() | None:
            failures.append("action inquiry is missing or has the wrong kind")
        case _:
            assert_never(inquiry)
    failures.extend(
        "action context requires an existing saved record"
        for identity in action.context_ids
        if identity not in records
    )
    return tuple(failures)


def _review_failures(
    review: InquiryActionReview, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    action = records.get(review.action_id)
    match action:
        case InquiryAction():
            if review.reviewed_at < action.authored_at:
                return ("action review cannot predate its action",)
            return ()
        case Record() | None:
            return ("review action is missing or has the wrong kind",)
        case _:
            assert_never(action)


def _outcome_reviews(
    outcome: InquiryActionOutcome, records: Mapping[Hash, Record]
) -> tuple[tuple[InquiryActionReview, ...], tuple[str, ...]]:
    failures: list[str] = []
    reviews: list[InquiryActionReview] = []
    for identity in outcome.review_ids:
        review = records.get(identity)
        match review:
            case InquiryActionReview():
                reviews.append(review)
                if review.action_id != outcome.action_id:
                    failures.append("consulted review belongs to a different action")
                if outcome.recorded_at < review.reviewed_at:
                    failures.append("action outcome cannot predate a consulted review")
            case Record() | None:
                failures.append("consulted action review is missing or has the wrong kind")
            case _:
                assert_never(review)
    return tuple(reviews), tuple(failures)


def _outcome_evidence(
    outcome: InquiryActionOutcome, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    failures: list[str] = []
    for identity in outcome.evidence_ids:
        evidence = records.get(identity)
        match evidence:
            case Evidence():
                pass
            case Record() | None:
                failures.append("action outcome evidence is missing or has the wrong kind")
            case _:
                assert_never(evidence)
    return tuple(failures)


def _outcome_failures(
    outcome: InquiryActionOutcome, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    failures = list(outcome_lineage_failures(outcome, records))
    action = records.get(outcome.action_id)
    match action:
        case InquiryAction():
            alternatives = frozenset(
                (item.position.frame_id, item.position.position_key) for item in action.alternatives
            )
            if (
                not {
                    (item.position.frame_id, item.position.position_key)
                    for item in outcome.observations
                }
                <= alternatives
            ):
                failures.append("outcome observations must select the exact action alternatives")
            if outcome.recorded_at < action.authored_at:
                failures.append("action outcome cannot predate its action")
        case Record() | None:
            failures.append("outcome action is missing or has the wrong kind")
        case _:
            assert_never(action)
    reviews, review_failures = _outcome_reviews(outcome, records)
    failures.extend(review_failures)
    failures.extend(_outcome_evidence(outcome, records))
    if outcome.review_status_at_recording != action_review_status(reviews):
        failures.append("action outcome review snapshot differs from its exact consulted decisions")
    return tuple(failures)


def validate_action_references(record: Record, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    """Resolve new action records without source I/O or any publication side effects."""
    match record:
        case InquiryAction():
            failures = _action_failures(record, records)
        case InquiryActionReview():
            failures = _review_failures(record, records)
        case InquiryActionOutcome():
            failures = _outcome_failures(record, records)
        case Record():
            failures = ()
        case _:
            assert_never(record)
    return tuple(dict.fromkeys(failures))
