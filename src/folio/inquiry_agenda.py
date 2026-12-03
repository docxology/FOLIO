"""Project existing inquiry diagnostics into an administrative work inventory."""

from collections import defaultdict
from collections.abc import Mapping
from typing import TYPE_CHECKING

from folio.action_models import (
    ActionStatus,
    InquiryAction,
    InquiryActionOutcome,
    InquiryActionReview,
)
from folio.action_status import observed_action_review_status
from folio.agenda_models import AgendaItem, InquiryAgenda
from folio.contracts import Hash
from folio.inquiry_report_models import InquiryInspection

if TYPE_CHECKING:
    from folio.report_eligibility import RecordEligibility


def _source_items(inspection: InquiryInspection) -> tuple[AgendaItem, ...]:
    items = [
        AgendaItem(
            category="source_problem",
            title="Inspect unavailable source",
            detail="; ".join(document.reasons),
            record_ids=(document.document_id,),
            document_id=document.document_id,
        )
        for document in inspection.documents
        if not document.available
    ]
    items.extend(
        AgendaItem(
            category="source_problem",
            title="Inspect selected passage integrity",
            detail="; ".join(anchor.reasons),
            record_ids=(anchor.anchor_id,),
            document_id=anchor.anchor.document_id if anchor.anchor is not None else None,
        )
        for anchor in inspection.anchors
        if not anchor.available
    )
    return tuple(items)


def _judgment_items(inspection: InquiryInspection) -> tuple[AgendaItem, ...]:
    return tuple(
        AgendaItem(
            category="ambiguous_judgment",
            title="Review unresolved passage judgments",
            detail="; ".join((cell.status.replace("_", " "), *cell.reasons)),
            record_ids=(cell.anchor_id, *cell.assessment_ids),
            document_id=cell.document_id,
            frame_id=cell.frame_id,
            position_key=cell.position_key,
        )
        for cell in inspection.cells
        if cell.status in {"ambiguous", "conflicting", "undetermined"}
    )


def _gap_items(inspection: InquiryInspection) -> tuple[AgendaItem, ...]:
    items: list[AgendaItem] = []
    for gap in inspection.source_gaps:
        if gap.selected_unassessed:
            items.append(
                AgendaItem(
                    category="selected_unassessed",
                    title="Review selected text without a current assessment",
                    detail=(
                        "The selected passage intervals lack current coverage for this position."
                    ),
                    record_ids=(gap.document_id, gap.frame_id),
                    document_id=gap.document_id,
                    frame_id=gap.frame_id,
                    position_key=gap.position_key,
                    spans=gap.selected_unassessed,
                )
            )
        if gap.outside_selected_anchors:
            items.append(
                AgendaItem(
                    category="unselected_text",
                    title="Inspect text outside verified selected passages",
                    detail=("These exact source intervals are outside verified selected passages."),
                    record_ids=(gap.document_id, gap.frame_id),
                    document_id=gap.document_id,
                    frame_id=gap.frame_id,
                    position_key=gap.position_key,
                    spans=gap.outside_selected_anchors,
                )
            )
    return tuple(items)


def inquiry_action_statuses(inspection: InquiryInspection) -> Mapping[Hash, ActionStatus]:
    """Project the same verified review authority for the agenda and offline ledger."""
    reviews: defaultdict[Hash, list[tuple[InquiryActionReview, RecordEligibility | None]]]
    reviews = defaultdict(list)
    for item in inspection.records:
        if isinstance(item.record, InquiryActionReview):
            reviews[item.record.action_id].append((item.record, item.eligibility))
    return {
        item.id: observed_action_review_status(reviews.get(item.id, ()))
        for item in inspection.records
        if isinstance(item.record, InquiryAction)
    }


def _action_items(inspection: InquiryInspection) -> tuple[AgendaItem, ...]:
    statuses = inquiry_action_statuses(inspection)
    action_ids = tuple(
        item.id
        for item in inspection.records
        if isinstance(item.record, InquiryAction)
        and item.record.inquiry_id == inspection.inquiry_id
    )
    selected_actions = frozenset(action_ids)
    items: list[AgendaItem] = []
    for identity in action_ids:
        status = statuses[identity]
        if status in {"unreviewed", "conflicting"}:
            items.append(
                AgendaItem(
                    category="action_review",
                    title="Review inquiry action decisions",
                    detail=f"The action's retained decision status is {status}.",
                    record_ids=(identity,),
                )
            )
    for item in inspection.records:
        outcome = item.record
        if (
            not isinstance(outcome, InquiryActionOutcome)
            or outcome.action_id not in selected_actions
        ):
            continue
        state = item.eligibility.state if item.eligibility is not None else "unchecked"
        detail = (
            f"{outcome.summary} Consulted-review status at recording: "
            f"{outcome.review_status_at_recording}."
        )
        if state != "verified":
            detail += (
                f" Outcome eligibility: {state}. The retained consultation is historical only."
            )
        items.append(
            AgendaItem(
                category="outcome_history",
                title="Inspect recorded action outcome",
                detail=detail,
                record_ids=(item.id, outcome.action_id),
            )
        )
    return tuple(items)


def build_agenda(inspection: InquiryInspection) -> InquiryAgenda:
    """List existing source, coverage, judgment, and action work without proposing experiments."""
    return InquiryAgenda(
        inquiry_id=inspection.inquiry_id,
        items=(
            *_source_items(inspection),
            *_judgment_items(inspection),
            *_gap_items(inspection),
            *_action_items(inspection),
        ),
    )
