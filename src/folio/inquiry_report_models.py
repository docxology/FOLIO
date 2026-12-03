"""Bounded inquiry inspection contracts without completeness or quality badges."""

from typing import Final, Literal

from pydantic import Field

from folio.contracts import Hash, Record
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame
from folio.record_types import AnyRecord
from folio.report_eligibility import CitationEligibility, RecordEligibility
from folio.report_models import Report, ReportCell
from folio.source_models import Anchor, Document

type CellStatus = Literal[
    "no_assessment",
    "historical_only",
    "ambiguous",
    "observed",
    "not_observed",
    "conflicting",
    "not_assessed",
    "abstained",
    "not_applicable",
    "undetermined",
    "unavailable",
    "mismatch",
]


type PassageStatus = Literal[
    "no_assessment",
    "historical_only",
    "ambiguous",
    "observed",
    "not_observed",
    "conflicting",
    "not_assessed",
    "abstained",
    "not_applicable",
    "undetermined",
    "unavailable",
    "mismatch",
    "via_witness",
]


class InspectionLimits(Record):
    """Published inspection budgets; exceeding a budget refuses the whole output."""

    workspace_records: int = 10_000
    workspace_positions: int = 10_000
    assessment_cells: int = 50_000
    source_gap_cells: int = 10_000
    gap_spans: int = 100_000
    text_codepoints: int = 8 * 1024 * 1024
    output_bytes: int = 32 * 1024 * 1024


INSPECTION_LIMITS: Final = InspectionLimits()


class InquiryDocument(Record):
    """Exact replayed source, or an explicit unavailable source reason."""

    document_id: Hash
    document: Document | None
    available: bool
    citation_eligibility: CitationEligibility = "unchecked"
    text: str | None = None
    text_length: int | None = None
    structure: SourceStructure | None = None
    reasons: tuple[str, ...] = ()


class InquiryAnchor(Record):
    """Original selected quotation and its current source-access result."""

    anchor_id: Hash
    anchor: Anchor | None
    available: bool
    citation_eligibility: CitationEligibility = "unchecked"
    reasons: tuple[str, ...] = ()


class InquiryFrame(Record):
    """An exact selected definition, with missing references left visible."""

    frame_id: Hash
    frame: Frame | None
    available: bool
    reasons: tuple[str, ...] = ()


type ScopeProjection = Literal["authored_here", "projected", "origin_unknown"]


class AssessmentScope(Record):
    """Where one displayed assessment was authored and where its witnesses lie.

    A report shows an assessment in every inquiry that selects its target anchor and frame.
    These derived labels let a reader tell a judgment admitted by the viewed inquiry from one
    projected into it, and name any witness passage the viewed inquiry never selected.
    """

    assessment_id: Hash
    origin_inquiry_id: Hash | None = None
    projection: ScopeProjection = "origin_unknown"
    evidence_anchor_ids: tuple[Hash, ...] = ()
    evidence_outside_selection: tuple[Hash, ...] = ()


class InquiryCell(Record):
    """Every selected anchor-position pair, retaining all raw historical cells.

    ``witness_for`` lists the selected target anchors whose current judgment for this
    position cites this cell's anchor as evidence. It marks a witness passage without
    assessing it: the cell's own status is unchanged.

    ``passage_status`` is the per-passage reading. A target judged observed only through
    another passage reads ``via_witness``. A non-challenging citation from another target's
    current observed judgment can contribute an observation, but it retains local ambiguity
    and conflict. A citation opposed by a local ``not_observed`` judgment reads ``conflicting``.
    """

    anchor_id: Hash
    document_id: Hash | None
    frame_id: Hash
    position_key: str
    status: CellStatus
    source_available: bool
    citation_eligibility: CitationEligibility = "unchecked"
    assessments: tuple[ReportCell, ...] = ()
    assessment_ids: tuple[Hash, ...] = ()
    current_assessment_id: Hash | None = None
    scopes: tuple[AssessmentScope, ...] = ()
    witness_for: tuple[Hash, ...] = ()
    passage_status: PassageStatus = "no_assessment"
    reasons: tuple[str, ...] = ()


