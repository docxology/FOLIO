"""Local P3IF intake, graph browsing, and explicit composition over retained records."""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from time import monotonic
from typing import Final

from pydantic import JsonValue, TypeAdapter, ValidationError

from folio._vendor.interchange_analysis import analyze_interchange, compare_interchange
from folio._vendor.interchange_audit import audit_interchange
from folio._vendor.interchange_transition import transition_interchange
from folio._vendor.p3if_interchange import (
    MAX_RELATIONSHIPS,
    Identity,
    Interchange,
    InterchangeError,
    InterchangePerspective,
    InterchangeRelationship,
    canonical_bytes,
    load_interchange,
)
from folio.bounded_records import RECORD_READ_LIMITS, admit_record_append, load_bounded_records
from folio.composition import Configuration, Selection
from folio.contracts import FolioError, Hash, record_id
from folio.extraction_models import DEFAULT_INGEST_LIMITS, SourceStructure
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_search import LIVE_SOURCE_BUDGET
from folio.ontology import Frame
from folio.p3if_models import (
    P3IFAnalysis,
    P3IFAudit,
    P3IFCatalog,
    P3IFComparison,
    P3IFDetail,
    P3IFEntry,
    P3IFImport,
    P3IFPreview,
    P3IFTransition,
    P3IFView,
)
from folio.p3if_projection import (
    MAX_P3IF_FRAME_POSITIONS,
    P3IFPattern,
    P3IFProjection,
    project_p3if,
)
from folio.record_types import AnyRecord
from folio.record_validation import RecordValidation
from folio.records import RecordWriteLimits, put_prepared_records
from folio.source_models import Document
from folio.source_parsers import parse_source
from folio.source_verification import SourceUnavailableError, SourceVerification
from folio.storage import Store, digest_filename

_PAGE: Final = 24
_TRANSITION_PAGE: Final = 256
MAX_P3IF_TRANSITION_OFFSET: Final = 2 * (MAX_P3IF_FRAME_POSITIONS + MAX_RELATIONSHIPS) + 1
_REPLAY_SECONDS: Final = 10.0
MAX_P3IF_QUERY: Final = 200
MAX_P3IF_FRAMEWORK_ID: Final = 256
_ITEM: Final = TypeAdapter(dict[str, JsonValue])
_FRAMEWORK_ID: Final = TypeAdapter(Identity)


def _limits() -> RecordWriteLimits:
    return RecordWriteLimits(
        max_records=INSPECTION_LIMITS.workspace_records,
        source_reads=LIVE_SOURCE_BUDGET,
        deadline=monotonic() + _REPLAY_SECONDS,
    )


def _entry(identity: Hash, item: P3IFImport) -> P3IFEntry:
    return P3IFEntry.model_validate({**item.model_dump(), "import_id": identity})


def preview_p3if(_store: Store, data: bytes) -> P3IFPreview:
    """Compute the exact intake receipt without opening or writing workspace objects."""
    return project_p3if(data).summary


def _prepare_import(
    store: Store,
    data: bytes,
    projection: P3IFProjection,
    retained: Mapping[Hash, AnyRecord],
) -> tuple[AnyRecord, ...]:
    extracted = parse_source(data, ".txt", DEFAULT_INGEST_LIMITS)
    digest = projection.summary.source_sha256
    document = Document(source_sha256=digest, text_sha256=digest, parser=extracted.parser)
    document_id = record_id(document)
    structure = SourceStructure(
        document_id=document_id,
        parser=extracted.parser,
        regions=extracted.regions,
        limitations=extracted.limitations,
    )
    item = P3IFImport.model_validate(
        {
            **projection.summary.model_dump(),
            "document_id": document_id,
            "structure_id": record_id(structure),
        }
    )
    candidates = (document, structure, *projection.frames, item)
    added = [value for value in candidates if record_id(value) not in retained]
    if len(retained) + len(added) > INSPECTION_LIMITS.workspace_records:
        message = "P3IF import would exceed the workspace record budget"
        raise FolioError(message)
    retained_positions = sum(
        len(record.positions) for record in retained.values() if isinstance(record, Frame)
    )
    new_positions = sum(len(record.positions) for record in added if isinstance(record, Frame))
    if retained_positions + new_positions > INSPECTION_LIMITS.workspace_positions:
        message = "P3IF import would exceed the workspace frame-position budget"
        raise FolioError(message)
    admit_record_append(retained, candidates)
    # Store publishes each immutable object once. A failed I/O leaves a reusable prefix.
    _ = store.put_blob(data, area="sources")
    _ = store.put_blob(data, area="texts")
    return candidates


