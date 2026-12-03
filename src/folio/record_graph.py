"""Dependency ordering for immutable records, separate from freshness semantics."""

from collections.abc import Mapping
from graphlib import CycleError, TopologicalSorter

from folio.contracts import FolioError, Hash
from folio.record_links import record_links
from folio.record_types import AnyRecord


def required_records(record: AnyRecord) -> frozenset[Hash]:
    """Follow every required record link; blobs and fingerprints are terminal."""
    return frozenset(
        link.target_id for link in record_links(record) if link.target_kind == "record"
    )


def dependency_order(
    records: Mapping[Hash, AnyRecord], root_ids: tuple[Hash, ...]
) -> tuple[Hash, ...]:
    """Order a finite reference closure before publication, exposing missing nodes.

    Role distinctions belong to freshness and provenance readers. Every required
    record reference constrains publication, including lineage and outputs.
    """
    graph: dict[Hash, frozenset[Hash]] = {}
    pending = list(root_ids)
    while pending:
        identity = pending.pop()
        if identity in graph:
            continue
        record = records.get(identity)
        dependencies = required_records(record) if record is not None else frozenset[Hash]()
        graph[identity] = dependencies
        pending.extend(sorted(dependencies.difference(graph)))
    try:
        return tuple(TopologicalSorter(graph).static_order())
    except CycleError as error:
        message = "Record dependency closure contains a cycle"
        raise FolioError(message) from error
