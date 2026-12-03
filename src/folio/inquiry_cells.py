"""Explicit inquiry cells using only the shared report's freshness judgments."""

from collections.abc import Mapping
from typing import assert_never

from folio.assessment import Assessment
from folio.contracts import Hash, Record
from folio.inquiry_report_models import (
    AssessmentScope,
    CellStatus,
    InquiryCell,
    InquiryInspection,
    PassageStatus,
)
from folio.report_models import ReportCell
from folio.report_resolution import resolve_position


def _current_status(first: ReportCell) -> CellStatus:
    match first.applicability:
        case "undetermined":
            return "undetermined"
        case "not_applicable":
            return "not_applicable"
        case "applicable":
            return first.state
        case _:
            assert_never(first.applicability)


def _status(history: tuple[ReportCell, ...]) -> tuple[CellStatus, Hash | None]:
    if not history:
        return "no_assessment", None
    resolution = resolve_position(history)
    if resolution.ambiguous:
        return "ambiguous", None
    if resolution.current:
        first = resolution.current[0]
        return _current_status(first), first.assessment_id
    if any(cell.citation_eligibility == "mismatch" for cell in history):
        return "mismatch", None
    if any(cell.citation_eligibility == "unavailable" for cell in history):
        return "unavailable", None
    return "historical_only", None


def _scopes(
    history: tuple[ReportCell, ...],
    inspection: InquiryInspection,
    origins: Mapping[Hash, Hash | None],
) -> tuple[AssessmentScope, ...]:
    selected = set(inspection.inquiry.anchor_ids)
    scopes: list[AssessmentScope] = []
    for cell in history:
        origin = origins.get(cell.assessment_id)
        witnesses = tuple(
            dict.fromkeys(item.anchor_id for item in cell.evidence if item.anchor_id is not None)
        )
        scopes.append(
            AssessmentScope(
                assessment_id=cell.assessment_id,
                origin_inquiry_id=origin,
                projection="origin_unknown"
                if origin is None
                else "authored_here"
                if origin == inspection.inquiry_id
                else "projected",
                evidence_anchor_ids=witnesses,
                evidence_outside_selection=tuple(
                    identity for identity in witnesses if identity not in selected
                ),
            )
        )
    return tuple(scopes)


def inquiry_cells(
    inspection: InquiryInspection, origins: Mapping[Hash, Hash | None] | None = None
) -> tuple[InquiryCell, ...]:
    """Enumerate selected membership, including pairs with no retained assessment.

    ``origins`` maps an assessment to the inquiry its run recorded at authoring. A missing
    entry is reported as an unknown origin and never as authorship by the viewed inquiry.
    """
    origins = origins or {}
    histories: dict[tuple[Hash, Hash, str], list[ReportCell]] = {}
    for cell in inspection.report.cells:
        histories.setdefault((cell.anchor_id, cell.frame_id, cell.position_key), []).append(cell)
    assessments: dict[tuple[Hash, Hash], list[Hash]] = {}
    for entry in inspection.records:
        match entry.record:
            case Assessment() as item:
                assessments.setdefault((item.anchor_id, item.frame_id), []).append(entry.id)
            case Record():
                pass
            case _:
                assert_never(entry.record)
    results: list[InquiryCell] = []
    for selected in inspection.anchors:
        anchor = selected.anchor
        for selected_frame in inspection.frames:
            frame = selected_frame.frame
            if frame is None:
                continue
            for position in frame.positions:
                history = tuple(
                    histories.get((selected.anchor_id, selected_frame.frame_id, position.key), ())
                )
                ids = tuple(assessments.get((selected.anchor_id, selected_frame.frame_id), ()))
                status, current = _status(history)
                reasons = tuple(
                    dict.fromkeys(
                        reason
                        for cell in history
                        for reason in (*cell.freshness_reasons, *cell.citation_reasons)
                    )
                )
                if anchor is None or (ids and not history):
                    status, current = "unavailable", None
                    reasons = (*reasons, "assessment or selected anchor references unavailable")
                results.append(
                    InquiryCell(
                        anchor_id=selected.anchor_id,
                        document_id=anchor.document_id if anchor else None,
                        frame_id=selected_frame.frame_id,
                        position_key=position.key,
                        status=status,
                        source_available=selected.available,
                        citation_eligibility=selected.citation_eligibility,
                        assessments=history,
                        assessment_ids=ids,
                        current_assessment_id=current,
                        scopes=_scopes(history, inspection, origins),
                        reasons=reasons,
                    )
                )
    return _mark_witnesses(results)


def observation_evidence_anchors(cell: InquiryCell) -> tuple[Hash, ...]:
    """Return exact non-challenging citations for the current observed judgment."""
    if cell.status != "observed":
        return ()
    return tuple(
        dict.fromkeys(
            item.anchor_id
            for row in cell.assessments
            if row.assessment_id == cell.current_assessment_id
            for item in row.evidence
            if item.anchor_id is not None and item.relation != "challenge"
        )
    )


def _passage_status(cell: InquiryCell, *, carried: bool, witness_only: bool) -> PassageStatus:
    if carried and cell.source_available and cell.status not in {"ambiguous", "conflicting"}:
        return "conflicting" if cell.status == "not_observed" else "observed"
    if witness_only:
        return "via_witness"
    return cell.status


def _mark_witnesses(cells: list[InquiryCell]) -> tuple[InquiryCell, ...]:
    """Name each witness passage's targets and give every cell its per-passage status."""
    targets: dict[tuple[Hash, Hash, str], list[Hash]] = {}
    carried: set[tuple[Hash, Hash, str]] = set()
    witness_only: set[tuple[Hash, Hash, str]] = set()
    for cell in cells:
        for scope in cell.scopes:
            if scope.assessment_id != cell.current_assessment_id:
                continue
            for witness in scope.evidence_anchor_ids:
                if witness != cell.anchor_id:
                    targets.setdefault((witness, cell.frame_id, cell.position_key), []).append(
                        cell.anchor_id
                    )
        citations = observation_evidence_anchors(cell)
        if citations and cell.anchor_id not in citations:
            witness_only.add((cell.anchor_id, cell.frame_id, cell.position_key))
        carried.update(
            (witness, cell.frame_id, cell.position_key)
            for witness in citations
            if witness != cell.anchor_id
        )
    return tuple(
        cell.model_copy(
            update={
                "witness_for": tuple(
                    targets.get((cell.anchor_id, cell.frame_id, cell.position_key), ())
                ),
                "passage_status": _passage_status(
                    cell,
                    carried=(cell.anchor_id, cell.frame_id, cell.position_key) in carried,
                    witness_only=(cell.anchor_id, cell.frame_id, cell.position_key) in witness_only,
                ),
            }
        )
        for cell in cells
    )
