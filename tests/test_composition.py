"""Behavioral contracts for accountable whole-configuration choices."""

import pytest
from pydantic import ValidationError

from folio.composition import Configuration, Constraint, Option, Selection, compose
from folio.contracts import canonical_bytes, record_id
from folio.ontology import Axis, Frame, Position, Relation, Scope


@pytest.fixture
def frame() -> Frame:
    scope = Scope(
        domain="color", scale="surface", time="now", population="samples", purpose="classification"
    )
    positions = tuple(
        Position(
            key=key,
            label=key,
            definition=key,
            scope="samples",
            kind="model",
            sources=(f"source-{key}",),
        )
        for key in ("red", "green", "blue")
    )
    return Frame(
        key="colors",
        version=1,
        question="Which colors?",
        definition="Visible colors",
        scope=scope,
        applicability="Opaque samples",
        rubric_version="1",
        positions=positions,
        mode="overlapping",
    )


def _configuration(frame: Frame, keys: tuple[str, ...]) -> Configuration:
    return Configuration(
        name="sample",
        selections=(Selection(frame_id=record_id(frame), position_keys=keys),),
        rationale="record the sample",
    )


def test_red_and_green_coexist_when_no_partition_is_declared(frame: Frame) -> None:
    # Given: named alternatives do not themselves imply formal exclusion.
    # When: their configuration is composed.
    result = compose(_configuration(frame, ("red", "green")), {record_id(frame): frame})
    # Then: the open frame permits both.
    assert result.valid


@pytest.mark.parametrize("keys", [("red", "green"), ("blue",)])
def test_complement_enforces_exactly_one_when_declared(frame: Frame, keys: tuple[str, ...]) -> None:
    # Given: a formal, scoped complement declares a binary partition.
    relation = Relation(
        kind="complement",
        positions=("red", "green"),
        scope="binary samples",
        universe="red-or-green samples",
        logic="classical",
        rationale="partition",
        status="declared",
    )
    formal = frame.model_copy(update={"relations": (relation,)})
    # When: both or neither endpoint is selected.
    result = compose(_configuration(formal, keys), {record_id(formal): formal})
    # Then: the explicit complement, rather than color labels, rejects it.
    assert not result.valid


def test_logical_contraries_allow_neither_when_third_alternative_is_selected(frame: Frame) -> None:
    # Given: contraries exclude co-selection without claiming exhaustivity.
    relation = Relation(
        kind="logical_contrary",
        positions=("red", "green"),
        scope="samples",
        universe="all samples",
        logic="classical",
        rationale="incompatible hues",
        status="reviewed",
    )
    formal = frame.model_copy(update={"relations": (relation,)})
    # When: another alternative is selected.
    result = compose(_configuration(formal, ("blue",)), {record_id(formal): formal})
    # Then: logical contrariety does not become a complement.
    assert result.valid


def test_blakean_contraries_coexist_when_declared(frame: Frame) -> None:
    # Given: productive tension carries no formal exclusion.
    relation = Relation(
        kind="blakean_contrary",
        positions=("red", "green"),
        scope="interpretation",
        rationale="productive tension",
        status="declared",
    )
    formal = frame.model_copy(update={"relations": (relation,)})
    # When: both endpoints are selected.
    result = compose(_configuration(formal, ("red", "green")), {record_id(formal): formal})
    # Then: descriptive opposition cannot forbid the configuration.
    assert result.valid


@pytest.mark.parametrize(
    "scenario",
    [
        ("proposed", ("same surface",), True),
        ("declared", (), True),
        ("declared", ("same surface",), False),
        ("reviewed", ("same surface",), False),
    ],
)
def test_formal_relation_applies_only_when_admitted_and_active(
    frame: Frame,
    scenario: tuple[str, tuple[str, ...], bool],
) -> None:
    # Given: a scoped contrary is conditional on the declared sample context.
    status, conditions, valid = scenario
    relation = Relation.model_validate(
        {
            "kind": "logical_contrary",
            "positions": ("red", "green"),
            "scope": "same-surface classification",
            "universe": "sample hues",
            "logic": "classical",
            "rationale": "one hue per surface",
            "status": status,
            "conditions": ("same surface",),
        }
    )
    formal = frame.model_copy(update={"relations": (relation,)})
    configuration = _configuration(formal, ("red", "green")).model_copy(
        update={"active_conditions": conditions}
    )
    # When: the proposal and active assumptions are evaluated.
    result = compose(configuration, {record_id(formal): formal})
    # Then: unreviewed proposals or inactive contexts never silently gain authority.
    assert result.valid is valid


