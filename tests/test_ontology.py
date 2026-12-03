"""Behavioral contracts for scoped frame definitions and ancestry."""

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError, record_id
from folio.ontology import Axis, Frame, Position, Relation, Scope, validate_frame_revision


@pytest.fixture
def scope() -> Scope:
    return Scope(
        domain="color",
        scale="surface",
        time="now",
        population="samples",
        purpose="classification",
        boundaries=("visible light",),
    )


@pytest.fixture
def frame(scope: Scope) -> Frame:
    positions = tuple(
        Position(
            key=key, label=key, definition=f"The {key} category", scope="samples", kind="model"
        )
        for key in ("red", "green", "blue")
    )
    return Frame(
        key="colors",
        version=1,
        question="Which color?",
        definition="Visible colors",
        scope=scope,
        applicability="Opaque samples",
        rubric_version="1",
        positions=positions,
        mode="overlapping",
    )


@pytest.mark.parametrize("field", ["domain", "scale", "time", "population", "purpose"])
def test_scope_rejects_missing_context_when_text_is_blank(scope: Scope, field: str) -> None:
    # Given: a scope with one omitted contextual dimension.
    data = scope.model_dump() | {field: " "}
    # When / Then: the boundary rejects a silently global scope.
    with pytest.raises(ValidationError):
        _ = Scope.model_validate(data)


@pytest.mark.parametrize("missing", ["universe", "logic"])
def test_formal_relation_requires_premises_when_declared(missing: str) -> None:
    # Given: a formal assertion with one absent premise.
    data = {
        "kind": "complement",
        "positions": ("red", "other"),
        "scope": "samples",
        "universe": "sample colors",
        "logic": "classical",
        "rationale": "negation",
    }
    del data[missing]
    # When / Then: complement cannot be asserted from a label alone.
    with pytest.raises(ValidationError):
        _ = Relation.model_validate(data)


def test_complement_rejects_three_endpoints_when_universe_is_explicit() -> None:
    # Given / When / Then: a complement is binary even with formal premises.
    with pytest.raises(ValidationError):
        _ = Relation(
            kind="complement",
            positions=("red", "green", "blue"),
            scope="samples",
            universe="sample colors",
            logic="classical",
            rationale="purported partition",
        )


def test_blakean_relation_accepts_nonexclusive_tension_when_no_logic_is_claimed() -> None:
    # Given / When: a productive opposition is recorded descriptively.
    relation = Relation(
        kind="blakean_contrary",
        positions=("reason", "energy"),
        scope="interpretation",
        rationale="productive tension",
    )
    # Then: no formal negation or exclusion is fabricated.
    assert relation.universe is None
    assert relation.logic is None


def test_frame_preserves_open_partition_when_complement_is_local(frame: Frame) -> None:
    # Given: an explicit complement within a local universe.
    relation = Relation(
        kind="complement",
        positions=("red", "green"),
        scope="binary samples",
        universe="red-or-green samples",
        logic="classical",
        rationale="partition",
    )
    # When: the frame incorporates the relation.
    result = Frame.model_validate(frame.model_dump() | {"relations": (relation,)})
    # Then: relation metadata does not silently change the frame's partition flags.
    assert (result.exhaustive, result.exclusive) == (False, False)


def test_frame_rejects_duplicate_position_keys_when_labels_differ(frame: Frame) -> None:
    # Given: two distinct descriptions collide on their reference key.
    duplicate = frame.positions[0].model_copy(update={"label": "another description"})
    # When / Then: endpoint resolution cannot become ambiguous.
    with pytest.raises(ValidationError):
        _ = Frame.model_validate(frame.model_dump() | {"positions": (*frame.positions, duplicate)})


def test_frame_rejects_unknown_endpoint_when_relation_is_proposed(frame: Frame) -> None:
    # Given: even a proposed relation must reference existing positions.
    relation = Relation(
        kind="compatible",
        positions=("red", "missing"),
        scope="samples",
        rationale="potential compatibility",
    )
    # When / Then: unresolved references are refused at the boundary.
    with pytest.raises(ValidationError):
        _ = Frame.model_validate(frame.model_dump() | {"relations": (relation,)})


