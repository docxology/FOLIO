"""Derivations publish actual frames only after the complete graph is valid."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.assessment import Run
from folio.composition import Option
from folio.contracts import FolioError, record_id
from folio.ontology import Frame
from folio.operation_models import DerivationAction, DerivationSpec, FrameOperation, PositionMapping
from folio.operations import derive_frames
from folio.records import verify_workspace
from tests.domain_fixtures import AUTHORED_AT, derivation_fixture, frame


@pytest.mark.parametrize("action", ["merge", "split", "transform"])
def test_derivation_preserves_actual_outputs_when_graph_is_valid(
    tmp_path: Path, action: DerivationAction
) -> None:
    # Given: caller-defined output frames and full qualified position mappings.
    store, spec = derivation_fixture(tmp_path, action)
    original = tuple(store.iter_record_bytes())
    # When: the requested derivation is published.
    receipt = derive_frames(store, spec)
    # Then: every actual output and original input remains available, with shared integrity.
    assert receipt.output_frames == spec.output_frames
    assert receipt.operation.output_frame_ids == tuple(
        record_id(item) for item in spec.output_frames
    )
    assert all(
        store.get_record(identity, Frame) == item
        for identity, item in zip(receipt.output_frame_ids, spec.output_frames, strict=True)
    )
    assert all(item in tuple(store.iter_record_bytes()) for item in original)
    assert verify_workspace(store) == ()


@pytest.mark.parametrize("action", ["merge", "split", "transform"])
def test_derivation_rejects_incomplete_mapping_before_any_write(
    tmp_path: Path, action: DerivationAction
) -> None:
    # Given: one declared input/output position has no correspondence.
    store, spec = derivation_fixture(tmp_path, action)
    invalid = DerivationSpec.model_validate(spec.model_dump() | {"position_mappings": ()})
    original = tuple(store.iter_record_bytes())
    # When / Then: validation of the complete batch leaves the store byte-identical.
    with pytest.raises(FolioError):
        _ = derive_frames(store, invalid)
    assert tuple(store.iter_record_bytes()) == original


@pytest.mark.parametrize("action", ["merge", "split", "transform"])
def test_derivation_rejects_wrong_arity_before_any_write(
    tmp_path: Path, action: DerivationAction
) -> None:
    # Given: an otherwise parsed request omits its required output definitions.
    store, spec = derivation_fixture(tmp_path, action)
    invalid = DerivationSpec.model_validate(spec.model_dump() | {"output_frames": ()})
    original = tuple(store.iter_record_bytes())
    # When / Then: action shape validation runs before publication begins.
    with pytest.raises(ValidationError):
        _ = derive_frames(store, invalid)
    assert tuple(store.iter_record_bytes()) == original


def test_transform_requires_exact_next_revision_when_key_is_preserved(tmp_path: Path) -> None:
    # Given: a transform attempts to skip a same-key version.
    store, spec = derivation_fixture(tmp_path, "transform")
    output = Frame.model_validate(spec.output_frames[0].model_dump() | {"version": 3})
    mappings = tuple(
        PositionMapping(
            source=item.source,
            target=Option(frame_id=record_id(output), position_key=item.target.position_key),
        )
        for item in spec.position_mappings
    )
    invalid = DerivationSpec.model_validate(
        spec.model_dump() | {"output_frames": (output,), "position_mappings": mappings}
    )
    original = tuple(store.iter_record_bytes())
    # When / Then: legacy permissive version gaps cannot enter a new derivation.
    with pytest.raises(FolioError):
        _ = derive_frames(store, invalid)
    assert tuple(store.iter_record_bytes()) == original


def test_transform_preserves_revision_parent_when_published(tmp_path: Path) -> None:
    # Given: a same-key transform is authored against an exact immutable predecessor.
    store, spec = derivation_fixture(tmp_path, "transform")
    # When: the revision is published.
    receipt = derive_frames(store, spec)
    # Then: the next frame records both the retained key and exact parent identity.
    output = receipt.output_frames[0]
    assert (output.key, output.version, output.revision_of) == ("one", 2, spec.input_frame_ids[0])


def test_derivation_rejects_reused_output_key_when_existing_frame_is_unrelated(
    tmp_path: Path,
) -> None:
    # Given: an output reuses an existing independently defined original key.
    store, spec = derivation_fixture(tmp_path, "merge")
    existing = Frame.model_validate(frame("merged").model_dump() | {"definition": "unrelated"})
    _ = store.put_record(existing)
    original = tuple(store.iter_record_bytes())
    # When / Then: a new-key output cannot silently replace an earlier frame identity.
    with pytest.raises(FolioError):
        _ = derive_frames(store, spec)
    assert tuple(store.iter_record_bytes()) == original


def test_derivation_rejects_duplicate_output_keys_when_records_differ(tmp_path: Path) -> None:
    # Given: split outputs collide on their stable key while differing in content.
    store, spec = derivation_fixture(tmp_path, "split")
    repeated = Frame.model_validate(
        spec.output_frames[1].model_dump() | {"key": spec.output_frames[0].key}
    )
    invalid = DerivationSpec.model_validate(
        spec.model_dump() | {"output_frames": (spec.output_frames[0], repeated)}
    )
    original = tuple(store.iter_record_bytes())
    # When / Then: ambiguous output lineage fails before any frame is appended.
    with pytest.raises(FolioError):
        _ = derive_frames(store, invalid)
    assert tuple(store.iter_record_bytes()) == original


def test_derivation_rejects_wrong_run_inputs_when_outputs_are_listed(tmp_path: Path) -> None:
    # Given: execution provenance improperly calls an output a semantic input.
    store, spec = derivation_fixture(tmp_path, "merge")
    run = Run(
        created_at=AUTHORED_AT,
        assessor="researcher",
        adapter="manual",
        adapter_version="1",
        input_ids=tuple(record_id(item) for item in spec.output_frames),
    )
    run_id = store.put_record(run)
    invalid = DerivationSpec.model_validate(spec.model_dump() | {"run_id": run_id})
    original = tuple(store.iter_record_bytes())
    # When / Then: exact input binding prevents fabricated execution provenance.
    with pytest.raises(FolioError):
        _ = derive_frames(store, invalid)
    assert tuple(store.iter_record_bytes()) == original


def test_derivation_accepts_run_when_inputs_match_exactly(tmp_path: Path) -> None:
    # Given: a recorded run names exactly the immutable inputs being transformed.
    store, spec = derivation_fixture(tmp_path, "merge")
    run = Run(
        created_at=AUTHORED_AT,
        assessor="researcher",
        adapter="manual",
        adapter_version="1",
        input_ids=spec.input_frame_ids,
    )
    run_id = store.put_record(run)
    bound = DerivationSpec.model_validate(spec.model_dump() | {"run_id": run_id})
    # When: derivation publishes the validated batch.
    receipt = derive_frames(store, bound)
    # Then: the operation retains that exact attributable run.
    assert store.get_record(receipt.operation_id, FrameOperation).run_id == run_id


def test_derivation_rejects_unknown_qualified_mapping_endpoint(tmp_path: Path) -> None:
    # Given: one input endpoint references the correct position name in an absent frame.
    store, spec = derivation_fixture(tmp_path, "transform")
    invalid_mapping = PositionMapping(
        source=Option(frame_id="f" * 64, position_key="a"), target=spec.position_mappings[0].target
    )
    invalid = DerivationSpec.model_validate(
        spec.model_dump() | {"position_mappings": (invalid_mapping, *spec.position_mappings[1:])}
    )
    original = tuple(store.iter_record_bytes())
    # When / Then: matching names cannot substitute for the exact input frame identity.
    with pytest.raises(FolioError):
        _ = derive_frames(store, invalid)
    assert tuple(store.iter_record_bytes()) == original
