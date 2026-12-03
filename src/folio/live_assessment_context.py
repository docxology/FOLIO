"""Bounded authoring choices and assessment history for one inquiry pair."""

from collections.abc import Mapping
from datetime import datetime
from time import monotonic
from typing import Final

from pydantic import Field

from folio.assessment import Assessment, Claim, Evidence, Run
from folio.contracts import FolioError, Hash, Record
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import InquiryInspection
from folio.live_assessment import assessment_origin, assessment_reviewable, assessment_revisable
from folio.live_corpus import next_page_offset
from folio.ontology import Frame
from folio.report_eligibility import CitationEligibility
from folio.report_freshness import revision_states
from folio.report_models import Freshness
from folio.storage import Store

_PAGE_SIZE: Final = 24
_REPLAY_SECONDS: Final = 10.0


class AssessmentPassageChoice(Record):
    """A selected passage whose replay status has been observed."""

    id: Hash
    document_id: Hash | None
    start: int | None
    end: int | None
    citation_eligibility: CitationEligibility


class AssessmentFrameChoice(Record):
    """One retained frame selected by the inquiry."""

    id: Hash
    label: str
    rubric_version: str


class AssessmentPositionChoice(Record):
    """A position in the exact frame being assessed."""

    key: str
    label: str
    definition: str
    scope: str


class AssessmentCitation(Record):
    """An evidence link to its exact source and current citation eligibility."""

    id: Hash
    anchor_id: Hash | None
    relation: str
    citation_eligibility: CitationEligibility


class AssessmentHistoryEntry(Record):
    """One retained judgment and enough metadata to inspect or review it."""

    assessment_id: Hash
    assessment: Assessment
    assessor: str | None
    created_at: datetime | None
    citations: tuple[AssessmentCitation, ...]
    reviewable: bool
    revisable: bool
    claim: Claim | None
    authored_inquiry_id: Hash | None


class LiveAssessmentContext(Record):
    """Exact inquiry choices and a bounded page of assessments for a chosen pair."""

    inquiry_id: Hash
    passages: tuple[AssessmentPassageChoice, ...]
    frames: tuple[AssessmentFrameChoice, ...]
    positions: tuple[AssessmentPositionChoice, ...] = ()
    current: tuple[AssessmentHistoryEntry, ...] = ()
    historical: tuple[AssessmentHistoryEntry, ...] = ()
    ambiguous: tuple[AssessmentHistoryEntry, ...] = ()
    offset: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    next_offset: int | None = None


def _choices(inspection: InquiryInspection) -> LiveAssessmentContext:
    return LiveAssessmentContext(
        inquiry_id=inspection.inquiry_id,
        passages=tuple(
            AssessmentPassageChoice(
                id=item.anchor_id,
                document_id=item.anchor.document_id if item.anchor else None,
                start=item.anchor.start if item.anchor else None,
                end=item.anchor.end if item.anchor else None,
                citation_eligibility=item.citation_eligibility,
            )
            for item in inspection.anchors
        ),
        frames=tuple(
            AssessmentFrameChoice(
                id=item.frame_id,
                label=f"{item.frame.key} · v{item.frame.version}",
                rubric_version=item.frame.rubric_version,
            )
            for item in inspection.frames
            if item.available and item.frame is not None
        ),
    )


def _citations(
    assessment: Assessment,
    records: Mapping[Hash, Record],
    eligibility: Mapping[Hash, CitationEligibility],
) -> tuple[AssessmentCitation, ...]:
    citations: list[AssessmentCitation] = []
    for identity in dict.fromkeys(
        evidence_id for item in assessment.observations for evidence_id in item.evidence_ids
    ):
        evidence = records.get(identity)
        if isinstance(evidence, Evidence):
            citations.append(
                AssessmentCitation(
                    id=identity,
                    anchor_id=evidence.anchor_id,
                    relation=evidence.relation,
                    citation_eligibility=eligibility.get(identity, "unavailable"),
                )
            )
    return tuple(citations)


