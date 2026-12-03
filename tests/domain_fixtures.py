"""Small real source and frame fixtures shared by additive domain tests."""

from datetime import UTC, datetime
from pathlib import Path
from typing import assert_never

from folio.composition import Option
from folio.contracts import Hash, record_id
from folio.inquiry_models import InquirySpec
from folio.ontology import Frame, Position, Scope
from folio.operation_models import DerivationAction, DerivationSpec, PositionMapping
from folio.source import ingest, make_anchor
from folio.storage import Store

AUTHORED_AT = datetime(2026, 11, 6, tzinfo=UTC)


def frame(key: str = "one", positions: tuple[str, ...] = ("a", "b")) -> Frame:
    return Frame(
        key=key,
        version=1,
        question=f"Which {key}?",
        definition=f"Caller-defined {key}",
        scope=Scope(
            domain="inquiry", scale="sample", time="now", population="texts", purpose="study"
        ),
        applicability="explicit sample",
        rubric_version="1",
        positions=tuple(
            Position(key=item, label=item, definition=item, scope="sample", kind="model")
            for item in positions
        ),
        mode="overlapping",
    )


def inquiry_fixture(path: Path) -> tuple[Store, InquirySpec]:
    store = Store(path / "workspace")
    source = path / "sample.txt"
    _ = source.write_text("first second", encoding="utf-8")
    document_id, _ = ingest(source, store)
    anchor_id, _ = make_anchor(store, document_id, 0, 5)
    item = frame()
    frame_id = store.put_record(item)
    return store, InquirySpec(
        key="sample",
        version=1,
        name="sample inquiry",
        question="What is present?",
        definition="A bounded test inquiry",
        scope=item.scope,
        document_ids=(document_id,),
        anchor_ids=(anchor_id,),
        frame_ids=(frame_id,),
        rationale="inspect explicit material",
    )


def store_frames(store: Store, frames: tuple[Frame, ...]) -> tuple[Hash, ...]:
    return tuple(store.put_record(item) for item in frames)


def next_frame(item: Frame) -> Frame:
    return Frame.model_validate(
        item.model_dump()
        | {"version": item.version + 1, "revision_of": record_id(item), "definition": "revised"}
    )


def derivation_fixture(path: Path, action: DerivationAction) -> tuple[Store, DerivationSpec]:
    store = Store(path / "workspace")
    source = frame()
    match action:
        case "merge":
            inputs, outputs = (source, frame("two")), (frame("merged"),)
        case "split":
            inputs, outputs = (source,), (frame("part-one"), frame("part-two"))
        case "transform":
            inputs, outputs = (source,), (next_frame(source),)
        case _:
            assert_never(action)
    identities = store_frames(store, inputs)
    mappings = tuple(
        PositionMapping(
            source=Option(frame_id=record_id(item), position_key=position.key),
            target=Option(frame_id=record_id(output), position_key=position.key),
        )
        for item in inputs
        for position in item.positions
        for output in outputs
    )
    return store, DerivationSpec(
        action=action,
        input_frame_ids=identities,
        output_frames=outputs,
        position_mappings=mappings,
        assumptions=("caller-defined correspondence",),
        rationale="explicitly authored derivation",
        proposer="researcher",
        authored_at=AUTHORED_AT,
    )