@pytest.mark.parametrize(
    ("keys", "valid"), [(("red",), False), (("green",), True), (("red", "green"), True)]
)
def test_entailment_preserves_direction_when_composed(
    frame: Frame,
    keys: tuple[str, ...],
    valid: bool,
) -> None:
    # Given: red entails green, with no converse claim.
    relation = Relation(
        kind="entails",
        positions=("red", "green"),
        scope="interpretation",
        rationale="red implies green in this rubric",
        status="declared",
    )
    formal = frame.model_copy(update={"relations": (relation,)})
    # When: the chosen endpoints are composed.
    result = compose(_configuration(formal, keys), {record_id(formal): formal})
    # Then: only a selected antecedent requires its consequent.
    assert result.valid is valid


@pytest.mark.parametrize(
    ("keys", "valid"), [(("red", "green"), True), (("red", "green", "blue"), False)]
)
def test_higher_order_prohibition_checks_whole_set(
    frame: Frame,
    keys: tuple[str, ...],
    valid: bool,
) -> None:
    # Given: every pair is permitted, but the complete triple is forbidden.
    identity = record_id(frame)
    constraint = Constraint(
        kind="forbid_all",
        members=tuple(
            Option(frame_id=identity, position_key=key) for key in ("red", "green", "blue")
        ),
        rationale="the three-way combination is unavailable",
    )
    configuration = _configuration(frame, keys).model_copy(update={"constraints": (constraint,)})
    # When: composition evaluates the full set rather than pairwise compatibility.
    result = compose(configuration, {identity: frame})
    # Then: only the full antecedent triggers the prohibition.
    assert result.valid is valid


@pytest.mark.parametrize(
    ("keys", "valid"),
    [(("red",), True), (("red", "green"), False), (("red", "green", "blue"), True)],
)
def test_requirement_uses_conjunctive_antecedent(
    frame: Frame,
    keys: tuple[str, ...],
    valid: bool,
) -> None:
    # Given: red and green together require blue.
    identity = record_id(frame)
    options = tuple(Option(frame_id=identity, position_key=key) for key in ("red", "green", "blue"))
    constraint = Constraint(
        kind="requires",
        members=options[:2],
        required=options[2:],
        rationale="joint antecedent requires blue",
    )
    configuration = _configuration(frame, keys).model_copy(update={"constraints": (constraint,)})
    # When: the conjunctive requirement is composed.
    result = compose(configuration, {identity: frame})
    # Then: one antecedent alone does not trigger it.
    assert result.valid is valid


@pytest.mark.parametrize("keys", [("missing",), ("red", "red"), ()])
def test_selection_reports_invalid_keys_when_composed(frame: Frame, keys: tuple[str, ...]) -> None:
    # Given: an invalid attempt remains representable for review.
    configuration = _configuration(frame, keys)
    # When: choices are resolved against the frame.
    result = compose(configuration, {record_id(frame): frame})
    # Then: unknown, duplicate, or absent categorical choices cannot pass.
    assert not result.valid


def test_selection_rejects_multiple_positions_when_frame_is_exclusive(frame: Frame) -> None:
    # Given: exclusivity is an explicit frame commitment.
    exclusive = frame.model_copy(update={"exclusive": True})
    # When: multiple positions are chosen.
    result = compose(_configuration(exclusive, ("red", "green")), {record_id(exclusive): exclusive})
    # Then: the explicit commitment is enforced.
    assert not result.valid