def import_p3if(store: Store, data: bytes) -> P3IFEntry:
    """Retain exact source bytes and the verified projection as one idempotent graph."""
    projection = project_p3if(data)
    identities = put_prepared_records(
        partial(_prepare_import, store, data, projection), store, limits=_limits()
    )
    identity = identities[-1]
    return _entry(identity, store.get_record(identity, P3IFImport))


def _offset(offset: int) -> None:
    if type(offset) is not int or not 0 <= offset <= INSPECTION_LIMITS.workspace_records * 2:
        message = "P3IF page offset is outside its bounded range"
        raise FolioError(message)


class P3IFFrameworkFilterError(FolioError):
    """The catalog filter is outside the public wire format's identity bounds."""


def list_p3if(store: Store, *, offset: int = 0, framework_id: str | None = None) -> P3IFCatalog:
    """Read a stable page of declared import metadata without replaying sources."""
    _offset(offset)
    if framework_id is not None:
        try:
            framework_id = _FRAMEWORK_ID.validate_python(framework_id, strict=True)
        except ValidationError as error:
            message = "P3IF framework filter requires one bounded exact ID"
            raise P3IFFrameworkFilterError(message) from error
    retained = load_bounded_records(store, INSPECTION_LIMITS.workspace_records)
    matches = sorted(
        (
            (identity, item)
            for identity, item in retained.items()
            if isinstance(item, P3IFImport)
            and (framework_id is None or item.framework_id == framework_id)
        ),
        key=lambda match: (match[1].name.casefold(), match[1].framework_id, match[0]),
    )
    end = offset + _PAGE
    return P3IFCatalog(
        entries=tuple(_entry(identity, item) for identity, item in matches[offset:end]),
        total=len(matches),
        offset=offset,
        next_offset=end if end < len(matches) else None,
    )


class P3IFImportMissingError(FolioError):
    """The requested exact identity is unavailable as a retained P3IF import."""


class P3IFComparisonScopeError(FolioError):
    """The exact imported snapshots do not share a declared public framework ID."""


@dataclass(frozen=True, slots=True)
class VerifiedP3IFGraph:
    """One retained import and its replayed, exact source representation."""

    item: P3IFImport
    graph: Interchange
    raw: bytes
    document: Document


def _retained_import(retained: Mapping[Hash, AnyRecord], identity: Hash) -> P3IFImport:
    item = retained.get(identity)
    if isinstance(item, P3IFImport):
        return item
    message = "No retained P3IF import has that identity"
    raise P3IFImportMissingError(message)


def verified_p3if_graphs(
    store: Store,
    identities: tuple[Hash, ...],
    *,
    retained: Mapping[Hash, AnyRecord] | None = None,
    deadline: float | None = None,
) -> dict[Hash, VerifiedP3IFGraph]:
    """Replay both verified source and representation against retained import and frames."""
    identities = tuple(dict.fromkeys(digest_filename(identity) for identity in identities))
    if retained is None:
        retained = load_bounded_records(store, INSPECTION_LIMITS.workspace_records)
    imports = {identity: _retained_import(retained, identity) for identity in identities}
    limits = _limits()
    result: dict[Hash, VerifiedP3IFGraph] = {}
    with SourceVerification(
        store,
        retained,
        read_limits=limits.source_reads,
        deadline=limits.deadline if deadline is None else deadline,
    ) as sources:
        observations = RecordValidation(
            store, retained, sources=sources, read_limits=RECORD_READ_LIMITS
        ).observe(identities)
        failures = tuple(
            (identity, observations[identity])
            for identity in identities
            if observations[identity].state != "verified"
        )
        if failures:
            message = "; ".join(
                f"{identity}: {reason}" for identity, item in failures for reason in item.reasons
            )
            if any(item.state == "mismatch" for _, item in failures):
                raise FolioError(message)
            raise SourceUnavailableError(message)
        for identity, item in imports.items():
            document = sources.read_document(item.document_id)
            raw = sources.document(document).text.encode("utf-8")
            result[identity] = VerifiedP3IFGraph(item, load_interchange(raw), raw, document)
    return result


def _matches(value: P3IFPattern | InterchangeRelationship, needle: str) -> bool:
    if isinstance(value, InterchangeRelationship):
        fields = (value.id, *value.endpoints(), value.relationship_type)
    else:
        viewpoint = value.viewpoint if isinstance(value, InterchangePerspective) else None
        fields = (value.id, value.name, value.domain, value.description, viewpoint)
    return any(field is not None and needle in field.casefold() for field in fields)