@pytest.mark.parametrize(
    ("minimum", "maximum"), [(1.0, 1.0), (2.0, 1.0), (float("nan"), 1.0), (0.0, float("inf"))]
)
def test_axis_rejects_malformed_bounds_when_constructed(minimum: float, maximum: float) -> None:
    # Given / When / Then: an axis must define a finite, nondegenerate interval.
    with pytest.raises(ValidationError):
        _ = Axis(minimum=minimum, maximum=maximum, units="ratio", measurement="normalized score")


def test_axis_rejects_missing_units_when_constructed() -> None:
    # Given / When / Then: a number without units is not a measured axis.
    with pytest.raises(ValidationError):
        _ = Axis(minimum=0.0, maximum=1.0, units=" ", measurement="normalized score")


def test_continuous_frame_requires_axis_when_constructed(frame: Frame) -> None:
    # Given / When / Then: changing mode alone cannot invent an axis.
    with pytest.raises(ValidationError):
        _ = Frame.model_validate(frame.model_dump() | {"mode": "continuous"})


def test_categorical_frame_rejects_axis_when_constructed(frame: Frame) -> None:
    # Given: a measured axis on a categorical frame.
    axis = Axis(minimum=0.0, maximum=1.0, units="ratio", measurement="normalized score")
    # When / Then: the two selection representations cannot be conflated.
    with pytest.raises(ValidationError):
        _ = Frame.model_validate(frame.model_dump() | {"axis": axis})


@pytest.mark.parametrize("version", [0, -1])
def test_frame_rejects_invalid_version_when_parsed(frame: Frame, version: int) -> None:
    # Given / When / Then: frame versions begin at one.
    with pytest.raises(ValidationError):
        _ = Frame.model_validate(frame.model_dump() | {"version": version})


def test_revision_rejects_missing_predecessor_when_resolved(frame: Frame) -> None:
    # Given: a revision points to an unavailable immutable record.
    revision = frame.model_copy(update={"version": 2, "revision_of": "a" * 64})
    # When / Then: unresolved ancestry never passes as an original version.
    with pytest.raises(FolioError):
        validate_frame_revision(revision, {})


def test_revision_rejects_nonframe_predecessor_when_resolved(frame: Frame, scope: Scope) -> None:
    # Given: a valid content ID identifies the wrong record type.
    identity = record_id(scope)
    revision = frame.model_copy(update={"version": 2, "revision_of": identity})
    # When / Then: record existence alone does not establish frame ancestry.
    with pytest.raises(FolioError):
        validate_frame_revision(revision, {identity: scope})


@pytest.mark.parametrize("version", [1, 0])
def test_revision_rejects_nonincreasing_version_when_resolved(frame: Frame, version: int) -> None:
    # Given: a revision repeats or precedes its recorded version.
    identity = record_id(frame)
    revision = frame.model_copy(update={"version": version, "revision_of": identity})
    # When / Then: the ancestry validator independently enforces monotonicity.
    with pytest.raises(FolioError):
        validate_frame_revision(revision, {identity: frame})


def test_revision_rejects_changed_key_when_resolved(frame: Frame) -> None:
    # Given: a purported revision changes the stable frame name.
    identity = record_id(frame)
    revision = frame.model_copy(update={"key": "another", "version": 2, "revision_of": identity})
    # When / Then: a different frame needs its own identity lineage.
    with pytest.raises(FolioError):
        validate_frame_revision(revision, {identity: frame})


def test_original_rejects_later_version_when_predecessor_is_absent(frame: Frame) -> None:
    # Given: a later version has no ancestry reference.
    revision = frame.model_copy(update={"version": 2})
    # When / Then: the original version cannot masquerade as a later revision.
    with pytest.raises(FolioError):
        validate_frame_revision(revision, {})


def test_revision_accepts_increasing_version_when_lineage_matches(frame: Frame) -> None:
    # Given: a same-key revision identifies its earlier immutable record.
    identity = record_id(frame)
    revision = frame.model_copy(update={"version": 3, "revision_of": identity})
    # When: the ancestry is resolved.
    result = validate_frame_revision(revision, {identity: frame})
    # Then: version gaps are allowed while monotonicity is preserved.
    assert result is None
