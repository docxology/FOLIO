"""Accountable proposals, explicit derivation mappings, and independent reviews."""

from typing import Literal, Self, assert_never

from pydantic import AwareDatetime, Field, model_validator

from folio.composition import Option
from folio.contracts import FolioError, Hash, Record
from folio.ontology import BINARY_ENDPOINTS, Frame, Relation, RelationKind

type DerivationAction = Literal["merge", "split", "transform"]
type OperationAction = Literal["merge", "split", "transform", "relation"]
type ReviewDecision = Literal["accepted", "rejected"]
type OperationStatus = Literal["unreviewed", "accepted", "rejected", "conflicting"]


class PositionMapping(Record):
    """One caller-declared correspondence between frame-qualified positions."""

    source: Option
    target: Option


class RelationProposal(Record):
    """Scoped relation endpoints; a proposal never edits a frame's relations."""

    kind: RelationKind
    endpoints: tuple[Option, ...]
    scope: str
    universe: str | None = None
    logic: str | None = None
    conditions: tuple[str, ...] = ()
    rationale: str

    @model_validator(mode="after")
    def explicit_relation(self) -> Self:
        """Reuse the ontology's formal premises without losing frame identities."""
        _ = Relation(
            kind=self.kind,
            positions=tuple(f"{item.frame_id}:{item.position_key}" for item in self.endpoints),
            scope=self.scope,
            universe=self.universe,
            logic=self.logic,
            conditions=self.conditions,
            rationale=self.rationale,
        )
        return self


class OperationAuthorship(Record):
    """Attributable context shared by operation requests and immutable records."""

    assumptions: tuple[str, ...] = ()
    rationale: str = Field(min_length=1)
    proposer: str = Field(min_length=1)
    authored_at: AwareDatetime
    run_id: Hash | None = None

    @model_validator(mode="after")
    def explicit_authorship(self) -> Self:
        """Require attributable and substantive operation context."""
        if any(not item.strip() for item in (*self.assumptions, self.rationale, self.proposer)):
            message = "operation authorship and assumptions require nonempty text"
            raise FolioError(message)
        return self


class DerivationSpec(OperationAuthorship):
    """Requested output definitions and exact position correspondences."""

    action: DerivationAction
    input_frame_ids: tuple[Hash, ...]
    output_frames: tuple[Frame, ...]
    position_mappings: tuple[PositionMapping, ...]


class RelationSpec(OperationAuthorship):
    """A proposal over exact immutable input frames and qualified endpoints."""

    input_frame_ids: tuple[Hash, ...]
    relation: RelationProposal


class FrameOperation(OperationAuthorship):
    """Preserved inputs and outputs of one derivation or relation proposal."""

    kind: Literal["frame_operation"] = "frame_operation"
    action: OperationAction
    input_frame_ids: tuple[Hash, ...]
    output_frame_ids: tuple[Hash, ...] = ()
    position_mappings: tuple[PositionMapping, ...] = ()
    relation: RelationProposal | None = None

    @model_validator(mode="after")
    def operation_shape(self) -> Self:
        """Make action arity and proposal boundaries explicit at parsing."""
        for identities in (self.input_frame_ids, self.output_frame_ids):
            if len(set(identities)) != len(identities):
                message = "operation frame IDs must be unique"
                raise FolioError(message)
        if set(self.input_frame_ids) & set(self.output_frame_ids):
            message = "operation inputs and outputs must be distinct immutable records"
            raise FolioError(message)
        if len(set(self.position_mappings)) != len(self.position_mappings):
            message = "position mappings must be unique"
            raise FolioError(message)
        inputs, outputs = len(self.input_frame_ids), len(self.output_frame_ids)
        match self.action:
            case "merge":
                valid = inputs >= BINARY_ENDPOINTS and outputs == 1 and self.relation is None
            case "split":
                valid = inputs == 1 and outputs >= BINARY_ENDPOINTS and self.relation is None
            case "transform":
                valid = inputs == 1 and outputs == 1 and self.relation is None
            case "relation":
                valid = inputs >= 1 and outputs == 0 and self.relation is not None
                valid = valid and not self.position_mappings
            case _:
                assert_never(self.action)
        if not valid:
            message = "operation action has invalid input/output arity or relation payload"
            raise FolioError(message)
        return self


class OperationReviewSpec(Record):
    """One review decision; later decisions do not erase earlier reviewers."""

    decision: ReviewDecision
    reviewer: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    reviewed_at: AwareDatetime

    @model_validator(mode="after")
    def explicit_review(self) -> Self:
        """Require accountable reviewer identity and decision rationale."""
        if not self.reviewer.strip() or not self.rationale.strip():
            message = "operation review requires reviewer and rationale"
            raise FolioError(message)
        return self


class FrameOperationReview(OperationReviewSpec):
    """An independently retained acceptance or rejection of one operation."""

    kind: Literal["frame_operation_review"] = "frame_operation_review"
    operation_id: Hash


class FrameOperationReceipt(Record):
    """Identities and actual records published by one successful operation."""

    operation_id: Hash
    operation: FrameOperation
    output_frame_ids: tuple[Hash, ...] = ()
    output_frames: tuple[Frame, ...] = ()


class OperationInspection(Record):
    """All independent review evidence without implicit relation promotion."""

    operation_id: Hash
    operation: FrameOperation
    status: OperationStatus
    review_ids: tuple[Hash, ...]
    reviews: tuple[FrameOperationReview, ...]