type CoverageWithheld = Literal["zero_denominator", "conflicting"]


class StatusCount(Record):
    """Selected anchors that a coverage row leaves out, counted by their cell status."""

    status: CellStatus
    count: int = Field(ge=1)


class CoverageRow(Record):
    """One position's coverage with its numerator, denominator and exclusions in one row.

    A cell counts a current assessment of a selected target anchor. ``observed`` therefore
    means the target was assessed as observed, possibly on the strength of a witness passage
    named in ``outside_selection_witnesses``. It does not assert that the target's own
    quotation contains the mention.
    """

    frame_id: Hash
    position_key: str
    unit: Literal["current_assessment_of_target"] = "current_assessment_of_target"
    selected_anchors: int = Field(ge=0)
    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    coverage: float | None = None
    withheld: CoverageWithheld | None = None
    contributing_anchor_ids: tuple[Hash, ...] = ()
    exclusions: tuple[StatusCount, ...] = ()
    projected_anchor_ids: tuple[Hash, ...] = ()
    origin_unknown_anchor_ids: tuple[Hash, ...] = ()
    outside_selection_witnesses: tuple[Hash, ...] = ()
    selected_witness_anchor_ids: tuple[Hash, ...] = ()


class PassageStatusCount(Record):
    """Selected anchors that a per-passage row leaves out, counted by passage status."""

    status: PassageStatus
    count: int = Field(ge=1)


class PassageCoverageRow(Record):
    """One position counted per passage: which selected passages carry the observation.

    A passage contributes as observed when it is judged observed on its own words or cited
    as a witness by another target's current observed judgment. A citation is an assessor's
    attribution to that passage and no separate assessment of it. A target judged observed
    only through another passage is excluded as ``via_witness``.
    """

    frame_id: Hash
    position_key: str
    unit: Literal["passage_carrying_the_observation"] = "passage_carrying_the_observation"
    selected_anchors: int = Field(ge=0)
    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    coverage: float | None = None
    withheld: CoverageWithheld | None = None
    observed_anchor_ids: tuple[Hash, ...] = ()
    cited_witness_anchor_ids: tuple[Hash, ...] = ()
    exclusions: tuple[PassageStatusCount, ...] = ()
    outside_selection_witnesses: tuple[Hash, ...] = ()


class Span(Record):
    """A half-open interval in exact extracted Unicode codepoints."""

    start: int = Field(ge=0)
    end: int = Field(ge=0)


class SourceGap(Record):
    """Unassessed extracted intervals for one document-position pair."""

    document_id: Hash
    frame_id: Hash
    position_key: str
    source_available: bool
    outside_selected_anchors: tuple[Span, ...] = ()
    selected_unassessed: tuple[Span, ...] = ()
    reasons: tuple[str, ...] = ()


class InspectionRecord(Record):
    """Identity-preserving reference metadata for provenance drilldown."""

    id: Hash
    record: AnyRecord
    eligibility: RecordEligibility | None = None


class InquiryInspection(Record):
    """An explicit finite inquiry universe and its accountable evidence history."""

    inquiry_id: Hash
    inquiry: InquiryObject
    documents: tuple[InquiryDocument, ...]
    anchors: tuple[InquiryAnchor, ...]
    frames: tuple[InquiryFrame, ...]
    cells: tuple[InquiryCell, ...]
    coverage: tuple[CoverageRow, ...] = ()
    passage_coverage: tuple[PassageCoverageRow, ...] = ()
    source_gaps: tuple[SourceGap, ...] = ()
    records: tuple[InspectionRecord, ...]
    report: Report
    limits: InspectionLimits
    issues: tuple[str, ...] = ()
