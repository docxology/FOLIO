"""Validate whole configurations while preserving their source alternatives."""

from collections.abc import Mapping
from typing import Literal, Self, assert_never

from pydantic import model_validator

from folio.contracts import FolioError, Hash, Record
from folio.ontology import Frame, Relation


class Option(Record):
    """A position reference qualified by its immutable frame identity."""

    frame_id: Hash
    position_key: str

    @model_validator(mode="after")
    def valid_option(self) -> Self:
        """Require a position identifier at the input boundary."""
        if not self.position_key.strip():
            msg = "option requires a position key"
            raise FolioError(msg)
        return self


class Selection(Record):
    """A categorical choice or measured value in one frame."""

    frame_id: Hash
    position_keys: tuple[str, ...] = ()
    axis_value: float | None = None


class Constraint(Record):
    """A whole-set prohibition or a conjunctive requirement."""

    kind: Literal["forbid_all", "requires"]
    members: tuple[Option, ...]
    required: tuple[Option, ...] = ()
    rationale: str

    @model_validator(mode="after")
    def valid_constraint(self) -> Self:
        """Reject vacuous or duplicate logical operands."""
        if not self.members or len(set(self.members)) != len(self.members):
            msg = "constraint members must be nonempty and unique"
            raise FolioError(msg)
        if len(set(self.required)) != len(self.required):
            msg = "constraint required options must be unique"
            raise FolioError(msg)
        if not self.rationale.strip():
            msg = "constraint requires a rationale"
            raise FolioError(msg)
        match self.kind:
            case "forbid_all":
                if self.required:
                    msg = "forbid_all does not accept required options"
                    raise FolioError(msg)
            case "requires":
                if not self.required:
                    msg = "requires needs at least one required option"
                    raise FolioError(msg)
            case _:
                assert_never(self.kind)
        return self


class Configuration(Record):
    """Explicit selections and assumptions for one composition attempt."""

    kind: Literal["configuration"] = "configuration"
    name: str
    selections: tuple[Selection, ...]
    active_conditions: tuple[str, ...] = ()
    constraints: tuple[Constraint, ...] = ()
    rationale: str

    @model_validator(mode="after")
    def valid_configuration(self) -> Self:
        """Require a named, accountable configuration and explicit assumptions."""
        if not self.name.strip() or not self.rationale.strip():
            msg = "configuration requires a name and rationale"
            raise FolioError(msg)
        if any(not condition.strip() for condition in self.active_conditions):
            msg = "active conditions require nonempty identifiers"
            raise FolioError(msg)
        return self


class CompositionResult(Record):
    """A finite report; failed composition never edits any source record."""

    valid: bool
    violations: tuple[str, ...] = ()


def _selection_violations(selection: Selection, frame: Frame) -> tuple[str, ...]:
    violations: list[str] = []
    keys = set(selection.position_keys)
    prefix = f"frame {frame.key}"
    violations.extend(
        f"{prefix}: {message}"
        for failed, message in (
            (len(keys) != len(selection.position_keys), "duplicate position selections"),
            (
                not keys <= {position.key for position in frame.positions},
                "unknown position selection",
            ),
            (frame.exclusive and len(keys) > 1, "exclusive frame has multiple selected positions"),
            (
                frame.axis is None and selection.axis_value is not None,
                "categorical selection cannot contain an axis value",
            ),
            (frame.axis is None and not keys, "categorical selection requires a position"),
            (
                frame.axis is not None and bool(keys),
                "continuous selection cannot contain positions",
            ),
        )
        if failed
    )
    match frame.mode:
        case "continuous":
            if selection.axis_value is None:
                violations.append(f"{prefix}: continuous selection requires an axis value")
            elif frame.axis is not None and not (
                frame.axis.minimum <= selection.axis_value <= frame.axis.maximum
            ):
                violations.append(f"{prefix}: axis value lies outside bounds")
        case "singular":
            if len(keys) != 1:
                violations.append(f"{prefix}: singular frame requires one position")
        case "discrete" | "overlapping":
            pass
        case _:
            assert_never(frame.mode)
    return tuple(violations)


def _relation_violations(
    relation: Relation,
    selected: set[str],
    active: set[str],
) -> tuple[str, ...]:
    if not set(relation.conditions) <= active:
        return ()
    match relation.status:
        case "proposed":
            return ()
        case "declared" | "reviewed":
            pass
        case _:
            assert_never(relation.status)
    endpoints = set(relation.positions)
    match relation.kind:
        case "complement" | "logical_contrary":
            allowed_counts = {"complement": (1,), "logical_contrary": (0, 1)}
            if len(endpoints & selected) not in allowed_counts[relation.kind]:
                return (f"{relation.kind} violates its declared endpoint selection rule",)
        case "entails":
            antecedent, consequent = relation.positions
            if antecedent in selected and consequent not in selected:
                return (f"{antecedent} entails the unselected position {consequent}",)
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
            assert_never(relation.kind)
    return ()


def _constraint_violations(
    constraint: Constraint,
    selected: set[Option],
    frames: Mapping[Hash, Frame],
) -> tuple[str, ...]:
    violations: list[str] = []
    for option in (*constraint.members, *constraint.required):
        frame = frames.get(option.frame_id)
        if frame is None:
            violations.append(f"constraint refers to unknown frame: {option.frame_id}")
        elif option.position_key not in {position.key for position in frame.positions}:
            violations.append(f"constraint refers to unknown position: {option.position_key}")
    if set(constraint.members) <= selected:
        match constraint.kind:
            case "forbid_all":
                violations.append(f"forbidden combination: {constraint.rationale}")
            case "requires":
                if not set(constraint.required) <= selected:
                    violations.append(f"unmet requirement: {constraint.rationale}")
            case _:
                assert_never(constraint.kind)
    return tuple(violations)


def compose(configuration: Configuration, frames: Mapping[Hash, Frame]) -> CompositionResult:
    """Check choices, active formal relations, and conjunctive higher-order constraints."""
    violations: list[str] = []
    selected: set[Option] = set()
    seen: set[Hash] = set()
    active = set(configuration.active_conditions)
    for selection in configuration.selections:
        if selection.frame_id in seen:
            violations.append(f"duplicate frame selection: {selection.frame_id}")
        seen.add(selection.frame_id)
        frame = frames.get(selection.frame_id)
        if frame is None:
            violations.append(f"unknown selected frame: {selection.frame_id}")
            continue
        violations.extend(_selection_violations(selection, frame))
        selected.update(
            Option(frame_id=selection.frame_id, position_key=key)
            for key in selection.position_keys
            if key.strip()
        )
        for relation in frame.relations:
            violations.extend(
                f"frame {frame.key}: {violation}"
                for violation in _relation_violations(
                    relation, set(selection.position_keys), active
                )
            )
    for constraint in configuration.constraints:
        violations.extend(_constraint_violations(constraint, selected, frames))
    return CompositionResult(valid=not violations, violations=tuple(violations))
