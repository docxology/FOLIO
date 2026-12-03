"""Bounded live workspace analytics over immutable retained record metadata."""

import hashlib
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from pydantic import AwareDatetime, Field

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.assessment import Assessment, Run
from folio.bounded_lru import BoundedLru
from folio.bounded_records import load_bounded_records
from folio.contracts import FolioError, Hash, Record
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.ontology import Frame
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.record_types import AnyRecord
from folio.source_models import Anchor, Document
from folio.storage import Store
from folio.workspace_cache import RECORD_SNAPSHOTS, projection_cache

WORKSPACE_DOCUMENT_PAGE: Final = 500
WORKSPACE_TIMELINE_PAGE: Final = 1000

type _TimeField = Literal[
    "created_at", "authored_at", "reviewed_at", "review.reviewed_at", "recorded_at"
]


class WorkspaceCount(Record):
    """One exact count in a named metadata category."""

    kind: str
    count: int = Field(gt=0)


class WorkspaceDocument(Record):
    """A retained source record and its directly attributable metadata counts."""

    document_id: Hash
    label: str
    anchor_count: int = Field(ge=0)
    assessment_count: int = Field(ge=0)
    inquiry_count: int = Field(ge=0)
    revision_of: Hash | None
    revision_of_retained: bool | None


class WorkspaceEvent(Record):
    """A retained timestamp, its meaning, and explicit context where attributable."""

    record_id: Hash
    kind: str
    occurred_at: AwareDatetime
    timestamp_field: _TimeField
    label: str
    document_id: Hash | None
    inquiry_id: Hash | None


class WorkspaceCorpus(Record):
    """A complete bounded record census and independent metadata pages."""

    kind: Literal["workspace_corpus"] = "workspace_corpus"
    interpretation: Literal["retained_record_metadata"] = "retained_record_metadata"
    citation_eligibility: Literal["unchecked"] = "unchecked"
    workspace_sha256: Hash
    record_count: int = Field(ge=0)
    document_count: int = Field(ge=0)
    anchor_count: int = Field(ge=0)
    assessment_count: int = Field(ge=0)
    inquiry_count: int = Field(ge=0)
    frame_count: int = Field(ge=0)
    frame_position_count: int = Field(ge=0)
    document_revision_count: int = Field(ge=0)
    inquiry_revision_count: int = Field(ge=0)
    unattributed_anchor_count: int = Field(ge=0)
    unattributed_assessment_count: int = Field(ge=0)
    missing_inquiry_document_links: int = Field(ge=0)
    record_counts: tuple[WorkspaceCount, ...]
    assessment_review_counts: tuple[WorkspaceCount, ...]
    observation_state_counts: tuple[WorkspaceCount, ...]
    documents: tuple[WorkspaceDocument, ...]
    documents_total: int = Field(ge=0)
    document_offset: int = Field(ge=0)
    next_document_offset: int | None
    timeline: tuple[WorkspaceEvent, ...]
    timeline_total: int = Field(ge=0)
    timeline_offset: int = Field(ge=0)
    next_timeline_offset: int | None
    timeline_earliest: AwareDatetime | None
    timeline_latest: AwareDatetime | None


def next_page_offset(offset: int, size: int, total: int) -> int | None:
    """Return the offset of the following bounded page, or ``None`` after the last page."""
    end = offset + size
    return end if end < total else None


def workspace_digest(identities: Iterable[Hash]) -> Hash:
    """Identify the set of canonical records shared by one workspace observation."""
    return hashlib.sha256("\n".join(sorted(identities)).encode("ascii")).hexdigest()


def _counts(kinds: Iterable[str]) -> tuple[WorkspaceCount, ...]:
    return tuple(
        WorkspaceCount(kind=kind, count=count) for kind, count in sorted(Counter(kinds).items())
    )


def _run_context(run: Run, records: Mapping[Hash, AnyRecord]) -> tuple[Hash | None, Hash | None]:
    documents: set[Hash] = set()
    inquiries: set[Hash] = set()
    for identity in run.input_ids:
        match records.get(identity):
            case Document():
                documents.add(identity)
            case Anchor() as anchor:
                documents.add(anchor.document_id)
            case InquiryObject():
                inquiries.add(identity)
            case _:
                continue
    return (
        next(iter(documents)) if len(documents) == 1 else None,
        next(iter(inquiries)) if len(inquiries) == 1 else None,
    )


def _action_inquiry(action_id: Hash, records: Mapping[Hash, AnyRecord]) -> Hash | None:
    action = records.get(action_id)
    return action.inquiry_id if isinstance(action, InquiryAction) else None


