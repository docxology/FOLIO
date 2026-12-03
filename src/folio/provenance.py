"""Pure finite traversal of typed references and accountable reverse provenance."""

from collections import deque
from collections.abc import Mapping
from typing import Final, Literal

from folio.contracts import FolioError, Hash
from folio.record_links import RecordLink, TargetKind, record_links
from folio.record_types import AnyRecord
from folio.trace_models import (
    ProvenanceEdge,
    ProvenanceNode,
    ProvenanceTrace,
    TraceLimits,
)

_DEFAULT_LIMITS: Final = TraceLimits()


def _reverse_links(
    records: Mapping[Hash, AnyRecord],
    limits: TraceLimits,
) -> Mapping[Hash, tuple[tuple[Hash, RecordLink], ...]]:
    if len(records) > limits.max_workspace_records:
        message = "workspace records exceed the provenance input limit"
        raise FolioError(message)
    reverse: dict[Hash, list[tuple[Hash, RecordLink]]] = {}
    examined = 0
    for identity in sorted(records):
        links = record_links(records[identity])
        examined += len(links)
        if examined > limits.max_examined_references:
            message = "examined references exceed the provenance input limit"
            raise FolioError(message)
        for link in links:
            if link.target_kind == "record" and link.role in {
                "review_target",
                "derivation_output",
                "revision_predecessor",
            }:
                reverse.setdefault(link.target_id, []).append((identity, link))
    return {identity: tuple(links) for identity, links in reverse.items()}


def trace_provenance(
    records: Mapping[Hash, AnyRecord], root_id: Hash, limits: TraceLimits = _DEFAULT_LIMITS
) -> ProvenanceTrace:
    """Trace all forward links plus reverse reviews, creators, and revisions.

    Blob and fingerprint references remain unchecked terminals. Missing retained
    records remain visible. A graph exceeding any budget produces no partial trace.
    """
    reverse = _reverse_links(records, limits)
    root = records.get(root_id)
    nodes = {
        ("record", root_id): ProvenanceNode(
            id=root_id, target_kind="record", depth=0, available=root is not None, record=root
        )
    }
    edges: list[ProvenanceEdge] = []
    seen_edges: set[tuple[Hash, str, Hash, TargetKind]] = set()
    pending = deque([(root_id, 0)])
    record_nodes = 1
    while pending:
        identity, depth = pending.popleft()
        record = records.get(identity)
        outgoing: tuple[tuple[Hash, RecordLink, Literal["forward", "reverse"]], ...] = (
            tuple((identity, link, "forward") for link in record_links(record)) if record else ()
        )
        incoming: tuple[tuple[Hash, RecordLink, Literal["forward", "reverse"]], ...] = tuple(
            (owner, link, "reverse") for owner, link in reverse.get(identity, ())
        )
        for owner, link, direction in (*outgoing, *incoming):
            edge_key = (owner, link.field, link.target_id, link.target_kind)
            if edge_key in seen_edges:
                continue
            if len(edges) >= limits.max_edges:
                message = "provenance edges exceed the trace limit"
                raise FolioError(message)
            seen_edges.add(edge_key)
            edges.append(
                ProvenanceEdge(
                    source_id=owner,
                    target_id=link.target_id,
                    field=link.field,
                    role=link.role,
                    target_kind=link.target_kind,
                    direction=direction,
                )
            )
            target_id = link.target_id if direction == "forward" else owner
            target_kind = link.target_kind if direction == "forward" else "record"
            node_key = (target_kind, target_id)
            if node_key in nodes:
                continue
            next_depth = depth + 1
            if next_depth > limits.max_depth:
                message = "provenance depth exceeds the trace limit"
                raise FolioError(message)
            target = records.get(target_id) if target_kind == "record" else None
            if target_kind == "record":
                record_nodes += 1
                if record_nodes > limits.max_record_nodes:
                    message = "provenance record nodes exceed the trace limit"
                    raise FolioError(message)
                pending.append((target_id, next_depth))
            nodes[node_key] = ProvenanceNode(
                id=target_id,
                target_kind=target_kind,
                depth=next_depth,
                available=target is not None if target_kind == "record" else None,
                record=target,
            )
    return ProvenanceTrace(
        root_id=root_id, nodes=tuple(nodes.values()), edges=tuple(edges), limits=limits
    )
