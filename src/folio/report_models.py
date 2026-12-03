"""Immutable report cells and transparent aggregate output contracts."""

from typing import Literal

from folio.assessment import Engagement, Evidence, Review, Stance, State
from folio.contracts import Hash, Record
from folio.report_eligibility import CitationEligibility

type Freshness = Literal["current", "stale", "ambiguous"]


class ReportCell(Record):
    """One attributable position judgment with its original quotation."""

    anchor_id: Hash
    document_id: Hash
    frame_id: Hash
    assessment_id: Hash
    position_key: str
    quote: str
    state: State
    stance: Stance
    engagement: Engagement
    review: Review
    applicability: Literal["applicable", "not_applicable", "undetermined"]
    freshness: Freshness
    freshness_reasons: tuple[str, ...] = ()
    citation_eligibility: CitationEligibility = "unchecked"
    citation_reasons: tuple[str, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    expressed_uncertainty: str | None = None
    assessor_confidence: float | None = None


class StanceCount(Record):
    """A stance count with no implied evidence or truth judgment."""

    stance: Stance
    count: int


class PositionSummary(Record):
    """Deduplicated current anchors and explicitly separate historical/missing states."""

    frame_id: Hash
    position_key: str
    assessed_anchors: int
    observed: int
    not_observed: int
    not_assessed: int
    abstained: int
    not_applicable: int
    conflicting: int
    current_anchors: int
    historical_cells: int
    ambiguous_cells: int
    position_coverage: float | None
    attention_share: float | None
    stance_counts: tuple[StanceCount, ...]
    evidence_ids: tuple[Hash, ...]
    dependency_clusters: tuple[str, ...]


class TargetResult(Record):
    """Measured editorial deviation; unavailable results retain missing values."""

    position_key: str
    target: float
    actual: float | None
    deviation: float | None
    denominator: int


class PolicyResult(Record):
    """A policy comparison labeled as editorial intention only."""

    policy_id: Hash
    name: str
    interpretation: Literal["editorial_intention"] = "editorial_intention"
    available: bool
    reasons: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    applied_exclusions: tuple[str, ...] = ()
    excluded_anchors: tuple[Hash, ...] = ()
    targets: tuple[TargetResult, ...] = ()


class Report(Record):
    """An inquiry audit without any scalar truth or quality score."""

    kind: Literal["report"] = "report"
    cells: tuple[ReportCell, ...]
    summaries: tuple[PositionSummary, ...]
    policies: tuple[PolicyResult, ...]
    total_assessments: int
    current_assessments: int
    historical_assessments: int
    ambiguous_assessments: int
    issues: tuple[str, ...] = ()
