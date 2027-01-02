"""Immutable exact-quote candidate proposals and attributable review decisions."""

from typing import Final, Literal, Self, assert_never

from pydantic import AwareDatetime, Field, model_validator

from folio.contracts import FolioError, Hash, Record
from folio.source_models import Anchor

REANCHOR_CANDIDATE_LIMIT: Final = 1000
type ReanchorDecision = Literal["accepted", "rejected"]


class QuoteSpan(Record):
    """A codepoint quotation with exact bounded context and structural locators."""

    start: int = Field(ge=0)
    end: int = Field(gt=0)
    exact: str = Field(min_length=1)
    prefix: str = Field(max_length=32)
    suffix: str = Field(max_length=32)
    locators: tuple[str, ...]

    @model_validator(mode="after")
    def exact_span(self) -> Self:
        """Reject inconsistent extents and duplicate structural citations."""
        if self.end <= self.start or self.end - self.start != len(self.exact):
            message = "Candidate must describe a nonempty exact Unicode span"
            raise FolioError(message)
        if len(set(self.locators)) != len(self.locators) or any(
            not locator for locator in self.locators
        ):
            message = "Candidate structural locators must be nonempty and unique"
            raise FolioError(message)
        return self


class ReanchorProposal(Record):
    """All exact candidates up to a fixed bound; truncation never implies uniqueness."""

    kind: Literal["reanchor_proposal"] = "reanchor_proposal"
    original_anchor_id: Hash
    target_document_id: Hash
    target_structure_id: Hash
    exact: str = Field(min_length=1)
    candidates: tuple[QuoteSpan, ...] = Field(max_length=REANCHOR_CANDIDATE_LIMIT)
    truncated: bool
    candidate_limit: Literal[1000] = REANCHOR_CANDIDATE_LIMIT
    algorithm_version: Literal["literal-codepoint-v1"] = "literal-codepoint-v1"

    @model_validator(mode="after")
    def ordered_candidates(self) -> Self:
        """Bind every candidate to the quotation and deterministic offset order."""
        starts = tuple(candidate.start for candidate in self.candidates)
        if starts != tuple(sorted(set(starts))) or any(
            candidate.exact != self.exact for candidate in self.candidates
        ):
            message = "Reanchor candidates must be ordered unique exact-quote spans"
            raise FolioError(message)
        if self.truncated and len(self.candidates) != self.candidate_limit:
            message = "A truncated proposal must retain its full candidate bound"
            raise FolioError(message)
        return self


class ReanchorProposalReceipt(Record):
    """Identity and actual immutable candidate proposal saved by a command."""

    proposal_id: Hash
    proposal: ReanchorProposal


class ReanchorReviewSpec(Record):
    """An explicit candidate choice, reviewer, rationale and aware decision time."""

    decision: ReanchorDecision
    selected_candidate: int | None = Field(default=None, ge=0)
    reviewer: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    reviewed_at: AwareDatetime

    @model_validator(mode="after")
    def explicit_review(self) -> Self:
        """Require selection for acceptance and preserve substantive authorship."""
        if not self.reviewer.strip() or not self.rationale.strip():
            message = "Reanchor review requires reviewer and rationale"
            raise FolioError(message)
        match self.decision:
            case "accepted":
                valid = self.selected_candidate is not None
            case "rejected":
                valid = self.selected_candidate is None
            case _:
                assert_never(self.decision)
        if not valid:
            message = "Acceptance requires explicit candidate; rejection has no candidate"
            raise FolioError(message)
        return self


class ReanchorReview(ReanchorReviewSpec):
    """An independent immutable decision; prior decisions remain retained."""

    kind: Literal["reanchor_review"] = "reanchor_review"
    proposal_id: Hash
    new_anchor_id: Hash | None = None

    @model_validator(mode="after")
    def anchor_for_acceptance(self) -> Self:
        """Keep accepted and rejected review publication shapes distinct."""
        if (self.decision == "accepted") != (self.new_anchor_id is not None):
            message = "Only accepted reviews require a new anchor identity"
            raise FolioError(message)
        return self


class ReanchorReceipt(Record):
    """Published decision and optional newly created immutable quotation anchor."""

    review_id: Hash
    review: ReanchorReview
    new_anchor_id: Hash | None = None
    new_anchor: Anchor | None = None
