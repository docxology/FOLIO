"""Bounded assessment authoring, revision, and review in an exact inquiry."""

from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime
from functools import partial
from time import monotonic
from typing import Annotated, Final, Literal, Self

from pydantic import Field, model_validator

from folio.assessment import (
    Assessment,
    Claim,
    Confidence,
    Engagement,
    Evidence,
    Observation,
    Parameter,
    Review,
    Run,
    Stance,
    State,
)
from folio.contracts import FolioError, Hash, Record, record_id
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.inquiry_validation import validate_inquiry_references
from folio.live_authoring import MAX_AUTHORING_JSON_BYTES
from folio.live_search import LIVE_SOURCE_BUDGET
from folio.ontology import Frame
from folio.record_types import AnyRecord
from folio.records import RecordWriteLimits, put_prepared_records
from folio.report_freshness import revision_states
from folio.report_models import Freshness
from folio.source_models import Anchor
from folio.storage import Store, digest_filename

MAX_LIVE_OBSERVATIONS: Final = 100
MAX_LIVE_ROW_CITATIONS: Final = 20
MAX_LIVE_ASSESSMENT_CITATIONS: Final = 200
_ADAPTER: Final = "folio-live-assessment"
_ADAPTER_VERSION: Final = "1"
_REPLAY_SECONDS: Final = 10.0
_CITED_STATES: Final = frozenset({"observed", "conflicting"})

type _Actor = Annotated[str, Field(min_length=1, max_length=160, pattern=r"\S")]
type _Explanation = Annotated[str, Field(min_length=1, max_length=4000, pattern=r"\S")]


class LiveAssessmentConflictError(FolioError):
    """A competing revision prevents the requested assessment write."""


class LiveAssessmentCitation(Record):
    """A selected exact passage and its declared relation to the source claim."""

    anchor_id: Hash
    relation: Literal["support", "challenge", "mixed", "contextual"]


class LiveAssessmentClaim(Record):
    """Operator-declared attribution for the assessed quotation."""

    speaker: _Actor
    claim_type: Literal["empirical", "causal", "predictive", "normative", "definitional"]
    attribution: Literal["author", "quoted", "unknown"] = "unknown"


class LiveAssessmentObservation(Record):
    """One explicit rubric observation and its exact citations."""

    position_key: str = Field(min_length=1)
    state: State
    stance: Stance = "unspecified"
    engagement: Engagement = "unspecified"
    expressed_uncertainty: str | None = Field(default=None, max_length=1000)
    assessor_confidence: Confidence | None = None
    citations: tuple[LiveAssessmentCitation, ...] = Field(
        default=(), max_length=MAX_LIVE_ROW_CITATIONS
    )

    @model_validator(mode="after")
    def validate_citations(self) -> Self:
        """Require exact citations for observations that assert a substantive state."""
        if self.state in _CITED_STATES and not self.citations:
            message = "Observed and conflicting positions require at least one exact citation"
            raise FolioError(message)
        if len({item.anchor_id for item in self.citations}) != len(self.citations):
            message = "Cite each exact passage at most once per observation"
            raise FolioError(message)
        return self


class LiveAssessmentSpec(Record):
    """Complete input for a new attributed, unreviewed assessment."""

    inquiry_id: Hash
    anchor_id: Hash
    frame_id: Hash
    assessor: _Actor
    rationale: _Explanation
    applicability: Literal["applicable", "not_applicable", "undetermined"]
    observations: tuple[LiveAssessmentObservation, ...] = Field(
        min_length=1, max_length=MAX_LIVE_OBSERVATIONS
    )
    claim: LiveAssessmentClaim | None = None

    @model_validator(mode="after")
    def validate_evidence_budget(self) -> Self:
        """Bound exact evidence links and require attribution whenever they are present."""
        citations = sum(len(item.citations) for item in self.observations)
        if citations > MAX_LIVE_ASSESSMENT_CITATIONS:
            message = "The assessment exceeds its exact citation limit"
            raise FolioError(message)
        if citations and self.claim is None:
            message = "Cited observations require explicit claim attribution"
            raise FolioError(message)
        return self


class LiveAssessmentReview(Record):
    """An explicit operator decision on one immutable assessment head."""

    inquiry_id: Hash
    assessment_id: Hash
    reviewer: _Actor
    status: Literal["approved", "rejected", "changes_requested"]
    note: _Explanation


