"""Replay exact P3IF change sources and retain native quotation anchors on demand."""

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from json import JSONDecoder
from re import compile as compile_pattern
from time import monotonic
from typing import Annotated, Final, Literal, cast

from pydantic import Field, JsonValue, TypeAdapter

from folio._vendor.interchange_transition import (
    InterchangeTransition,
    TransitionEvent,
    transition_interchange,
)
from folio._vendor.p3if_interchange import InterchangeError
from folio.bounded_records import admit_record_append
from folio.contracts import FolioError, Hash, Record
from folio.inquiry_models import MAX_INQUIRY_CELLS
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_authoring import MAX_AUTHORING_JSON_BYTES
from folio.live_corpus import next_page_offset
from folio.live_evidence import MAX_LIVE_EXCERPT, MAX_LIVE_SOURCE_OFFSET
from folio.live_search import LIVE_SOURCE_BUDGET
from folio.p3if_library import (
    MAX_P3IF_FRAMEWORK_ID,
    MAX_P3IF_TRANSITION_OFFSET,
    P3IFComparisonScopeError,
    VerifiedP3IFGraph,
    verified_p3if_graphs,
)
from folio.p3if_models import P3IFFrameBinding
from folio.record_types import AnyRecord
from folio.records import RecordWriteLimits, put_prepared_records
from folio.source import anchor_from_verified_text
from folio.source_models import Anchor, ParserProvenance
from folio.source_verification import SourceVerificationDeadlineError
from folio.storage import Store

type P3IFChangeKind = Literal["framework", "property", "process", "perspective", "relationship"]
_DeclarationID = Annotated[
    str, Field(min_length=1, max_length=MAX_P3IF_FRAMEWORK_ID, pattern=r"\S")
]
type _Operation = Literal["added", "removed", "modified"]
type _Point = tuple[str | None, str | None, str | None]
type _Declaration = tuple[P3IFChangeKind, str]
type _Spans = dict[_Declaration, P3IFChangeSpan]

MAX_P3IF_CHANGE_EVIDENCE_PAGE: Final = 16

_REPLAY_SECONDS: Final = 10.0
_AXES: Final = ("property", "process", "perspective")
_COLLECTION: Final[dict[P3IFChangeKind, str]] = {
    "framework": "framework",
    "property": "properties",
    "process": "processes",
    "perspective": "perspectives",
    "relationship": "relationships",
}
_JSON_SPACE: Final = compile_pattern(r"[ \r\n\t]*")
_DECODER: Final = JSONDecoder()
_DECLARATION_ID: Final = TypeAdapter(_DeclarationID)


class P3IFChangeMissingError(FolioError):
    """The requested identity is absent from the exact comparison delta."""


class P3IFChangeEvidenceRequest(Record):
    """Address one genuine event in a directional pair of retained imports."""

    before_import_id: Hash
    after_import_id: Hash
    kind: P3IFChangeKind
    event_id: _DeclarationID


