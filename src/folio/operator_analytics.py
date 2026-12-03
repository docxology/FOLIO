"""Deterministic operator analytics over a bounded inquiry inspection."""

from collections import Counter

from folio.action_models import InquiryAction, InquiryActionOutcome
from folio.agenda_models import AgendaItem
from folio.contracts import FolioError, Hash, record_id
from folio.inquiry_agenda import build_agenda, inquiry_action_statuses
from folio.inquiry_report_models import (
    CellStatus,
    InquiryCell,
    InquiryFrame,
    InquiryInspection,
    SourceGap,
    Span,
)
from folio.operator_models import (
    OperatorAction,
    OperatorAnalytics,
    OperatorBurden,
    OperatorCell,
    OperatorDocument,
    OperatorFrame,
    OperatorGap,
    OperatorPassage,
    OperatorPosition,
    OperatorPositionLabel,
    OperatorQueueItem,
    OperatorStateCount,
)


def _frame(item: InquiryFrame, ordinal: int) -> OperatorFrame:
    frame = item.frame
    return OperatorFrame(
        id=item.frame_id,
        label=f"{frame.key} · v{frame.version}" if frame else f"Frame {ordinal}",
        available=item.available,
        positions=tuple(
            OperatorPositionLabel(key=position.key, label=position.label)
            for position in frame.positions
        )
        if frame
        else (),
    )


def _cell(item: InquiryCell) -> OperatorCell:
    freshness = Counter(row.freshness for row in item.assessments)
    scope = next(
        (entry for entry in item.scopes if entry.assessment_id == item.current_assessment_id),
        None,
    )
    return OperatorCell(
        anchor_id=item.anchor_id,
        document_id=item.document_id,
        frame_id=item.frame_id,
        position_key=item.position_key,
        status=item.status,
        citation_eligibility=item.citation_eligibility,
        current_judgments=freshness["current"],
        historical_judgments=freshness["stale"],
        ambiguous_judgments=freshness["ambiguous"],
        projection=scope.projection if scope else None,
        origin_inquiry_id=scope.origin_inquiry_id if scope else None,
        outside_witness_ids=scope.evidence_outside_selection if scope else (),
        witness_for=item.witness_for,
        passage_status=item.passage_status,
    )


def _positions(cells: tuple[OperatorCell, ...]) -> tuple[OperatorPosition, ...]:
    groups: dict[tuple[Hash | None, Hash, str], list[OperatorCell]] = {}
    for cell in cells:
        groups.setdefault((cell.document_id, cell.frame_id, cell.position_key), []).append(cell)
    return tuple(
        OperatorPosition(
            document_id=document_id,
            frame_id=frame_id,
            position_key=position_key,
            total_cells=len(group),
            verified_citations=sum(cell.citation_eligibility == "verified" for cell in group),
            states=tuple(
                OperatorStateCount(status=status, count=count)
                for status, count in sorted(
                    Counter[CellStatus](cell.status for cell in group).items()
                )
            ),
        )
        for (document_id, frame_id, position_key), group in groups.items()
    )


def _burden(spans: tuple[Span, ...]) -> OperatorBurden:
    intervals = codepoints = previous_end = 0
    for span in sorted(spans, key=lambda item: (item.start, item.end)):
        if span.end < span.start:
            message = "Operator interval bounds must be ordered"
            raise FolioError(message)
        if span.end == span.start:
            continue
        if intervals == 0 or span.start > previous_end:
            intervals += 1
        codepoints += max(0, span.end - max(span.start, previous_end))
        previous_end = max(previous_end, span.end)
    return OperatorBurden(intervals=intervals, codepoints=codepoints)


def _gap(item: SourceGap) -> OperatorGap:
    return OperatorGap(
        document_id=item.document_id,
        frame_id=item.frame_id,
        position_key=item.position_key,
        source_available=item.source_available,
        outside_selected=_burden(item.outside_selected_anchors) if item.source_available else None,
        selected_unassessed=_burden(item.selected_unassessed) if item.source_available else None,
    )


def _queue_item(item: AgendaItem) -> OperatorQueueItem:
    burden = _burden(item.spans)
    return OperatorQueueItem(
        id=record_id(item),
        category=item.category,
        title=item.title,
        detail=item.detail,
        record_ids=item.record_ids,
        document_id=item.document_id,
        frame_id=item.frame_id,
        position_key=item.position_key,
        spans=item.spans,
        intervals=burden.intervals,
        codepoints=burden.codepoints,
    )


def _actions(inspection: InquiryInspection) -> tuple[OperatorAction, ...]:
    statuses = inquiry_action_statuses(inspection)
    outcomes: Counter[Hash] = Counter()
    verified: Counter[Hash] = Counter()
    for item in inspection.records:
        if isinstance(item.record, InquiryActionOutcome):
            outcomes[item.record.action_id] += 1
            if item.eligibility and item.eligibility.state == "verified":
                verified[item.record.action_id] += 1
    return tuple(
        OperatorAction(
            id=item.id,
            status=statuses[item.id],
            citation_eligibility=item.eligibility.state if item.eligibility else "unchecked",
            outcome_count=outcomes[item.id],
            verified_outcome_count=verified[item.id],
        )
        for item in inspection.records
        if isinstance(item.record, InquiryAction)
        and item.record.inquiry_id == inspection.inquiry_id
    )


def build_operator_analytics(inspection: InquiryInspection) -> OperatorAnalytics:
    """Project actual cells, source gaps and administrative work without ranking evidence."""
    cells = tuple(_cell(item) for item in inspection.cells)
    return OperatorAnalytics(
        inquiry_id=inspection.inquiry_id,
        frames=tuple(_frame(item, ordinal) for ordinal, item in enumerate(inspection.frames, 1)),
        documents=tuple(
            OperatorDocument(
                id=item.document_id,
                label=f"Document {ordinal}",
                available=item.available,
                citation_eligibility=item.citation_eligibility,
                text_codepoints=item.text_length,
            )
            for ordinal, item in enumerate(inspection.documents, 1)
        ),
        passages=tuple(
            OperatorPassage(
                id=item.anchor_id,
                document_id=item.anchor.document_id if item.anchor else None,
                available=item.available,
                citation_eligibility=item.citation_eligibility,
            )
            for item in inspection.anchors
        ),
        cells=cells,
        positions=_positions(cells),
        gaps=tuple(_gap(item) for item in inspection.source_gaps),
        queue=tuple(_queue_item(item) for item in build_agenda(inspection).items),
        actions=_actions(inspection),
    )
