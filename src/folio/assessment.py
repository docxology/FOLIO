"""Attributable assessment records that preserve uncertainty and missingness."""

from typing import Annotated, Literal, Self, assert_never

from pydantic import AwareDatetime, Field, model_validator

from folio.contracts import FolioError, Hash, Record

type State = Literal[
    "observed", "not_observed", "not_applicable", "not_assessed", "abstained", "conflicting"
]
type Stance = Literal["endorses", "rejects", "mixed", "neutral", "unspecified"]
type Engagement = Literal["substantive", "mentions", "unspecified"]
type Confidence = Annotated[float, Field(ge=0, le=1)]
type ParameterValue = str | int | float | bool | None


class Claim(Record):
    """An attributed claim anchored to an immutable quotation."""

    kind: Literal["claim"] = "claim"
    anchor_id: Hash
    claim_type: Literal["empirical", "causal", "predictive", "normative", "definitional"]
    speaker: str = Field(min_length=1)
    attribution: Literal["author", "quoted", "unknown"] = "unknown"


class Evidence(Record):
    """Evidence access and relevance, separate from an assessor's stance."""

    kind: Literal["evidence"] = "evidence"
    claim_id: Hash
    document_id: Hash | None = None
    anchor_id: Hash | None = None
    locator: str = Field(min_length=1)
    relation: Literal["support", "challenge", "mixed", "contextual"] = "contextual"
    access: Literal["available", "unavailable", "not_checked"] = "not_checked"
    verification: Literal["verified", "unverified", "failed"] = "unverified"
    directness: str = Field(default="unspecified", min_length=1)
    scope_match: str = Field(default="unspecified", min_length=1)
    limitations: tuple[str, ...] = ()
    dependency_clusters: tuple[str, ...] = ()

    @model_validator(mode="after")
    def valid_access(self) -> Self:
        """Unavailable material cannot carry a verified evidence judgment."""
        if self.verification == "verified" and self.access != "available":
            message = "verified evidence requires available material"
            raise FolioError(message)
        return self


class Parameter(Record):
    """An immutable scalar adapter parameter, retained in the run identity."""

    key: str = Field(min_length=1)
    value: ParameterValue


class Run(Record):
    """Exact inputs and attributable execution provenance for an assessment."""

    kind: Literal["run"] = "run"
    created_at: AwareDatetime
    assessor: str = Field(min_length=1)
    adapter: str = Field(min_length=1)
    adapter_version: str = Field(min_length=1)
    model: str | None = None
    provider: str | None = None
    model_revision: str | None = None
    prompt_sha256: Hash | None = None
    parameters: tuple[Parameter, ...] = ()
    retrieval_snapshot: Hash | None = None
    input_ids: tuple[Hash, ...]

    @model_validator(mode="after")
    def unique_inputs(self) -> Self:
        """Keep the run input set and parameter names unambiguous."""
        if len(set(self.input_ids)) != len(self.input_ids):
            message = "run inputs must be unique"
            raise FolioError(message)
        if len({item.key for item in self.parameters}) != len(self.parameters):
            message = "run parameter keys must be unique"
            raise FolioError(message)
        return self


class Observation(Record):
    """Independent state, stance, engagement, and assessor confidence."""

    position_key: str = Field(min_length=1)
    state: State = "not_assessed"
    stance: Stance = "unspecified"
    engagement: Engagement = "unspecified"
    evidence_ids: tuple[Hash, ...] = ()
    expressed_uncertainty: str | None = None
    assessor_confidence: Confidence | None = None

    @model_validator(mode="after")
    def preserve_missingness(self) -> Self:
        """Prevent absence or abstention from masquerading as an observed position."""
        match self.state:
            case "observed" | "conflicting":
                pass
            case "not_observed" | "not_applicable" | "not_assessed" | "abstained":
                if self.stance != "unspecified" or self.engagement != "unspecified":
                    message = "missing or unobserved states require unspecified stance/engagement"
                    raise FolioError(message)
                if self.assessor_confidence is not None:
                    message = "missing or unobserved states cannot carry assessor confidence"
                    raise FolioError(message)
            case _:
                assert_never(self.state)
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            message = "observation evidence references must be unique"
            raise FolioError(message)
        return self


class Review(Record):
    """Human review provenance; unreviewed never silently means approved."""

    status: Literal["unreviewed", "approved", "rejected", "changes_requested"] = "unreviewed"
    reviewer: str | None = None
    reviewed_at: AwareDatetime | None = None
    note: str = ""

    @model_validator(mode="after")
    def consistent_review(self) -> Self:
        """Require attributable, dated decisions and reject fabricated review metadata."""
        match self.status:
            case "unreviewed":
                if self.reviewer is not None or self.reviewed_at is not None:
                    message = "unreviewed assessments cannot carry review decision metadata"
                    raise FolioError(message)
            case "approved" | "rejected" | "changes_requested":
                if self.reviewer is None or not self.reviewer.strip() or self.reviewed_at is None:
                    message = "review decisions require a reviewer and aware timestamp"
                    raise FolioError(message)
            case _:
                assert_never(self.status)
        return self


class Assessment(Record):
    """A versioned interpretation of one anchor in one immutable frame."""

    kind: Literal["assessment"] = "assessment"
    anchor_id: Hash
    claim_id: Hash | None = None
    frame_id: Hash
    rubric_version: str = Field(min_length=1)
    run_id: Hash
    applicability: Literal["applicable", "not_applicable", "undetermined"] = "undetermined"
    observations: tuple[Observation, ...] = ()
    rationale: str = ""
    review: Review = Review()
    revision_of: Hash | None = None

    @model_validator(mode="after")
    def unique_positions(self) -> Self:
        """Ensure each position has at most one recorded state per assessment."""
        if len({item.position_key for item in self.observations}) != len(self.observations):
            message = "assessment positions must be unique"
            raise FolioError(message)
        if self.applicability == "not_applicable" and any(
            item.state in {"observed", "conflicting"} for item in self.observations
        ):
            message = "not-applicable assessments cannot contain observed positions"
            raise FolioError(message)
        return self


class Target(Record):
    """An editorial target for one frame position."""

    position_key: str = Field(min_length=1)
    value: Confidence


class Policy(Record):
    """An explicit editorial intention, never a truth or quality score."""

    kind: Literal["policy"] = "policy"
    name: str = Field(min_length=1)
    version: int = Field(ge=1)
    frame_id: Hash
    document_ids: tuple[Hash, ...] = ()
    metric: Literal["position_coverage", "attention_share"] = "position_coverage"
    denominator: Literal["assessed_anchors"] = "assessed_anchors"
    exclusions: tuple[str, ...] = ()
    targets: tuple[Target, ...] = ()
    authority: str = Field(min_length=1)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def unique_targets(self) -> Self:
        """Prevent contradictory target entries."""
        if len({target.position_key for target in self.targets}) != len(self.targets):
            message = "policy position targets must be unique"
            raise FolioError(message)
        return self