def _pair_history(
    inspection: InquiryInspection,
    anchor_id: Hash,
    frame_id: Hash,
    offset: int,
) -> tuple[dict[Freshness, list[AssessmentHistoryEntry]], int]:
    retained = {entry.id: entry for entry in inspection.records}
    records = {identity: entry.record for identity, entry in retained.items()}
    freshness = revision_states(records)
    eligibility: dict[Hash, CitationEligibility] = {
        item.id: item.eligibility.state if item.eligibility else "unchecked"
        for item in inspection.records
    }
    candidates = [
        (identity, item)
        for identity, item in records.items()
        if isinstance(item, Assessment)
        and item.anchor_id == anchor_id
        and item.frame_id == frame_id
    ]
    run_dates = {
        identity: item.created_at for identity, item in records.items() if isinstance(item, Run)
    }
    candidates.sort(
        key=lambda row: (
            freshness[row[0]] == "current",
            run_dates[row[1].run_id].timestamp() if row[1].run_id in run_dates else float("-inf"),
            row[0],
        ),
        reverse=True,
    )
    pages: dict[Freshness, list[AssessmentHistoryEntry]] = {
        "current": [],
        "stale": [],
        "ambiguous": [],
    }
    for identity, assessment in candidates[offset : offset + _PAGE_SIZE]:
        state = freshness[identity]
        run = records.get(assessment.run_id)
        claim = records.get(assessment.claim_id) if assessment.claim_id is not None else None
        eligible = state == "current" and eligibility[identity] == "verified"
        pages[state].append(
            AssessmentHistoryEntry(
                assessment_id=identity,
                assessment=assessment,
                assessor=run.assessor if isinstance(run, Run) else None,
                created_at=run.created_at if isinstance(run, Run) else None,
                citations=_citations(assessment, records, eligibility),
                reviewable=(
                    eligible
                    and assessment_reviewable(
                        identity, assessment, inspection.inquiry, records, states=freshness
                    )
                ),
                revisable=(
                    eligible
                    and assessment_revisable(
                        identity, assessment, inspection.inquiry, records, states=freshness
                    )
                ),
                claim=claim if isinstance(claim, Claim) else None,
                authored_inquiry_id=assessment_origin(run) if isinstance(run, Run) else None,
            )
        )
    return pages, len(candidates)


def assessment_context(
    store: Store,
    inquiry_id: Hash,
    *,
    anchor_id: Hash | None = None,
    frame_id: Hash | None = None,
    offset: int = 0,
) -> LiveAssessmentContext:
    """Resolve one bounded page against the existing inquiry inspection authority."""
    inspection = inspect_inquiry(store, inquiry_id, deadline=monotonic() + _REPLAY_SECONDS)
    choices = _choices(inspection)
    if anchor_id is None and frame_id is None and not offset:
        return choices
    if (
        anchor_id is None
        or frame_id is None
        or anchor_id not in inspection.inquiry.anchor_ids
        or frame_id not in inspection.inquiry.frame_ids
    ):
        message = "Select a passage and frame belonging to this inquiry"
        raise FolioError(message)
    frame = next((item.frame for item in inspection.frames if item.frame_id == frame_id), None)
    if not isinstance(frame, Frame):
        message = "The selected frame is unavailable"
        raise FolioError(message)
    pages, total = _pair_history(inspection, anchor_id, frame_id, offset)
    return LiveAssessmentContext(
        inquiry_id=inquiry_id,
        passages=choices.passages,
        frames=choices.frames,
        positions=tuple(
            AssessmentPositionChoice(
                key=p.key, label=p.label, definition=p.definition, scope=p.scope
            )
            for p in frame.positions
        ),
        current=tuple(pages["current"]),
        historical=tuple(pages["stale"]),
        ambiguous=tuple(pages["ambiguous"]),
        offset=offset,
        total=total,
        next_offset=next_page_offset(offset, _PAGE_SIZE, total),
    )
