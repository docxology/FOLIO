"""Deterministic configuration deltas without inferred equivalence or scores."""

from collections.abc import Mapping

from folio.composition import (
    CompositionResult,
    Configuration,
    Constraint,
    Option,
    compose,
)
from folio.contracts import Hash, Record, record_id
from folio.ontology import Axis, Frame
from folio.records import load_records
from folio.storage import Store


class ContinuousAxisChange(Record):
    """A measured choice changed within one exact immutable frame identity."""

    frame_id: Hash
    axis: Axis | None
    left_values: tuple[float | None, ...]
    right_values: tuple[float | None, ...]


class ConfigurationComparison(Record):
    """Both validity reports and structural differences, without a ranking."""

    left_id: Hash
    right_id: Hash
    left_result: CompositionResult
    right_result: CompositionResult
    added_options: tuple[Option, ...]
    removed_options: tuple[Option, ...]
    axis_changes: tuple[ContinuousAxisChange, ...]
    added_conditions: tuple[str, ...]
    removed_conditions: tuple[str, ...]
    added_constraints: tuple[Constraint, ...]
    removed_constraints: tuple[Constraint, ...]


def _options(configuration: Configuration) -> frozenset[Option]:
    return frozenset(
        Option(frame_id=selection.frame_id, position_key=key)
        for selection in configuration.selections
        for key in selection.position_keys
        if key.strip()
    )


def _ordered_options(options: frozenset[Option]) -> tuple[Option, ...]:
    return tuple(sorted(options, key=lambda option: (option.frame_id, option.position_key)))


def _axis_values(
    configuration: Configuration, frames: Mapping[Hash, Frame]
) -> Mapping[Hash, tuple[float | None, ...]]:
    values: dict[Hash, tuple[float | None, ...]] = {}
    for selection in configuration.selections:
        frame = frames.get(selection.frame_id)
        if selection.axis_value is not None or (frame is not None and frame.axis is not None):
            values[selection.frame_id] = (
                *values.get(selection.frame_id, ()),
                selection.axis_value,
            )
    return values


def compare_configurations(store: Store, left_id: Hash, right_id: Hash) -> ConfigurationComparison:
    """Compose both saved attempts and compare exact, frame-qualified selections."""
    records = load_records(store)
    left = store.get_record(left_id, Configuration)
    right = store.get_record(right_id, Configuration)
    frames = {identity: record for identity, record in records.items() if isinstance(record, Frame)}
    left_options, right_options = _options(left), _options(right)
    left_axes, right_axes = _axis_values(left, frames), _axis_values(right, frames)
    axes = tuple(
        ContinuousAxisChange(
            frame_id=identity,
            axis=frames[identity].axis if identity in frames else None,
            left_values=left_axes.get(identity, ()),
            right_values=right_axes.get(identity, ()),
        )
        for identity in sorted(left_axes.keys() | right_axes.keys())
        if left_axes.get(identity, ()) != right_axes.get(identity, ())
    )
    left_constraints = {record_id(item): item for item in left.constraints}
    right_constraints = {record_id(item): item for item in right.constraints}
    return ConfigurationComparison(
        left_id=left_id,
        right_id=right_id,
        left_result=compose(left, frames),
        right_result=compose(right, frames),
        added_options=_ordered_options(right_options - left_options),
        removed_options=_ordered_options(left_options - right_options),
        axis_changes=axes,
        added_conditions=tuple(sorted(set(right.active_conditions) - set(left.active_conditions))),
        removed_conditions=tuple(
            sorted(set(left.active_conditions) - set(right.active_conditions))
        ),
        added_constraints=tuple(
            right_constraints[identity]
            for identity in sorted(right_constraints.keys() - left_constraints.keys())
        ),
        removed_constraints=tuple(
            left_constraints[identity]
            for identity in sorted(left_constraints.keys() - right_constraints.keys())
        ),
    )
