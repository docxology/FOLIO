"""Pure integrity checks for operation graphs and independent review records."""

from collections.abc import Mapping
from typing import assert_never

from folio.assessment import Run
from folio.composition import Option
from folio.contracts import FolioError, Hash, Record
from folio.ontology import Frame, validate_frame_revision
from folio.operation_models import FrameOperation, FrameOperationReview


def _frames(
    identities: tuple[Hash, ...], records: Mapping[Hash, Record]
) -> tuple[Mapping[Hash, Frame], tuple[str, ...]]:
    frames: dict[Hash, Frame] = {}
    failures: list[str] = []
    for identity in identities:
        record = records.get(identity)
        match record:
            case Frame() as frame:
                frames[identity] = frame
            case Record() | None:
                failures.append("operation frame is missing or has the wrong kind")
            case _:
                assert_never(record)
    if len({frame.key for frame in frames.values()}) != len(frames):
        failures.append("operation input and output sets each require distinct frame keys")
    return frames, tuple(failures)


def _options(frames: Mapping[Hash, Frame]) -> frozenset[Option]:
    return frozenset(
        Option(frame_id=identity, position_key=position.key)
        for identity, frame in frames.items()
        for position in frame.positions
    )


def _output_revisions(
    inputs: Mapping[Hash, Frame], outputs: Mapping[Hash, Frame], records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    failures: list[str] = []
    for output_id, output in outputs.items():
        try:
            validate_frame_revision(output, records)
        except FolioError as error:
            failures.append(str(error))
        previous = tuple(
            (identity, frame) for identity, frame in inputs.items() if frame.key == output.key
        )
        if previous:
            parent_id, parent = previous[0]
            if output.revision_of != parent_id or output.version != parent.version + 1:
                failures.append("same-key outputs require the input's exact next revision")
        else:
            if output.version != 1 or output.revision_of is not None:
                failures.append("new output keys require an original version 1 frame")
            for identity, record in records.items():
                match record:
                    case Frame() if record.key == output.key and record.version == 1:
                        if identity != output_id:
                            failures.append("new output key reuses an existing frame key")
                    case Record():
                        pass
                    case _:
                        assert_never(record)
    return tuple(failures)


def _run_failures(operation: FrameOperation, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    if operation.run_id is None:
        return ()
    run = records.get(operation.run_id)
    match run:
        case Run() as run:
            if frozenset(run.input_ids) != frozenset(operation.input_frame_ids):
                return ("operation run must record the exact semantic input frame IDs",)
            return ()
        case Record() | None:
            return ("operation run is missing or has the wrong kind",)
        case _:
            assert_never(run)


def validate_operation_references(
    operation: FrameOperation, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    """Require complete explicit mappings and preserve exact input/output ancestry."""
    inputs, input_failures = _frames(operation.input_frame_ids, records)
    outputs, output_failures = _frames(operation.output_frame_ids, records)
    failures = [*input_failures, *output_failures, *_run_failures(operation, records)]
    match operation.action:
        case "relation":
            relation = operation.relation
            if relation is not None:
                if {item.frame_id for item in relation.endpoints} != set(operation.input_frame_ids):
                    failures.append("relation input frames must exactly match its scoped endpoints")
                if not set(relation.endpoints) <= _options(inputs):
                    failures.append("relation proposal contains an unknown qualified endpoint")
        case "merge" | "split" | "transform":
            sources = frozenset(item.source for item in operation.position_mappings)
            targets = frozenset(item.target for item in operation.position_mappings)
            if sources != _options(inputs):
                failures.append(
                    "position mappings must cover every input position exactly by identity"
                )
            if targets != _options(outputs):
                failures.append(
                    "position mappings must cover every output position exactly by identity"
                )
            failures.extend(_output_revisions(inputs, outputs, records))
        case _:
            assert_never(operation.action)
    return tuple(dict.fromkeys(failures))


def validate_operation_review_references(
    review: FrameOperationReview, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    """Resolve the reviewed proposal without treating a decision as enforcement."""
    operation = records.get(review.operation_id)
    match operation:
        case FrameOperation() as operation:
            if review.reviewed_at < operation.authored_at:
                return ("operation review cannot predate the proposal",)
            return ()
        case Record() | None:
            return ("review operation is missing or has the wrong kind",)
        case _:
            assert_never(operation)
