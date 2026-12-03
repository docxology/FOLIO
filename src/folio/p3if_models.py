"""Immutable provenance and bounded read projections for the P3IF interchange."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue

from folio._vendor.interchange_analysis import InterchangeAnalysis, InterchangeComparison
from folio._vendor.interchange_audit import InterchangeAudit
from folio._vendor.interchange_transition import InterchangeTransition
from folio.contracts import Hash, Record

type P3IFAxis = Literal["property", "process", "perspective"]
type P3IFView = Literal["property", "process", "perspective", "relationship"]
type _Count = Annotated[int, Field(ge=0)]


class P3IFCounts(Record):
    """Counts of explicitly declared nodes and sparse relationships."""

    properties: _Count
    processes: _Count
    perspectives: _Count
    relationships: _Count


class P3IFFrameBinding(Record):
    """A deterministic FOLIO frame for one nonempty P3IF dimension."""

    axis: P3IFAxis
    frame_id: Hash
    position_count: int = Field(gt=0)


class P3IFPreview(Record):
    """Summary computed from one validated local interchange file."""

    framework_id: str
    name: str
    description: str | None
    semantic_sha256: Hash
    source_sha256: Hash
    counts: P3IFCounts
    frames: tuple[P3IFFrameBinding, ...]


class P3IFImport(P3IFPreview):
    """Bind exact source bytes, a normalized graph, and deterministic frame outputs."""

    kind: Literal["p3if_import"] = "p3if_import"
    interchange_version: Literal[1] = 1
    document_id: Hash
    structure_id: Hash


class P3IFEntry(P3IFImport):
    """A retained import together with its full content address."""

    import_id: Hash


class P3IFCatalog(Record):
    """One bounded metadata page, independently of replay availability."""

    entries: tuple[P3IFEntry, ...]
    total: _Count
    offset: _Count
    next_offset: int | None


class P3IFDetail(P3IFEntry):
    """A verified graph window in an exact retained P3IF import."""

    axis: P3IFView
    items: tuple[dict[str, JsonValue], ...]
    total: _Count
    offset: _Count
    next_offset: int | None


class P3IFAnalysis(Record):
    """Public sparse-method output bound to a verified private import identity."""

    import_id: Hash
    analysis: InterchangeAnalysis


class P3IFComparison(Record):
    """Public stable-ID delta bound to both verified private import identities."""

    before_import_id: Hash
    after_import_id: Hash
    comparison: InterchangeComparison


class P3IFAudit(Record):
    """Public reproducibility output bound to two exact private import identities."""

    before_import_id: Hash
    after_import_id: Hash
    audit: InterchangeAudit


class P3IFTransition(Record):
    """Public sparse transition bound to the exact imports and its visible event window."""

    before_import_id: Hash
    after_import_id: Hash
    transition: InterchangeTransition
    total: _Count
    offset: _Count
    next_offset: int | None
