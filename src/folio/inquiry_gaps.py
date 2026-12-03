"""Interval unions keep selected unknowns separate from unselected source text."""

from folio.contracts import FolioError, Hash
from folio.inquiry_report_models import InquiryInspection, SourceGap, Span


def _union(spans: tuple[Span, ...]) -> tuple[Span, ...]:
    merged: list[Span] = []
    for span in sorted(spans, key=lambda item: (item.start, item.end)):
        if merged and span.start <= merged[-1].end:
            previous = merged[-1]
            merged[-1] = Span(start=previous.start, end=max(previous.end, span.end))
        elif span.end > span.start:
            merged.append(span)
    return tuple(merged)


def _difference(spans: tuple[Span, ...], covered: tuple[Span, ...]) -> tuple[Span, ...]:
    """Subtract ordered disjoint interval unions with one forward coverage cursor."""
    result: list[Span] = []
    index = 0
    for span in spans:
        cursor = span.start
        while index < len(covered) and covered[index].end <= cursor:
            index += 1
        while index < len(covered) and covered[index].start < span.end:
            item = covered[index]
            if item.start > cursor:
                result.append(Span(start=cursor, end=item.start))
            cursor = item.end
            if cursor >= span.end:
                break
            index += 1
        if cursor < span.end:
            result.append(Span(start=cursor, end=span.end))
    return tuple(result)


def source_gaps(inspection: InquiryInspection) -> tuple[SourceGap, ...]:
    """Show every extracted document-position gap without implying absent content."""
    assessed_by_position: dict[tuple[Hash, str], set[Hash]] = {}
    for cell in inspection.cells:
        if cell.status in {"observed", "not_observed", "conflicting"}:
            assessed_by_position.setdefault((cell.frame_id, cell.position_key), set()).add(
                cell.anchor_id
            )
    anchors_by_document: dict[Hash, dict[Hash, Span]] = {}
    for selected_anchor in inspection.anchors:
        anchor = selected_anchor.anchor
        if selected_anchor.available and anchor is not None:
            spans = anchors_by_document.setdefault(anchor.document_id, {})
            spans[selected_anchor.anchor_id] = Span(start=anchor.start, end=anchor.end)
    results: list[SourceGap] = []
    span_count = 0
    for document in inspection.documents:
        anchors = anchors_by_document.get(document.document_id, {})
        selected = _union(tuple(anchors.values()))
        full = (Span(start=0, end=document.text_length),) if document.text_length else ()
        outside = _difference(full, selected)
        for selected_frame in inspection.frames:
            frame = selected_frame.frame
            if frame is None:
                continue
            for position in frame.positions:
                assessed = assessed_by_position.get((selected_frame.frame_id, position.key), ())
                covered = _union(
                    tuple(span for identity, span in anchors.items() if identity in assessed)
                )
                unassessed = _difference(selected, covered)
                span_count += len(outside) + len(unassessed)
                if span_count > inspection.limits.gap_spans:
                    message = "inquiry gap intervals exceed the inspection output limit"
                    raise FolioError(message)
                results.append(
                    SourceGap(
                        document_id=document.document_id,
                        frame_id=selected_frame.frame_id,
                        position_key=position.key,
                        source_available=document.available,
                        outside_selected_anchors=outside,
                        selected_unassessed=unassessed,
                        reasons=document.reasons,
                    )
                )
    return tuple(results)