class LiveAssessmentRevision(LiveAssessmentSpec):
    """Replacement judgment linked to the assessment that requested changes."""

    assessment_id: Hash


class LiveAssessmentReceipt(Record):
    """The exact retained assessment after authoring, revising, or reviewing."""

    assessment_id: Hash
    assessment: Assessment


def _inquiry(inquiry_id: Hash, records: Mapping[Hash, Record]) -> InquiryObject:
    inquiry = records.get(inquiry_id)
    if not isinstance(inquiry, InquiryObject):
        message = "The exact inquiry is unavailable"
        raise FolioError(message)
    if errors := validate_inquiry_references(inquiry, records):
        raise FolioError("; ".join(errors))
    return inquiry


def _selected_anchor(
    anchor_id: Hash, inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> Anchor | None:
    anchor = records.get(anchor_id)
    if (
        isinstance(anchor, Anchor)
        and anchor_id in inquiry.anchor_ids
        and anchor.document_id in inquiry.document_ids
    ):
        return anchor
    return None


def _evidence(
    citation: LiveAssessmentCitation,
    claim_id: Hash | None,
    inquiry: InquiryObject,
    records: Mapping[Hash, Record],
) -> Evidence:
    anchor = _selected_anchor(citation.anchor_id, inquiry, records)
    if anchor is None or claim_id is None:
        message = "Citations must use exact passages selected in this inquiry"
        raise FolioError(message)
    return Evidence(
        claim_id=claim_id,
        document_id=anchor.document_id,
        anchor_id=citation.anchor_id,
        locator=f"Unicode codepoints [{anchor.start}, {anchor.end})",
        relation=citation.relation,
        access="available",
        verification="verified",
    )


def _observations(
    spec: LiveAssessmentSpec,
    claim_id: Hash | None,
    inquiry: InquiryObject,
    records: Mapping[Hash, Record],
) -> tuple[tuple[Observation, ...], tuple[Evidence, ...]]:
    evidence: dict[Hash, Evidence] = {}
    observations: list[Observation] = []
    for item in spec.observations:
        ids: list[Hash] = []
        for citation in item.citations:
            entry = _evidence(citation, claim_id, inquiry, records)
            identity = record_id(entry)
            evidence[identity] = entry
            ids.append(identity)
        observations.append(
            Observation(
                position_key=item.position_key,
                state=item.state,
                stance=item.stance,
                engagement=item.engagement,
                expressed_uncertainty=item.expressed_uncertainty,
                assessor_confidence=item.assessor_confidence,
                evidence_ids=tuple(ids),
            )
        )
    return tuple(observations), tuple(evidence.values())


def _original_run(run: Run, records: Mapping[Hash, AnyRecord]) -> Run:
    """Recover a prior attempt's timestamp, including an already published prefix."""
    matching = tuple(
        item
        for item in records.values()
        if isinstance(item, Run)
        and item.parameters == run.parameters
        and item == run.model_copy(update={"created_at": item.created_at})
    )
    if len(matching) > 1:
        message = "The assessment request matches competing retained runs"
        raise FolioError(message)
    return matching[0] if matching else run


def _assessment_records(
    spec: LiveAssessmentSpec, inquiry: InquiryObject, records: Mapping[Hash, AnyRecord]
) -> tuple[AnyRecord, ...]:
    frame = records.get(spec.frame_id)
    if spec.frame_id not in inquiry.frame_ids or not isinstance(frame, Frame):
        message = "Select an exact frame declared in this inquiry"
        raise FolioError(message)
    if _selected_anchor(spec.anchor_id, inquiry, records) is None:
        message = "Select an exact target passage declared in this inquiry"
        raise FolioError(message)
    claim = (
        Claim(
            anchor_id=spec.anchor_id,
            speaker=spec.claim.speaker,
            claim_type=spec.claim.claim_type,
            attribution=spec.claim.attribution,
        )
        if spec.claim is not None
        else None
    )
    claim_id = record_id(claim) if claim is not None else None
    observations, evidence = _observations(spec, claim_id, inquiry, records)
    claims = (claim,) if claim is not None else ()
    inputs = {spec.anchor_id, spec.frame_id, *(record_id(item) for item in (*claims, *evidence))}
    run = _original_run(
        Run(
            created_at=datetime.now(UTC),
            assessor=spec.assessor,
            adapter=_ADAPTER,
            adapter_version=_ADAPTER_VERSION,
            parameters=(
                Parameter(key="inquiry_id", value=spec.inquiry_id),
                Parameter(key="request_sha256", value=record_id(spec)),
            ),
            input_ids=tuple(sorted(inputs)),
        ),
        records,
    )
    assessment = Assessment(
        anchor_id=spec.anchor_id,
        claim_id=claim_id,
        frame_id=spec.frame_id,
        rubric_version=frame.rubric_version,
        run_id=record_id(run),
        applicability=spec.applicability,
        observations=observations,
        rationale=spec.rationale,
        revision_of=spec.assessment_id if isinstance(spec, LiveAssessmentRevision) else None,
    )
    return (*claims, *evidence, run, assessment)


def _draft_records(
    spec: LiveAssessmentSpec, records: Mapping[Hash, AnyRecord]
) -> tuple[AnyRecord, ...]:
    return _assessment_records(spec, _inquiry(spec.inquiry_id, records), records)


def _eligible_run(
    assessment: Assessment, inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> Run | None:
    run = records.get(assessment.run_id)
    if not (
        assessment.frame_id in inquiry.frame_ids
        and isinstance(records.get(assessment.frame_id), Frame)
        and _selected_anchor(assessment.anchor_id, inquiry, records) is not None
        and isinstance(run, Run)
    ):
        return None
    for observation in assessment.observations:
        if observation.state in _CITED_STATES and not observation.evidence_ids:
            return None
        for identity in observation.evidence_ids:
            item = records.get(identity)
            if not (
                isinstance(item, Evidence)
                and item.access == "available"
                and item.verification == "verified"
                and item.anchor_id is not None
                and _selected_anchor(item.anchor_id, inquiry, records) is not None
            ):
                return None
    return run


def assessment_origin(run: Run) -> Hash | None:
    """Read the exact inquiry retained by a recognized dashboard run."""
    if run.adapter == _ADAPTER:
        for item in run.parameters:
            if item.key == "inquiry_id" and isinstance(item.value, str):
                with suppress(FolioError):
                    return digest_filename(item.value)
    return None


def _review_scope(
    assessment: Assessment, inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> bool:
    if assessment.review.status != "unreviewed":
        return False
    run = _eligible_run(assessment, inquiry, records)
    return run is not None and (
        run.adapter != _ADAPTER or assessment_origin(run) == record_id(inquiry)
    )


def _inquiry_descends_from(
    inquiry: InquiryObject, ancestor_id: Hash, records: Mapping[Hash, Record]
) -> bool:
    current = inquiry
    identity = record_id(current)
    while identity != ancestor_id:
        parent_id = current.revision_of
        if parent_id is None:
            return False
        parent = records.get(parent_id)
        if not (
            isinstance(parent, InquiryObject)
            and parent.key == current.key
            and parent.version < current.version
        ):
            return False
        current = parent
        identity = parent_id
    return True


def _revision_scope(
    assessment: Assessment, inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> bool:
    if assessment.review.status != "changes_requested":
        return False
    run = _eligible_run(assessment, inquiry, records)
    if run is None:
        return False
    origin = assessment_origin(run)
    return run.adapter != _ADAPTER or (
        origin is not None and _inquiry_descends_from(inquiry, origin, records)
    )


def assessment_reviewable(
    assessment_id: Hash,
    assessment: Assessment,
    inquiry: InquiryObject,
    records: Mapping[Hash, Record],
    *,
    states: Mapping[Hash, Freshness] | None = None,
) -> bool:
    """Report structural review eligibility separately from exact source replay."""
    lineage = revision_states(records) if states is None else states
    return lineage.get(assessment_id) == "current" and _review_scope(assessment, inquiry, records)


def assessment_revisable(
    assessment_id: Hash,
    assessment: Assessment,
    inquiry: InquiryObject,
    records: Mapping[Hash, Record],
    *,
    states: Mapping[Hash, Freshness] | None = None,
) -> bool:
    """Report structural revision eligibility separately from exact source replay."""
    lineage = revision_states(records) if states is None else states
    return lineage.get(assessment_id) == "current" and _revision_scope(assessment, inquiry, records)


def _assessment_children(parent_id: Hash, records: Mapping[Hash, Record]) -> tuple[Assessment, ...]:
    return tuple(
        item
        for item in records.values()
        if isinstance(item, Assessment) and item.revision_of == parent_id
    )


def _revision_records(
    spec: LiveAssessmentRevision, records: Mapping[Hash, AnyRecord]
) -> tuple[AnyRecord, ...]:
    inquiry = _inquiry(spec.inquiry_id, records)
    previous = records.get(spec.assessment_id)
    if not isinstance(previous, Assessment) or not _revision_scope(previous, inquiry, records):
        message = "Revision requires an assessment with changes requested in this inquiry lineage"
        raise FolioError(message)
    if (spec.anchor_id, spec.frame_id) != (previous.anchor_id, previous.frame_id):
        message = "An assessment revision must retain its exact target passage and frame"
        raise FolioError(message)
    children = _assessment_children(spec.assessment_id, records)
    conflict = "This assessment is no longer the current revisable head"
    if len(children) > 1 or (
        not children and revision_states(records).get(spec.assessment_id) != "current"
    ):
        raise LiveAssessmentConflictError(conflict)
    candidate = _assessment_records(spec, inquiry, records)
    if children and children[0] != candidate[-1]:
        raise LiveAssessmentConflictError(conflict)
    return candidate


def _review_records(
    spec: LiveAssessmentReview, records: Mapping[Hash, AnyRecord]
) -> tuple[Assessment, ...]:
    inquiry = _inquiry(spec.inquiry_id, records)
    previous = records.get(spec.assessment_id)
    if not isinstance(previous, Assessment) or not _review_scope(previous, inquiry, records):
        message = "Review requires an unreviewed assessment with exact citations in this inquiry"
        raise FolioError(message)
    children = _assessment_children(spec.assessment_id, records)
    review = Review(
        status=spec.status,
        reviewer=spec.reviewer,
        reviewed_at=datetime.now(UTC),
        note=spec.note,
    )
    candidate = previous.model_copy(update={"review": review, "revision_of": spec.assessment_id})
    if len(children) == 1:
        existing = children[0]
        same_decision = review.model_copy(update={"reviewed_at": existing.review.reviewed_at})
        if existing == candidate.model_copy(update={"review": same_decision}):
            return (existing,)
    if children or revision_states(records).get(spec.assessment_id) != "current":
        message = "This assessment is no longer the current reviewable head"
        raise LiveAssessmentConflictError(message)
    return (candidate,)


def _write_limits(body: bytes) -> RecordWriteLimits:
    if len(body) > MAX_AUTHORING_JSON_BYTES:
        message = "Authoring request exceeds its JSON byte budget"
        raise FolioError(message)
    return RecordWriteLimits(
        max_records=INSPECTION_LIMITS.workspace_records,
        source_reads=LIVE_SOURCE_BUDGET,
        deadline=monotonic() + _REPLAY_SECONDS,
    )


def create_live_assessment(store: Store, body: bytes) -> LiveAssessmentReceipt:
    """Publish an unreviewed assessment only after exact citation replay."""
    limits = _write_limits(body)
    spec = LiveAssessmentSpec.model_validate_json(body)
    identity = put_prepared_records(partial(_draft_records, spec), store, limits=limits)[-1]
    return LiveAssessmentReceipt(
        assessment_id=identity, assessment=store.get_record(identity, Assessment)
    )


def revise_live_assessment(store: Store, body: bytes) -> LiveAssessmentReceipt:
    """Publish a replacement judgment with fresh inputs and an unreviewed status."""
    limits = _write_limits(body)
    spec = LiveAssessmentRevision.model_validate_json(body)
    identity = put_prepared_records(partial(_revision_records, spec), store, limits=limits)[-1]
    return LiveAssessmentReceipt(
        assessment_id=identity, assessment=store.get_record(identity, Assessment)
    )


def review_live_assessment(store: Store, body: bytes) -> LiveAssessmentReceipt:
    """Append a review revision without rewriting the assessed interpretation."""
    limits = _write_limits(body)
    spec = LiveAssessmentReview.model_validate_json(body)
    (identity,) = put_prepared_records(partial(_review_records, spec), store, limits=limits)
    return LiveAssessmentReceipt(
        assessment_id=identity, assessment=store.get_record(identity, Assessment)
    )