def _timeline_event(
    identity: Hash,
    record: AnyRecord,
    records: Mapping[Hash, AnyRecord],
    anchor_documents: Mapping[Hash, Hash],
) -> WorkspaceEvent | None:
    document_id: Hash | None = None
    inquiry_id: Hash | None = None
    field: _TimeField
    match record:
        case Run():
            at, field, label = record.created_at, "created_at", "Assessment run created"
            document_id, inquiry_id = _run_context(record, records)
        case Assessment() if record.review.reviewed_at is not None:
            at, field, label = (
                record.review.reviewed_at,
                "review.reviewed_at",
                "Assessment reviewed",
            )
            document_id = anchor_documents.get(record.anchor_id)
        case InquiryAction():
            at, field, label = record.authored_at, "authored_at", "Inquiry action proposed"
            inquiry_id = record.inquiry_id
        case InquiryActionReview():
            at, field, label = record.reviewed_at, "reviewed_at", "Inquiry action reviewed"
            inquiry_id = _action_inquiry(record.action_id, records)
        case InquiryActionOutcome():
            at, field, label = record.recorded_at, "recorded_at", "Inquiry outcome recorded"
            inquiry_id = _action_inquiry(record.action_id, records)
        case FrameOperation():
            at, field, label = record.authored_at, "authored_at", "Frame operation proposed"
        case FrameOperationReview():
            at, field, label = record.reviewed_at, "reviewed_at", "Frame operation reviewed"
        case ReanchorReview():
            at, field, label = record.reviewed_at, "reviewed_at", "Quotation relocation reviewed"
            proposal = records.get(record.proposal_id)
            if isinstance(proposal, ReanchorProposal):
                document_id = proposal.target_document_id
        case _:
            return None
    return WorkspaceEvent(
        record_id=identity,
        kind=record.kind,
        occurred_at=at,
        timestamp_field=field,
        label=label,
        document_id=document_id,
        inquiry_id=inquiry_id,
    )


def _timeline(
    records: Mapping[Hash, AnyRecord], anchor_documents: Mapping[Hash, Hash]
) -> list[WorkspaceEvent]:
    events = [
        event
        for identity, record in records.items()
        if (event := _timeline_event(identity, record, records, anchor_documents)) is not None
    ]
    return sorted(events, key=lambda item: (item.occurred_at, item.record_id), reverse=True)


def _source_rows(
    document_records: Mapping[Hash, Document],
    anchors: Counter[Hash],
    assessments: Counter[Hash],
    inquiries: Counter[Hash],
    offset: int,
) -> tuple[WorkspaceDocument, ...]:
    selected = tuple(sorted(document_records))[offset : offset + WORKSPACE_DOCUMENT_PAGE]
    return tuple(
        WorkspaceDocument(
            document_id=identity,
            label=f"Document {identity[:12]}",
            anchor_count=anchors[identity],
            assessment_count=assessments[identity],
            inquiry_count=inquiries[identity],
            revision_of=predecessor,
            revision_of_retained=None if predecessor is None else predecessor in document_records,
        )
        for identity in selected
        for predecessor in (document_records[identity].revision_of,)
    )


@dataclass(frozen=True, slots=True)
class _Census:
    """Offset-independent corpus facts derived from one exact record ID set."""

    digest: Hash
    totals: Mapping[str, int]
    record_counts: tuple[WorkspaceCount, ...]
    assessment_review_counts: tuple[WorkspaceCount, ...]
    observation_state_counts: tuple[WorkspaceCount, ...]
    document_records: Mapping[Hash, Document]
    anchors_by_document: Counter[Hash]
    assessments_by_document: Counter[Hash]
    memberships: Counter[Hash]
    events: tuple[WorkspaceEvent, ...]


_CENSUS: Final[BoundedLru[Hash, _Census]] = projection_cache()
_PAGES: Final[BoundedLru[tuple[Hash, int, int], WorkspaceCorpus]] = projection_cache()


