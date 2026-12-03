"""Typed graph traversal keeps creators, reviews, terminals, and hard limits explicit."""

from collections.abc import Mapping

import pytest

from folio.assessment import Run
from folio.contracts import FolioError, Hash, record_id
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.provenance import trace_provenance
from folio.record_types import AnyRecord
from folio.trace_models import TraceLimits
from tests.assessment_fixtures import make_context
from tests.domain_fixtures import AUTHORED_AT, frame


def _indexed(*records: AnyRecord) -> Mapping[Hash, AnyRecord]:
    return {record_id(record): record for record in records}


def test_trace_when_output_is_root_finds_creator_and_independent_review() -> None:
    # Given
    source, output = frame("input"), frame("output")
    operation = FrameOperation(
        action="transform",
        input_frame_ids=(record_id(source),),
        output_frame_ids=(record_id(output),),
        rationale="explicit transformation",
        proposer="reader",
        authored_at=AUTHORED_AT,
    )
    review = FrameOperationReview(
        operation_id=record_id(operation),
        decision="accepted",
        reviewer="editor",
        rationale="reviewed",
        reviewed_at=AUTHORED_AT,
    )
    records = _indexed(source, output, operation, review)
    # When
    trace = trace_provenance(records, record_id(output))
    # Then
    assert {node.id for node in trace.nodes} == set(records)
    assert {(edge.role, edge.direction) for edge in trace.edges} >= {
        ("derivation_output", "reverse"),
        ("review_target", "reverse"),
        ("semantic_input", "forward"),
    }
    assert trace.integrity_checked is False


def test_trace_when_terminals_share_hash_keeps_kinds_and_missing_records_separate() -> None:
    # Given
    context = make_context()
    run = context.run.model_copy(
        update={
            "input_ids": (record_id(context.document), "f" * 64),
            "prompt_sha256": "f" * 64,
            "retrieval_snapshot": "f" * 64,
        }
    )
    # When
    trace = trace_provenance(_indexed(context.document, run), record_id(run))
    # Then
    nodes = {(node.target_kind, node.id): node for node in trace.nodes}
    assert nodes[("record", "f" * 64)].available is False
    assert nodes[("fingerprint", "f" * 64)].available is None
    assert nodes[("source_blob", context.document.source_sha256)].available is None
    assert nodes[("text_blob", context.document.text_sha256)].available is None


@pytest.mark.parametrize(
    "limits", [TraceLimits(max_depth=0), TraceLimits(max_record_nodes=1), TraceLimits(max_edges=0)]
)
def test_trace_when_budget_exceeded_refuses_whole_graph(limits: TraceLimits) -> None:
    # Given
    context = make_context()
    records = _indexed(context.run, context.anchor, context.frame, context.document)
    # When / Then
    with pytest.raises(FolioError, match="trace limit"):
        _ = trace_provenance(records, record_id(context.run), limits)


def test_trace_when_shared_dependencies_repeat_counts_nodes_once() -> None:
    # Given
    context = make_context()
    run = context.run.model_copy(
        update={"input_ids": (record_id(context.anchor), record_id(context.document))}
    )
    records = _indexed(run, context.anchor, context.document)
    # When
    trace = trace_provenance(records, record_id(run), TraceLimits(max_record_nodes=3))
    # Then
    assert len([node for node in trace.nodes if node.target_kind == "record"]) == 3
    assert len([edge for edge in trace.edges if edge.target_id == record_id(context.document)]) == 2


def test_trace_when_reference_cycle_exists_finishes_without_certifying_integrity() -> None:
    # Given: this raw model mapping intentionally has keys that cannot be valid content IDs.
    first = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=("b" * 64,),
    )
    second = first.model_copy(update={"input_ids": ("a" * 64,)})
    records: Mapping[Hash, AnyRecord] = {"a" * 64: first, "b" * 64: second}
    # When
    trace = trace_provenance(records, "a" * 64, TraceLimits(max_record_nodes=2, max_edges=2))
    # Then
    assert len(trace.nodes) == len(trace.edges) == 2
    assert trace.integrity_checked is False


@pytest.mark.parametrize(
    "limits", [TraceLimits(max_workspace_records=1), TraceLimits(max_examined_references=1)]
)
def test_trace_when_reverse_index_input_budget_exceeded_refuses(limits: TraceLimits) -> None:
    # Given
    context = make_context()
    records = _indexed(context.document, context.frame)
    # When / Then
    with pytest.raises(FolioError, match="provenance input limit"):
        _ = trace_provenance(records, record_id(context.frame), limits)