def test_composition_reports_duplicate_and_missing_frames_when_referenced(frame: Frame) -> None:
    # Given: an attempt duplicates one frame and references an absent frame.
    selection = Selection(frame_id=record_id(frame), position_keys=("red",))
    missing = Selection(frame_id="f" * 64, position_keys=("red",))
    configuration = Configuration(
        name="attempt",
        selections=(selection, selection, missing),
        rationale="review invalid references",
    )
    # When: references are resolved.
    result = compose(configuration, {record_id(frame): frame})
    # Then: both independent reference failures survive in the report.
    assert len(result.violations) == 2


@pytest.mark.parametrize(
    "scenario",
    [
        (0.0, (), True),
        (1.0, (), True),
        (-0.1, (), False),
        (1.1, (), False),
        (None, (), False),
        (0.5, ("red",), False),
    ],
)
def test_continuous_selection_respects_measured_interval(
    frame: Frame,
    scenario: tuple[float | None, tuple[str, ...], bool],
) -> None:
    # Given: a continuous frame has explicit finite bounds and units.
    value, keys, valid = scenario
    axis = Axis(minimum=0.0, maximum=1.0, units="ratio", measurement="normalized score")
    continuous = frame.model_copy(update={"mode": "continuous", "axis": axis})
    selection = Selection(frame_id=record_id(continuous), position_keys=keys, axis_value=value)
    configuration = Configuration(name="measurement", selections=(selection,), rationale="sample")
    # When: a measurement is composed.
    result = compose(configuration, {record_id(continuous): continuous})
    # Then: endpoints are inclusive, and categorical or out-of-range values fail.
    assert result.valid is valid


def test_selection_rejects_nonfinite_value_when_constructed() -> None:
    # Given / When / Then: nonfinite values fail before domain composition.
    with pytest.raises(ValidationError):
        _ = Selection(frame_id="a" * 64, axis_value=float("nan"))


def test_composition_preserves_sources_when_attempt_fails(frame: Frame) -> None:
    # Given: source alternatives and their exact original records.
    configuration = _configuration(frame, ("missing",))
    originals = (canonical_bytes(frame), canonical_bytes(configuration))
    # When: an invalid attempt is composed.
    _ = compose(configuration, {record_id(frame): frame})
    # Then: the attempt never rewrites the frame or its source provenance.
    assert (canonical_bytes(frame), canonical_bytes(configuration)) == originals


def test_requirement_distinguishes_frame_identity_when_position_names_match(frame: Frame) -> None:
    # Given: two frames independently contain a red position.
    other = frame.model_copy(update={"key": "another"})
    antecedent = Option(frame_id=record_id(frame), position_key="red")
    required = Option(frame_id=record_id(other), position_key="red")
    constraint = Constraint(
        kind="requires",
        members=(antecedent,),
        required=(required,),
        rationale="both frame-specific choices are required",
    )
    configuration = _configuration(frame, ("red",)).model_copy(
        update={"constraints": (constraint,)}
    )
    # When: only the first frame's red position is selected.
    result = compose(configuration, {record_id(frame): frame, record_id(other): other})
    # Then: an unqualified shared label cannot satisfy the second reference.
    assert not result.valid


def test_constraint_reports_unknown_reference_when_antecedent_is_inactive(frame: Frame) -> None:
    # Given: a constraint contains an unknown position in an unselected frame.
    constraint = Constraint(
        kind="forbid_all",
        members=(Option(frame_id=record_id(frame), position_key="missing"),),
        rationale="invalid declaration",
    )
    configuration = Configuration(
        name="empty", selections=(), constraints=(constraint,), rationale="check declarations"
    )
    # When: the configuration is composed.
    result = compose(configuration, {record_id(frame): frame})
    # Then: invalid declarations cannot hide behind inactive antecedents.
    assert not result.valid


def test_categorical_selection_rejects_axis_value_when_keys_are_valid(frame: Frame) -> None:
    # Given: a categorical attempt mixes two distinct representations.
    selection = Selection(frame_id=record_id(frame), position_keys=("red",), axis_value=0.5)
    configuration = Configuration(name="mixed", selections=(selection,), rationale="attempt")
    # When: the attempt is composed.
    result = compose(configuration, {record_id(frame): frame})
    # Then: valid keys do not authorize an undeclared measurement.
    assert not result.valid