def _census(records: Mapping[Hash, AnyRecord], digest: Hash) -> _Census:
    document_records = {
        identity: record for identity, record in records.items() if isinstance(record, Document)
    }
    anchor_documents = {
        identity: record.document_id
        for identity, record in records.items()
        if isinstance(record, Anchor)
    }
    inquiries = tuple(record for record in records.values() if isinstance(record, InquiryObject))
    assessments = tuple(record for record in records.values() if isinstance(record, Assessment))
    anchors_by_document = Counter(
        identity for identity in anchor_documents.values() if identity in document_records
    )
    assessments_by_document = Counter(
        identity
        for record in assessments
        if (identity := anchor_documents.get(record.anchor_id)) is not None
        and identity in document_records
    )
    memberships = Counter(identity for record in inquiries for identity in record.document_ids)
    totals = {
        "record_count": len(records),
        "document_count": len(document_records),
        "anchor_count": len(anchor_documents),
        "assessment_count": len(assessments),
        "inquiry_count": len(inquiries),
        "frame_count": sum(isinstance(record, Frame) for record in records.values()),
        "frame_position_count": sum(
            len(record.positions) for record in records.values() if isinstance(record, Frame)
        ),
        "document_revision_count": sum(
            item.revision_of is not None for item in document_records.values()
        ),
        "inquiry_revision_count": sum(record.revision_of is not None for record in inquiries),
        "unattributed_anchor_count": len(anchor_documents) - anchors_by_document.total(),
        "unattributed_assessment_count": len(assessments) - assessments_by_document.total(),
        "missing_inquiry_document_links": sum(
            count for identity, count in memberships.items() if identity not in document_records
        ),
    }
    return _Census(
        digest=digest,
        totals=MappingProxyType(totals),
        record_counts=_counts(record.kind for record in records.values()),
        assessment_review_counts=_counts(record.review.status for record in assessments),
        observation_state_counts=_counts(
            item.state for record in assessments for item in record.observations
        ),
        document_records=MappingProxyType(document_records),
        anchors_by_document=anchors_by_document,
        assessments_by_document=assessments_by_document,
        memberships=memberships,
        events=tuple(_timeline(records, anchor_documents)),
    )


def _page(census: _Census, document_offset: int, timeline_offset: int) -> WorkspaceCorpus:
    documents_total = census.totals["document_count"]
    events = census.events
    return WorkspaceCorpus(
        workspace_sha256=census.digest,
        record_count=census.totals["record_count"],
        document_count=documents_total,
        anchor_count=census.totals["anchor_count"],
        assessment_count=census.totals["assessment_count"],
        inquiry_count=census.totals["inquiry_count"],
        frame_count=census.totals["frame_count"],
        frame_position_count=census.totals["frame_position_count"],
        document_revision_count=census.totals["document_revision_count"],
        inquiry_revision_count=census.totals["inquiry_revision_count"],
        unattributed_anchor_count=census.totals["unattributed_anchor_count"],
        unattributed_assessment_count=census.totals["unattributed_assessment_count"],
        missing_inquiry_document_links=census.totals["missing_inquiry_document_links"],
        record_counts=census.record_counts,
        assessment_review_counts=census.assessment_review_counts,
        observation_state_counts=census.observation_state_counts,
        documents=_source_rows(
            census.document_records,
            census.anchors_by_document,
            census.assessments_by_document,
            census.memberships,
            document_offset,
        ),
        documents_total=documents_total,
        document_offset=document_offset,
        next_document_offset=next_page_offset(
            document_offset, WORKSPACE_DOCUMENT_PAGE, documents_total
        ),
        timeline=events[timeline_offset : timeline_offset + WORKSPACE_TIMELINE_PAGE],
        timeline_total=len(events),
        timeline_offset=timeline_offset,
        next_timeline_offset=next_page_offset(
            timeline_offset, WORKSPACE_TIMELINE_PAGE, len(events)
        ),
        timeline_earliest=events[-1].occurred_at if events else None,
        timeline_latest=events[0].occurred_at if events else None,
    )


def inspect_workspace(
    store: Store,
    *,
    document_offset: int = 0,
    timeline_offset: int = 0,
) -> WorkspaceCorpus:
    """Count the exact retained graph without reading or verifying any source blobs.

    Records revalidate per file; the immutable projection is reused for an identical
    content-addressed record ID set and page offsets.
    """
    maximum = INSPECTION_LIMITS.workspace_records
    if any(
        type(value) is not int or not 0 <= value <= maximum
        for value in (document_offset, timeline_offset)
    ):
        message = f"Workspace page offsets must be integers from 0 to {maximum}"
        raise FolioError(message)
    records = load_bounded_records(store, maximum, cache=RECORD_SNAPSHOTS)
    digest = workspace_digest(records)
    key = (digest, document_offset, timeline_offset)
    page = _PAGES.get(key)
    if page is not None:
        return page
    census = _CENSUS.get(digest)
    if census is None:
        census = _census(records, digest)
        _ = _CENSUS.put(digest, census, len(records) + 1)
    page = _page(census, document_offset, timeline_offset)
    _ = _PAGES.put(key, page, len(page.documents) + len(page.timeline) + 1)
    return page
