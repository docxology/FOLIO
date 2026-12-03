"""Comparison preserves exact option identities and both attempts' validity."""

from pathlib import Path

from folio.composition import Configuration, Constraint, Option, Selection
from folio.configuration_diff import compare_configurations
from folio.ontology import Axis, Frame
from folio.storage import Store
from tests.domain_fixtures import frame, next_frame


def test_comparison_distinguishes_equal_labels_across_versions(tmp_path: Path) -> None:
    # Given: same-key frame revisions retain a position label but have distinct identities.
    store = Store(tmp_path / "workspace")
    original = frame()
    revised = next_frame(original)
    left_frame, right_frame = store.put_record(original), store.put_record(revised)
    left = Configuration(
        name="left",
        selections=(Selection(frame_id=left_frame, position_keys=("a",)),),
        rationale="original interpretation",
    )
    right = Configuration(
        name="right",
        selections=(Selection(frame_id=right_frame, position_keys=("a",)),),
        rationale="revised interpretation",
    )
    left_id, right_id = store.put_record(left), store.put_record(right)
    # When: saved configurations are compared.
    result = compare_configurations(store, left_id, right_id)
    # Then: equal labels are a removal and addition, never an inferred equivalent choice.
    assert result.removed_options == (Option(frame_id=left_frame, position_key="a"),)
    assert result.added_options == (Option(frame_id=right_frame, position_key="a"),)
    assert result.left_result.valid
    assert result.right_result.valid


def test_comparison_returns_invalid_result_without_losing_delta(tmp_path: Path) -> None:
    # Given: an attempted selection is invalid but still useful for accountable review.
    store = Store(tmp_path / "workspace")
    identity = store.put_record(frame())
    left = Configuration(
        name="valid",
        selections=(Selection(frame_id=identity, position_keys=("a",)),),
        rationale="valid choice",
    )
    right = Configuration(
        name="invalid",
        selections=(Selection(frame_id=identity, position_keys=("missing",)),),
        rationale="attempted choice",
    )
    # When: validity and deltas are computed together.
    result = compare_configurations(store, store.put_record(left), store.put_record(right))
    # Then: invalidity is explicit while the attempted qualified option remains visible.
    assert result.left_result.valid
    assert not result.right_result.valid
    assert result.added_options == (Option(frame_id=identity, position_key="missing"),)


def test_comparison_exposes_measured_value_change_with_axis_metadata(tmp_path: Path) -> None:
    # Given: a continuous frame uses an explicit measured interval.
    store = Store(tmp_path / "workspace")
    axis = Axis(minimum=0.0, maximum=1.0, units="ratio", measurement="sample share")
    continuous = Frame.model_validate(
        frame().model_dump() | {"mode": "continuous", "axis": axis, "positions": ()}
    )
    identity = store.put_record(continuous)
    left = Configuration(
        name="left",
        selections=(Selection(frame_id=identity, axis_value=0.0),),
        rationale="baseline",
    )
    right = Configuration(
        name="right",
        selections=(Selection(frame_id=identity, axis_value=0.5),),
        rationale="updated measurement",
    )
    # When: the measurements are compared.
    result = compare_configurations(store, store.put_record(left), store.put_record(right))
    # Then: zero is retained as a measurement and units accompany the exact frame change.
    (change,) = result.axis_changes
    assert (change.frame_id, change.axis, change.left_values, change.right_values) == (
        identity,
        axis,
        (0.0,),
        (0.5,),
    )
    assert result.added_options == result.removed_options == ()


def test_comparison_retains_condition_and_constraint_deltas(tmp_path: Path) -> None:
    # Given: conditions and whole-set constraints differ independently of selections.
    store = Store(tmp_path / "workspace")
    identity = store.put_record(frame())
    option = Option(frame_id=identity, position_key="a")
    old = Constraint(kind="forbid_all", members=(option,), rationale="old condition")
    new = Constraint(
        kind="requires",
        members=(option,),
        required=(Option(frame_id=identity, position_key="b"),),
        rationale="new condition",
    )
    left = Configuration(
        name="left",
        selections=(),
        active_conditions=("old", "shared"),
        constraints=(old,),
        rationale="old assumptions",
    )
    right = Configuration(
        name="right",
        selections=(),
        active_conditions=("new", "shared"),
        constraints=(new,),
        rationale="new assumptions",
    )
    left_id, right_id = store.put_record(left), store.put_record(right)
    # When: comparison evaluates the two configurations.
    result = compare_configurations(store, left_id, right_id)
    # Then: deterministic deltas preserve the exact explicit commitments.
    assert (result.added_conditions, result.removed_conditions) == (("new",), ("old",))
    assert (result.added_constraints, result.removed_constraints) == ((new,), (old,))
