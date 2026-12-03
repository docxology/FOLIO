"""Finite provenance graph contracts with explicit terminal reference kinds."""

from typing import Literal

from pydantic import Field

from folio.contracts import Hash, Record
from folio.record_links import LinkRole, TargetKind
from folio.record_types import AnyRecord


class TraceLimits(Record):
    """Hard traversal budgets; exhaustion refuses instead of truncating evidence."""

    max_depth: int = Field(default=16, ge=0, le=16)
    max_record_nodes: int = Field(default=1000, ge=1, le=1000)
    max_edges: int = Field(default=4096, ge=0, le=4096)
    max_workspace_records: int = Field(default=10_000, ge=1, le=10_000)
    max_examined_references: int = Field(default=50_000, ge=0, le=50_000)


class ProvenanceNode(Record):
    """An exact retained record, a missing reference, or an unchecked terminal."""

    id: Hash
    target_kind: TargetKind
    depth: int = Field(ge=0)
    available: bool | None
    record: AnyRecord | None = None


class ProvenanceEdge(Record):
    """A field's declared reference and the direction used to discover it."""

    source_id: Hash
    target_id: Hash
    field: str
    role: LinkRole
    target_kind: TargetKind
    direction: Literal["forward", "reverse"]


class ProvenanceTrace(Record):
    """A complete bounded reference traversal, without source-integrity certification."""

    kind: Literal["provenance_trace"] = "provenance_trace"
    root_id: Hash
    nodes: tuple[ProvenanceNode, ...]
    edges: tuple[ProvenanceEdge, ...]
    limits: TraceLimits
    integrity_checked: Literal[False] = False
