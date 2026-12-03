"""Explicit, scoped frames without inferred partitions or oppositions."""

from collections.abc import Mapping
from typing import Final, Literal, Self, assert_never

from pydantic import Field, model_validator

from folio.contracts import FolioError, Hash, Record

type PositionKind = Literal[
    "hypothesis", "heuristic", "interpretation", "value", "model", "policy", "practice", "prior"
]
type RelationKind = Literal[
    "complement",
    "logical_contrary",
    "blakean_contrary",
    "compatible",
    "independent",
    "entails",
    "transforms",
    "refines",
    "challenges",
    "context_dependent",
]
type FrameMode = Literal["singular", "discrete", "overlapping", "continuous"]
BINARY_ENDPOINTS: Final = 2


def _require_text(values: tuple[str, ...], context: str) -> None:
    if any(not value.strip() for value in values):
        msg = f"{context} requires nonempty text"
        raise FolioError(msg)


class Scope(Record):
    """The domain and boundaries in which a frame has meaning."""

    domain: str
    scale: str
    time: str
    population: str
    purpose: str
    boundaries: tuple[str, ...] = ()

    @model_validator(mode="after")
    def valid_scope(self) -> Self:
        """Require explicit context rather than silent global scope."""
        _require_text((self.domain, self.scale, self.time, self.population, self.purpose), "scope")
        _require_text(self.boundaries, "scope boundaries")
        return self


class Position(Record):
    """A source-preserving position, interpreted within an explicit scope."""

    key: str
    label: str
    definition: str
    scope: str
    kind: PositionKind
    examples: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()

    @model_validator(mode="after")
    def valid_position(self) -> Self:
        """Keep identifiers and interpretive context explicit."""
        _require_text((self.key, self.label, self.definition, self.scope), "position")
        return self


class Relation(Record):
    """A declared relation; endpoint order gives entails its direction."""

    kind: RelationKind
    positions: tuple[str, ...]
    scope: str
    universe: str | None = None
    logic: str | None = None
    conditions: tuple[str, ...] = ()
    rationale: str
    status: Literal["proposed", "declared", "reviewed"] = "proposed"

    @model_validator(mode="after")
    def valid_relation(self) -> Self:
        """Demand formal premises only for formal logical assertions."""
        _require_text((self.scope, self.rationale, *self.positions, *self.conditions), "relation")
        if len(self.positions) < BINARY_ENDPOINTS or len(set(self.positions)) != len(
            self.positions
        ):
            msg = "relations require at least two distinct endpoints"
            raise FolioError(msg)
        match self.kind:
            case "complement" | "logical_contrary":
                if self.universe is None or self.logic is None:
                    msg = "formal relations require an explicit universe and logic"
                    raise FolioError(msg)
                _require_text((self.universe, self.logic), "formal relation")
                match self.kind:
                    case "complement":
                        if len(self.positions) != BINARY_ENDPOINTS:
                            msg = "complement requires exactly two endpoints"
                            raise FolioError(msg)
                    case "logical_contrary":
                        pass
                    case _:
                        assert_never(self.kind)
            case "entails":
                if len(self.positions) != BINARY_ENDPOINTS:
                    msg = "entails requires an antecedent and consequent, in order"
                    raise FolioError(msg)
            case (
                "blakean_contrary"
                | "compatible"
                | "independent"
                | "transforms"
                | "refines"
                | "challenges"
                | "context_dependent"
            ):
                pass
            case _:
                assert_never(self.kind)
        return self


class Axis(Record):
    """A measured continuous dimension with finite, ordered bounds."""

    minimum: float
    maximum: float
    units: str
    measurement: str

    @model_validator(mode="after")
    def valid_axis(self) -> Self:
        """Reject reversed or degenerate dimensions and missing units."""
        if self.minimum >= self.maximum:
            msg = "axis minimum must be smaller than maximum"
            raise FolioError(msg)
        _require_text((self.units, self.measurement), "axis")
        return self


class Frame(Record):
    """A versioned inquiry frame whose alternatives retain their provenance."""

    kind: Literal["frame"] = "frame"
    key: str
    version: int = Field(ge=1)
    revision_of: Hash | None = None
    question: str
    definition: str
    scope: Scope
    applicability: str
    rubric_version: str
    positions: tuple[Position, ...]
    relations: tuple[Relation, ...] = ()
    mode: FrameMode
    exhaustive: bool = False
    exclusive: bool = False
    axis: Axis | None = None
    parent_frame_id: Hash | None = None
    sources: tuple[str, ...] = ()

    @model_validator(mode="after")
    def valid_frame(self) -> Self:
        """Resolve local endpoints without promoting descriptive relations."""
        _require_text(
            (self.key, self.question, self.definition, self.applicability, self.rubric_version),
            "frame",
        )
        keys = {position.key for position in self.positions}
        if len(keys) != len(self.positions):
            msg = "frame position keys must be unique"
            raise FolioError(msg)
        for relation in self.relations:
            if not set(relation.positions) <= keys:
                msg = "relation refers to an unknown position"
                raise FolioError(msg)
        match self.mode:
            case "continuous":
                if self.axis is None:
                    msg = "continuous frames require an axis"
                    raise FolioError(msg)
            case "singular" | "discrete" | "overlapping":
                if self.axis is not None:
                    msg = "only continuous frames accept an axis"
                    raise FolioError(msg)
                if not self.positions:
                    msg = "categorical frames require positions"
                    raise FolioError(msg)
            case _:
                assert_never(self.mode)
        return self


def _referenced_frame(identity: Hash, records: Mapping[Hash, Record]) -> Frame:
    record = records.get(identity)
    match record:
        case Frame():
            return record
        case None:
            msg = "referenced frame is missing"
            raise FolioError(msg)
        case Record():
            msg = "frame reference must identify a frame"
            raise FolioError(msg)
        case _:
            assert_never(record)


def validate_frame_revision(frame: Frame, records: Mapping[Hash, Record]) -> None:
    """Resolve frame ancestry and require increasing versions of the same key."""
    if frame.revision_of is None:
        if frame.version != 1:
            msg = "a frame without a predecessor must have version 1"
            raise FolioError(msg)
    else:
        previous = _referenced_frame(frame.revision_of, records)
        if previous.key != frame.key:
            msg = "frame revisions must retain their key"
            raise FolioError(msg)
        if frame.version <= previous.version:
            msg = "frame revisions must increase the version"
            raise FolioError(msg)
    if frame.parent_frame_id is not None:
        _ = _referenced_frame(frame.parent_frame_id, records)
