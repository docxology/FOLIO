"""Small real immutable records for assessment behavior tests."""

from collections.abc import Mapping
from datetime import UTC, datetime

from folio.assessment import Assessment, Observation, Run
from folio.contracts import Hash, Record, record_id
from folio.ontology import Frame, Position, Scope
from folio.source import Anchor, Document, ParserProvenance


class Context(Record):
    document: Document
    anchor: Anchor
    frame: Frame
    run: Run
    assessment: Assessment


def make_context(*, exclusive: bool = False) -> Context:
    document = Document(
        source_sha256="a" * 64,
        text_sha256="a" * 64,
        parser=ParserProvenance(name="folio.utf8", version="1"),
    )
    anchor = Anchor(
        document_id=record_id(document), start=0, end=5, exact="claim", prefix="", suffix=""
    )
    frame = Frame(
        key="inquiry",
        version=1,
        question="How is this treated?",
        definition="A local inquiry",
        scope=Scope(
            domain="texts",
            scale="passage",
            time="present",
            population="this source",
            purpose="compare attention",
        ),
        applicability="all passages",
        rubric_version="1",
        positions=tuple(
            Position(key=key, label=key, definition=key, scope="passage", kind="model")
            for key in ("a", "b")
        ),
        mode="discrete" if exclusive else "overlapping",
        exhaustive=exclusive,
        exclusive=exclusive,
    )
    run = Run(
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(record_id(anchor), record_id(frame)),
    )
    assessment = Assessment(
        anchor_id=record_id(anchor),
        frame_id=record_id(frame),
        rubric_version="1",
        run_id=record_id(run),
        applicability="applicable",
        observations=(
            Observation(
                position_key="a", state="observed", stance="endorses", engagement="substantive"
            ),
        ),
    )
    return Context(document=document, anchor=anchor, frame=frame, run=run, assessment=assessment)


def indexed(*values: Record) -> Mapping[Hash, Record]:
    return {record_id(value): value for value in values}


def context_records(context: Context) -> Mapping[Hash, Record]:
    return indexed(context.document, context.anchor, context.frame, context.run, context.assessment)