class P3IFCitationSpan(Record):
    """Locate and hash the complete original UTF-8 declaration."""

    pointer: str
    start: int = Field(ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    end: int = Field(gt=0, le=MAX_LIVE_SOURCE_OFFSET)
    start_byte: int = Field(ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    end_byte: int = Field(gt=0, le=MAX_LIVE_SOURCE_OFFSET)
    quote_sha256: Hash


class P3IFChangeSpan(P3IFCitationSpan):
    """Locate and hash the complete UTF-8 declaration with a bounded preview."""

    exact: str = Field(min_length=1, max_length=MAX_LIVE_EXCERPT)
    preview_truncated: bool


class P3IFChangeSource(Record):
    """Bind a change side and its declaration or absence to verified source bytes."""

    import_id: Hash
    name: str
    document_id: Hash
    structure_id: Hash
    source_sha256: Hash
    text_sha256: Hash
    semantic_sha256: Hash
    parser: ParserProvenance
    span: P3IFChangeSpan | None


class P3IFChangeEvidence(Record):
    """An exact observed change across two verified P3IF sources."""

    framework_id: str
    kind: P3IFChangeKind
    event_id: str
    change: _Operation
    fields: tuple[str, ...]
    rewired: bool
    before: P3IFChangeSource
    after: P3IFChangeSource


class P3IFChangeEvidencePage(Record):
    """A bounded, read-only page of exact quotations in transition order."""

    before_import_id: Hash
    after_import_id: Hash
    items: tuple[P3IFChangeEvidence, ...] = Field(max_length=MAX_P3IF_CHANGE_EVIDENCE_PAGE)
    total: int = Field(ge=0, le=MAX_P3IF_TRANSITION_OFFSET)
    offset: int = Field(ge=0, le=MAX_P3IF_TRANSITION_OFFSET)
    next_offset: int | None = Field(ge=0, le=MAX_P3IF_TRANSITION_OFFSET)


class P3IFChangeCitation(Record):
    """Exact citation proofs for a stable declaration on both sides of a change."""

    kind: P3IFChangeKind
    event_id: str
    change: _Operation
    before: P3IFCitationSpan | None
    after: P3IFCitationSpan | None


class P3IFChangeCitationPage(Record):
    """Source-bound quotation locations and hashes with no excerpt text."""

    before_source_sha256: Hash
    after_source_sha256: Hash
    items: tuple[P3IFChangeCitation, ...] = Field(max_length=MAX_P3IF_CHANGE_EVIDENCE_PAGE)
    total: int = Field(ge=0, le=MAX_P3IF_TRANSITION_OFFSET)
    offset: int = Field(ge=0, le=MAX_P3IF_TRANSITION_OFFSET)
    next_offset: int | None = Field(ge=0, le=MAX_P3IF_TRANSITION_OFFSET)


class P3IFSourceCitation(Record):
    """Exact location or observed absence of one declaration in a verified source."""

    source_sha256: Hash
    kind: P3IFChangeKind
    declaration_id: _DeclarationID
    span: P3IFCitationSpan | None


class P3IFDraftAnchor(Record):
    """A retained native quotation with the bounded text needed by the composer."""

    anchor_id: Hash
    document_id: Hash
    start: int = Field(ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    end: int = Field(gt=0, le=MAX_LIVE_SOURCE_OFFSET)
    exact: str = Field(min_length=1, max_length=MAX_LIVE_EXCERPT)
    preview_truncated: bool


class P3IFChangeDraft(Record):
    """Verified selections for the normal inquiry composer, before publication."""

    evidence: P3IFChangeEvidence
    document_ids: tuple[Hash, ...]
    anchors: tuple[P3IFDraftAnchor, ...]
    frames: tuple[P3IFFrameBinding, ...]


def _skip_space(text: str, cursor: int) -> int:
    match = _JSON_SPACE.match(text, cursor)
    if match is None:
        message = "P3IF source ended while locating an exact change"
        raise FolioError(message)
    return match.end()


def read_json_value(text: str, cursor: int) -> tuple[JsonValue, int]:
    """Decode one complete JSON value at ``cursor`` and return it with its end offset."""
    return cast("tuple[JsonValue, int]", _DECODER.raw_decode(text, cursor))


def _array_items(
    text: str, start: int, identities: set[str], *, finish_collection: bool
) -> tuple[int, dict[str, tuple[int, int, int]]]:
    # Called on a schema-verified array. raw_decode consumes nested JSON and
    # string escapes so punctuation inside a value cannot shift the boundaries.
    cursor = _skip_space(text, start + 1)
    index = 0
    items: dict[str, tuple[int, int, int]] = {}
    while text[cursor] != "]":
        value, end = read_json_value(text, cursor)
        identity = value.get("id") if isinstance(value, dict) else None
        if isinstance(identity, str) and identity in identities:
            items[identity] = (index, cursor, end)
            if len(items) == len(identities) and not finish_collection:
                return end, items
        delimiter = _skip_space(text, end)
        if text[delimiter] == "]":
            return delimiter + 1, items
        index += 1
        cursor = _skip_space(text, delimiter + 1)
    return cursor + 1, items


def _locate(text: str, declarations: tuple[_Declaration, ...]) -> _Spans:
    """Read original object paths and boundaries in one scan of the requested collections."""
    pending: dict[str, tuple[P3IFChangeKind, set[str]]] = {}
    for kind, identity in declarations:
        pending.setdefault(_COLLECTION[kind], (kind, set()))[1].add(identity)
    spans: _Spans = {}
    cursor = _skip_space(text, _skip_space(text, 0) + 1)
    while pending and text[cursor] != "}":
        key, key_end = read_json_value(text, cursor)
        start = _skip_space(text, _skip_space(text, key_end) + 1)
        requested = pending.pop(key, None) if isinstance(key, str) else None
        if requested is None:
            _, end = read_json_value(text, start)
        else:
            end = _locate_collection(text, start, requested, spans, finish_collection=bool(pending))
        delimiter = _skip_space(text, end)
        if text[delimiter] == "}":
            break
        cursor = _skip_space(text, delimiter + 1)
    return spans


def _locate_collection(
    text: str,
    start: int,
    requested: tuple[P3IFChangeKind, set[str]],
    spans: _Spans,
    *,
    finish_collection: bool,
) -> int:
    kind, identities = requested
    collection = _COLLECTION[kind]
    if kind == "framework":
        value, end = read_json_value(text, start)
        identity = value.get("id") if isinstance(value, dict) else None
        if isinstance(identity, str) and identity in identities:
            spans[kind, identity] = _span(text, f"/{collection}", start, end)
        return end
    end, items = _array_items(text, start, identities, finish_collection=finish_collection)
    for identity, (index, left, right) in items.items():
        spans[kind, identity] = _span(text, f"/{collection}/{index}", left, right)
    return end


def _span(text: str, pointer: str, start: int, end: int) -> P3IFChangeSpan:
    # P3IF parser replay uses exact UTF-8 with no newline or Unicode conversion.
    start_byte = len(text[:start].encode("utf-8"))
    quote_bytes = text[start:end].encode("utf-8")
    return P3IFChangeSpan(
        pointer=pointer,
        start=start,
        end=end,
        start_byte=start_byte,
        end_byte=start_byte + len(quote_bytes),
        quote_sha256=sha256(quote_bytes).hexdigest(),
        exact=text[start : min(end, start + MAX_LIVE_EXCERPT)],
        preview_truncated=end - start > MAX_LIVE_EXCERPT,
    )


@dataclass(frozen=True, slots=True)
class _Snapshot:
    identity: Hash
    verified: VerifiedP3IFGraph
    text: str


def _source(
    snapshot: _Snapshot,
    span: P3IFChangeSpan | None,
    *,
    present: bool,
) -> P3IFChangeSource:
    verified = snapshot.verified
    item = verified.item
    if present != (span is not None):
        message = "P3IF source object presence differs from the verified transition"
        raise FolioError(message)
    return P3IFChangeSource(
        import_id=snapshot.identity,
        name=item.name,
        document_id=item.document_id,
        structure_id=item.structure_id,
        source_sha256=verified.document.source_sha256,
        text_sha256=verified.document.text_sha256,
        semantic_sha256=item.semantic_sha256,
        parser=verified.document.parser,
        span=span,
    )


@dataclass(frozen=True, slots=True)
class _VerifiedChange:
    evidence: P3IFChangeEvidence
    event: TransitionEvent
    before: _Snapshot
    after: _Snapshot


def _comparison(
    store: Store,
    before_id: Hash,
    after_id: Hash,
    retained: Mapping[Hash, AnyRecord] | None = None,
    *,
    deadline: float | None = None,
) -> tuple[InterchangeTransition, _Snapshot, _Snapshot]:
    snapshots = verified_p3if_graphs(
        store, (before_id, after_id), retained=retained, deadline=deadline
    )
    before, after = snapshots[before_id], snapshots[after_id]
    try:
        transition = transition_interchange(before.graph, after.graph)
    except InterchangeError as error:
        raise P3IFComparisonScopeError(str(error)) from error
    return (
        transition,
        _Snapshot(before_id, before, before.raw.decode("utf-8")),
        _Snapshot(after_id, after, after.raw.decode("utf-8")),
    )


def _bind_evidence(
    framework_id: str,
    event: TransitionEvent,
    snapshots: tuple[_Snapshot, _Snapshot],
    spans: tuple[_Spans, _Spans],
) -> P3IFChangeEvidence:
    key = event.kind, event.id
    return P3IFChangeEvidence(
        framework_id=framework_id,
        kind=event.kind,
        event_id=event.id,
        change=event.change,
        fields=event.fields,
        rewired=event.rewired,
        before=_source(snapshots[0], spans[0].get(key), present=event.before is not None),
        after=_source(snapshots[1], spans[1].get(key), present=event.after is not None),
    )


def _verified_change(
    store: Store,
    request: P3IFChangeEvidenceRequest,
    retained: Mapping[Hash, AnyRecord] | None = None,
    *,
    deadline: float,
) -> _VerifiedChange:
    transition, before, after = _comparison(
        store, request.before_import_id, request.after_import_id, retained, deadline=deadline
    )
    _check_replay_deadline(deadline)
    event = next(
        (
            item
            for item in transition.events
            if item.kind == request.kind and item.id == request.event_id
        ),
        None,
    )
    if event is None:
        message = "No such declared P3IF change exists between those snapshots"
        raise P3IFChangeMissingError(message)
    declarations: tuple[_Declaration, ...] = ((event.kind, event.id),)
    spans = (_locate(before.text, declarations), _locate(after.text, declarations))
    evidence = _bind_evidence(transition.framework_id, event, (before, after), spans)
    _check_replay_deadline(deadline)
    return _VerifiedChange(evidence, event, before, after)


def preview_p3if_change_page(
    store: Store,
    before_id: Hash,
    after_id: Hash,
    *,
    offset: int = 0,
    limit: int = MAX_P3IF_CHANGE_EVIDENCE_PAGE,
) -> P3IFChangeEvidencePage:
    """Replay one ordered pair, then locate exact evidence for one page of its events."""
    return _verified_change_page(store, before_id, after_id, offset=offset, limit=limit)[0]


def preview_p3if_change_citations(
    store: Store,
    before_id: Hash,
    after_id: Hash,
    *,
    offset: int = 0,
    limit: int = MAX_P3IF_CHANGE_EVIDENCE_PAGE,
) -> P3IFChangeCitationPage:
    """Export exact source and quotation hashes without text or workspace IDs."""
    page, before_sha256, after_sha256 = _verified_change_page(
        store, before_id, after_id, offset=offset, limit=limit
    )
    return P3IFChangeCitationPage(
        before_source_sha256=before_sha256,
        after_source_sha256=after_sha256,
        items=tuple(
            P3IFChangeCitation(
                kind=event.kind,
                event_id=event.event_id,
                change=event.change,
                before=_citation_span(event.before.span),
                after=_citation_span(event.after.span),
            )
            for event in page.items
        ),
        total=page.total,
        offset=page.offset,
        next_offset=page.next_offset,
    )


def _citation_span(span: P3IFChangeSpan | None) -> P3IFCitationSpan | None:
    if span is None:
        return None
    return P3IFCitationSpan.model_validate(span.model_dump(exclude={"exact", "preview_truncated"}))


def preview_p3if_source_citation(
    store: Store, import_id: Hash, kind: P3IFChangeKind, declaration_id: str
) -> P3IFSourceCitation:
    """Replay a retained original and locate one declaration without requiring a change."""
    identity = _DECLARATION_ID.validate_python(declaration_id)
    deadline = monotonic() + _REPLAY_SECONDS
    verified = verified_p3if_graphs(store, (import_id,), deadline=deadline)[import_id]
    key = kind, identity
    span = _locate(verified.raw.decode("utf-8"), (key,)).get(key)
    _check_replay_deadline(deadline)
    return P3IFSourceCitation(
        source_sha256=verified.document.source_sha256,
        kind=kind,
        declaration_id=identity,
        span=_citation_span(span),
    )


def _verified_change_page(
    store: Store, before_id: Hash, after_id: Hash, *, offset: int, limit: int
) -> tuple[P3IFChangeEvidencePage, Hash, Hash]:
    if type(offset) is not int or not 0 <= offset <= MAX_P3IF_TRANSITION_OFFSET:
        message = "P3IF evidence offset is outside its bounded range"
        raise FolioError(message)
    if type(limit) is not int or not 1 <= limit <= MAX_P3IF_CHANGE_EVIDENCE_PAGE:
        message = "P3IF evidence page size is outside its bounded range"
        raise FolioError(message)
    deadline = monotonic() + _REPLAY_SECONDS
    transition, before, after = _comparison(store, before_id, after_id, deadline=deadline)
    _check_replay_deadline(deadline)
    events = transition.events[offset : offset + limit]
    declarations: tuple[_Declaration, ...] = tuple((event.kind, event.id) for event in events)
    spans = (_locate(before.text, declarations), _locate(after.text, declarations))
    items = tuple(
        _bind_evidence(transition.framework_id, event, (before, after), spans) for event in events
    )
    _check_replay_deadline(deadline)
    total = len(transition.events)
    return (
        P3IFChangeEvidencePage(
            before_import_id=before_id,
            after_import_id=after_id,
            items=items,
            total=total,
            offset=offset,
            next_offset=next_page_offset(offset, limit, total),
        ),
        before.verified.document.source_sha256,
        after.verified.document.source_sha256,
    )


def _check_replay_deadline(deadline: float) -> None:
    if monotonic() >= deadline:
        message = "P3IF source evidence exceeded its replay time budget"
        raise SourceVerificationDeadlineError(message)


def preview_p3if_change(
    store: Store,
    before: Hash,
    after: Hash,
    kind: P3IFChangeKind,
    event_id: str,
) -> P3IFChangeEvidence:
    """Read and locate a genuine delta without publishing anything."""
    request = P3IFChangeEvidenceRequest(
        before_import_id=before, after_import_id=after, kind=kind, event_id=event_id
    )
    return replay_p3if_change_request(store, request)


def replay_p3if_change_request(
    store: Store,
    request: P3IFChangeEvidenceRequest,
    *,
    retained: Mapping[Hash, AnyRecord] | None = None,
    deadline: float | None = None,
) -> P3IFChangeEvidence:
    """Preview an already parsed change, optionally within a bounded snapshot."""
    end = monotonic() + _REPLAY_SECONDS if deadline is None else deadline
    return _verified_change(store, request, retained, deadline=end).evidence


def _frames(
    change: _VerifiedChange,
    anchor_count: int,
) -> tuple[P3IFFrameBinding, ...]:
    sides: tuple[tuple[_Snapshot, _Point | None], ...] = (
        (change.after, change.event.after),
        (change.before, change.event.before),
    )
    candidates = [
        binding
        for source, point in sides
        if point is not None
        for binding in source.verified.item.frames
        if point[_AXES.index(binding.axis)] is not None
    ]
    if change.event.kind == "framework":
        available = [binding for source, _ in sides for binding in source.verified.item.frames]
        if available:
            return (min(available, key=lambda binding: binding.position_count),)
    selected: dict[Hash, P3IFFrameBinding] = {}
    positions = 0
    for binding in candidates:
        if binding.frame_id not in selected:
            total = positions + binding.position_count
            if total * anchor_count <= MAX_INQUIRY_CELLS:
                selected[binding.frame_id] = binding
                positions = total
    return tuple(selected.values())


def _anchors(change: _VerifiedChange) -> tuple[Anchor, ...]:
    return tuple(
        anchor_from_verified_text(side.document_id, text, side.span.start, side.span.end)
        for side, text in (
            (change.evidence.before, change.before.text),
            (change.evidence.after, change.after.text),
        )
        if side.span is not None
    )


def retain_p3if_change(store: Store, body: bytes) -> P3IFChangeDraft:
    """Replay a selected change again and retain its present source quotations."""
    if len(body) > MAX_AUTHORING_JSON_BYTES:
        message = "P3IF change request exceeds its JSON byte budget"
        raise FolioError(message)
    request = P3IFChangeEvidenceRequest.model_validate_json(body)
    prepared: list[_VerifiedChange] = []
    deadline = monotonic() + _REPLAY_SECONDS

    def prepare(retained: Mapping[Hash, AnyRecord]) -> tuple[Anchor, ...]:
        change = _verified_change(store, request, retained, deadline=deadline)
        anchors = _anchors(change)
        admit_record_append(retained, anchors)
        _check_replay_deadline(deadline)
        prepared.append(change)
        return anchors

    identities = put_prepared_records(
        prepare,
        store,
        limits=RecordWriteLimits(
            max_records=INSPECTION_LIMITS.workspace_records,
            source_reads=LIVE_SOURCE_BUDGET,
            deadline=deadline,
        ),
    )
    (change,) = prepared
    evidence = change.evidence
    present = tuple(side for side in (evidence.before, evidence.after) if side.span is not None)
    anchors = tuple(
        P3IFDraftAnchor(
            anchor_id=identity,
            document_id=side.document_id,
            start=side.span.start,
            end=side.span.end,
            exact=side.span.exact,
            preview_truncated=side.span.preview_truncated,
        )
        for identity, side in zip(identities, present, strict=True)
        if side.span is not None
    )
    return P3IFChangeDraft(
        evidence=evidence,
        document_ids=tuple(
            dict.fromkeys((evidence.before.document_id, evidence.after.document_id))
        ),
        anchors=anchors,
        frames=_frames(change, len(anchors)),
    )
