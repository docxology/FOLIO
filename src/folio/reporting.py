"""Source-preserving reports with explicit revision and dependency freshness."""

from collections.abc import Mapping
from typing import assert_never

from folio.assessment import Assessment, Evidence, Observation, Policy
from folio.assessment_refs import validate_references
from folio.contracts import Hash, Record, record_id
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame
from folio.report_eligibility import RecordEligibility
from folio.report_freshness import record_freshness, revision_states
from folio.report_models import Freshness, Report, ReportCell
from folio.report_policy import compare_policy, position_summaries
from folio.report_resolution import current_assessment_ids, resolve_cells
from folio.source import Anchor


def _cells(
    item: Assessment, records: Mapping[Hash, Record], states: Mapping[Hash, Freshness]
) -> tuple[ReportCell, ...]:
    sources = (records.get(item.anchor_id), records.get(item.frame_id))
    match sources:
        case Anchor() as anchor, Frame() as frame:
            identity = record_id(item)
            freshness, reasons = record_freshness(identity, records, states)
            observations = {value.position_key: value for value in item.observations}
            cells: list[ReportCell] = []
            for position in frame.positions:
                value = observations.get(position.key, Observation(position_key=position.key))
                evidence: list[Evidence] = []
                for evidence_id in value.evidence_ids:
                    material = records.get(evidence_id)
                    match material:
                        case Evidence() as material:
                            evidence.append(material)
                        case Record() | None:
                            pass
                        case _:
                            assert_never(material)
                cells.append(
                    ReportCell(
                        anchor_id=item.anchor_id,
                        document_id=anchor.document_id,
                        frame_id=item.frame_id,
                        assessment_id=identity,
                        position_key=position.key,
                        quote=anchor.exact,
                        state=value.state,
                        stance=value.stance,
                        engagement=value.engagement,
                        review=item.review,
                        applicability=item.applicability,
                        freshness=freshness,
                        freshness_reasons=reasons,
                        evidence=tuple(evidence),
                        expressed_uncertainty=value.expressed_uncertainty,
                        assessor_confidence=value.assessor_confidence,
                    )
                )
            return tuple(cells)
        case (Record() | None, Record() | None):
            return ()
        case _:
            assert_never(sources)


def build_report(
    records: Mapping[Hash, Record],
    *,
    eligibility: Mapping[Hash, RecordEligibility] | None = None,
    inquiry: InquiryObject | None = None,
) -> Report:
    """Build reports for retained records or the memberships of a selected inquiry."""
    # Revisions outside the selected memberships can still supersede a scoped input.
    states = revision_states(records)
    anchors: frozenset[Hash] = frozenset(inquiry.anchor_ids) if inquiry is not None else frozenset()
    selected_frames: frozenset[Hash] = (
        frozenset(inquiry.frame_ids) if inquiry is not None else frozenset()
    )
    assessments: list[Assessment] = []
    frames: list[Frame] = []
    policies: list[Policy] = []
    for identity in sorted(records):
        record = records[identity]
        match record:
            case Assessment() as assessment if inquiry is None or (
                assessment.anchor_id in anchors and assessment.frame_id in selected_frames
            ):
                assessments.append(assessment)
            case Frame() as frame if inquiry is None or identity in selected_frames:
                frames.append(frame)
            case Policy() as policy if inquiry is None or policy.frame_id in selected_frames:
                policies.append(policy)
            case Record():
                pass
            case _:
                assert_never(record)
    raw_cells = tuple(cell for item in assessments for cell in _cells(item, records, states))
    if eligibility is not None:
        unobserved = RecordEligibility(
            state="unavailable", reasons=("citation eligibility was not observed",)
        )
        raw_cells = tuple(
            cell.model_copy(
                update={
                    "citation_eligibility": observed.state,
                    "citation_reasons": observed.reasons,
                }
            )
            for cell in raw_cells
            for observed in (eligibility.get(cell.assessment_id, unobserved),)
        )
    cells = resolve_cells(raw_cells)
    by_frame: dict[Hash, list[ReportCell]] = {}
    for cell in cells:
        by_frame.setdefault(cell.frame_id, []).append(cell)
    grouped = {
        freshness: {cell.assessment_id for cell in cells if cell.freshness == freshness}
        for freshness in ("stale", "ambiguous")
    }
    issues = tuple(
        f"{record_id(item)}: {failure}"
        for item in assessments
        for failure in validate_references(item, records)
    )
    return Report(
        cells=cells,
        summaries=tuple(
            summary
            for frame in frames
            for summary in position_summaries(tuple(by_frame.get(record_id(frame), ())), frame)
        ),
        policies=tuple(compare_policy(policy, cells, records) for policy in policies),
        total_assessments=len(assessments),
        current_assessments=len(current_assessment_ids(cells)),
        historical_assessments=len(grouped["stale"]),
        ambiguous_assessments=len(grouped["ambiguous"]),
        issues=issues,
    )