def inspect_p3if(
    store: Store, identity: Hash, *, axis: P3IFView = "property", offset: int = 0, query: str = ""
) -> P3IFDetail:
    """Replay the exact import and filter one declared dimension or relation window."""
    _offset(offset)
    if len(query) > MAX_P3IF_QUERY:
        message = "P3IF query exceeds its codepoint limit"
        raise FolioError(message)
    identity = digest_filename(identity)
    retained = verified_p3if_graphs(store, (identity,))[identity]
    graph = retained.graph
    values = {
        "property": graph.properties,
        "process": graph.processes,
        "perspective": graph.perspectives,
        "relationship": graph.relationships,
    }[axis]
    needle = query.casefold()
    matches = sorted(
        (value for value in values if not needle or _matches(value, needle)),
        key=lambda value: value.id,
    )
    end = offset + _PAGE
    return P3IFDetail.model_validate(
        {
            **_entry(identity, retained.item).model_dump(),
            "axis": axis,
            "items": tuple(
                _ITEM.validate_python(value.model_dump(mode="json", exclude_unset=True))
                for value in matches[offset:end]
            ),
            "total": len(matches),
            "offset": offset,
            "next_offset": end if end < len(matches) else None,
        }
    )


def analyze_p3if(store: Store, identity: Hash) -> P3IFAnalysis:
    """Run the pinned public sparse analysis over one exact retained source."""
    graph = verified_p3if_graphs(store, (identity,))[identity].graph
    return P3IFAnalysis(import_id=identity, analysis=analyze_interchange(graph))


def compare_p3if(store: Store, before: Hash, after: Hash) -> P3IFComparison:
    """Compare two exact retained snapshots in one bounded source operation."""
    retained = verified_p3if_graphs(store, (before, after))
    try:
        comparison = compare_interchange(retained[before].graph, retained[after].graph)
    except InterchangeError as error:
        raise P3IFComparisonScopeError(str(error)) from error
    return P3IFComparison(before_import_id=before, after_import_id=after, comparison=comparison)


def audit_p3if(store: Store, before: Hash, after: Hash) -> P3IFAudit:
    """Audit the exact exported input bytes with the pinned public methods."""
    retained = verified_p3if_graphs(store, (before, after))
    try:
        report = audit_interchange(retained[before].raw, retained[after].raw)
    except InterchangeError as error:
        raise P3IFComparisonScopeError(str(error)) from error
    return P3IFAudit(before_import_id=before, after_import_id=after, audit=report)


def transition_p3if(
    store: Store, before: Hash, after: Hash, *, offset: int | None = None
) -> P3IFTransition:
    """Replay two snapshots and return the public transition, optionally as a bounded page."""
    if offset is not None and (
        type(offset) is not int or not 0 <= offset <= MAX_P3IF_TRANSITION_OFFSET
    ):
        message = "P3IF transition offset is outside its bounded range"
        raise FolioError(message)
    retained = verified_p3if_graphs(store, (before, after))
    try:
        transition = transition_interchange(retained[before].graph, retained[after].graph)
    except InterchangeError as error:
        raise P3IFComparisonScopeError(str(error)) from error
    total = len(transition.events)
    start = 0 if offset is None else offset
    end = total if offset is None else start + _TRANSITION_PAGE
    return P3IFTransition(
        before_import_id=before,
        after_import_id=after,
        transition=transition.model_copy(update={"events": transition.events[start:end]}),
        total=total,
        offset=start,
        next_offset=end if end < total else None,
    )


def export_p3if(store: Store, identity: Hash, *, canonical: bool = False) -> bytes:
    """Return verified source bytes or the public canonical wire representation."""
    retained = verified_p3if_graphs(store, (identity,))[identity]
    return canonical_bytes(retained.graph) if canonical else retained.raw


def relationship_configuration(store: Store, identity: Hash, relation_id: str) -> Configuration:
    """Project one declared relationship as an explicit, unconstrained FOLIO composition."""
    identity = digest_filename(identity)
    retained = verified_p3if_graphs(store, (identity,))[identity]
    item, graph = retained.item, retained.graph
    relation = next((entry for entry in graph.relationships if entry.id == relation_id), None)
    if relation is None:
        message = "No relationship has that exact ID in the retained P3IF import"
        raise FolioError(message)
    endpoints = {
        "property": relation.property_id,
        "process": relation.process_id,
        "perspective": relation.perspective_id,
    }
    return Configuration(
        name=f"{item.name} · {relation.id}",
        selections=tuple(
            Selection(frame_id=binding.frame_id, position_keys=(endpoint,))
            for binding in item.frames
            if (endpoint := endpoints[binding.axis]) is not None
        ),
        rationale=(
            f"Explicit selection from P3IF import {identity}, relationship {relation.id}. "
            "The source relationship remains a declared association."
        ),
    )
