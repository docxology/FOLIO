"""Navigate exact retained record links and verified source excerpts locally."""

from collections.abc import Mapping
from dataclasses import dataclass
from time import monotonic
from types import MappingProxyType
from typing import Final, Literal

from pydantic import Field

from folio.bounded_lru import BoundedLru
from folio.bounded_records import load_bounded_records
from folio.contracts import FolioError, Hash, Record, canonical_bytes
from folio.extraction_models import ExtractedSource, SourceStructure
from folio.literal_matcher import quote_span
from folio.live_corpus import next_page_offset, workspace_digest
from folio.live_search import (
    LIVE_SOURCE_BUDGET,
    MAX_LIVE_DOCUMENT_OFFSET,
    MAX_LIVE_HITS,
    MAX_LIVE_OFFSET,
    MAX_LIVE_QUERY,
    MAX_LIVE_SOURCE_OFFSET,
    LiveSearchPage,
    workspace_search,
)
from folio.record_links import RecordLink, record_links
from folio.record_types import AnyRecord
from folio.source_errors import SourceUnavailableError
from folio.source_models import Anchor, Document, ParserProvenance
from folio.source_objects import ObjectReadBudgetError
from folio.source_verification import SourceVerification, SourceVerificationDeadlineError
from folio.storage import Store, digest_filename
from folio.trace_models import TraceLimits
from folio.workspace_cache import LITERAL_INDEX, RECORD_SNAPSHOTS, projection_cache

__all__ = [
    "MAX_LIVE_DOCUMENT_OFFSET",
    "MAX_LIVE_EXCERPT",
    "MAX_LIVE_HITS",
    "MAX_LIVE_LINK_OFFSET",
    "MAX_LIVE_OFFSET",
    "MAX_LIVE_QUERY",
    "MAX_LIVE_SOURCE_OFFSET",
    "LiveProvenance",
    "LiveRecordMissingError",
    "LiveSearchPage",
    "workspace_provenance",
    "workspace_search",
]

MAX_LIVE_EXCERPT: Final = 4096
MAX_LIVE_LINK_OFFSET: Final = TraceLimits().max_examined_references
_LINK_PAGE_SIZE: Final = 80
_MAX_RECORD_OUTPUT: Final = 256 * 1024
_MAX_REPLAY_SECONDS: Final = 8.0


class LiveRecordMissingError(FolioError):
    """The requested immutable record is absent from the observed workspace."""


class _ProvenanceRequest(Record):
    start: int | None = Field(default=None, ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    end: int | None = Field(default=None, ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    link_offset: int = Field(ge=0, le=MAX_LIVE_LINK_OFFSET)


class LiveLink(Record):
    """One exact declared reference, with its related record's observed kind."""

    owner_id: Hash
    relation: RecordLink
    direction: Literal["incoming", "outgoing"]
    related_id: Hash | None
    related_kind: str | None
    retained: bool | None


class LiveExcerpt(Record):
    """Exact text backed by parser replay, with half-open Unicode boundaries."""

    document_id: Hash
    anchor_id: Hash | None
    source_sha256: Hash
    text_sha256: Hash
    parser: ParserProvenance
    scope_start: int
    scope_end: int
    start: int
    end: int
    exact: str
    locators: tuple[str, ...]
    limitations: tuple[str, ...]
    unavailable_regions: int
    previous_start: int | None
    next_start: int | None


type _SourceStatus = Literal[
    "verified", "unavailable", "integrity_failure", "budget", "not_applicable"
]


class LiveProvenance(Record):
    """A navigable canonical record with exact field links and optional source proof."""

    kind: Literal["live_provenance"] = "live_provenance"
    workspace_sha256: Hash
    record_id: Hash
    record_kind: str
    canonical_size: int
    canonical_record: AnyRecord | None
    canonical_json: str | None
    source_status: _SourceStatus
    excerpt: LiveExcerpt | None
    link_offset: int
    next_link_offset: int | None
    total_links: int
    links: tuple[LiveLink, ...]


def _live_link(
    records: Mapping[Hash, AnyRecord],
    owner: Hash,
    link: RecordLink,
    *,
    incoming: bool,
) -> LiveLink:
    related = owner if incoming else link.target_id if link.target_kind == "record" else None
    observed = records.get(related) if related is not None else None
    return LiveLink(
        owner_id=owner,
        relation=link,
        direction="incoming" if incoming else "outgoing",
        related_id=related,
        related_kind=observed.kind if observed else None,
        retained=observed is not None if related is not None else None,
    )


@dataclass(frozen=True, slots=True)
class _LinkIndex:
    """Every declared reference in record order, grouped by its record target."""

    total: int
    incoming: Mapping[Hash, tuple[tuple[Hash, RecordLink], ...]]


_LINK_INDEXES: Final[BoundedLru[Hash, _LinkIndex]] = projection_cache()


def _link_index(records: Mapping[Hash, AnyRecord], digest: Hash) -> _LinkIndex:
    cached = _LINK_INDEXES.get(digest)
    if cached is not None:
        return cached
    incoming: dict[Hash, list[tuple[Hash, RecordLink]]] = {}
    total = 0
    for owner, record in records.items():
        for link in record_links(record):
            total += 1
            if link.target_kind == "record":
                incoming.setdefault(link.target_id, []).append((owner, link))
    index = _LinkIndex(
        total=total,
        incoming=MappingProxyType({key: tuple(value) for key, value in incoming.items()}),
    )
    _ = _LINK_INDEXES.put(digest, index, total + 1)
    return index


def _links(
    records: Mapping[Hash, AnyRecord],
    index: _LinkIndex,
    identity: Hash,
    offset: int,
) -> tuple[tuple[LiveLink, ...], int]:
    if index.total > MAX_LIVE_LINK_OFFSET:
        message = "Workspace references exceed the live provenance input limit"
        raise FolioError(message)
    related = (
        *((identity, link, False) for link in record_links(records[identity])),
        *(
            (owner, link, True)
            for owner, link in index.incoming.get(identity, ())
            if owner != identity
        ),
    )
    page = tuple(
        _live_link(records, owner, link, incoming=incoming)
        for owner, link, incoming in related[offset : offset + _LINK_PAGE_SIZE]
    )
    return page, len(related)


def _replay(
    store: Store,
    records: Mapping[Hash, AnyRecord],
    identity: Hash,
    record: Document | Anchor,
) -> tuple[Document, ExtractedSource]:
    with SourceVerification(
        store,
        records,
        read_limits=LIVE_SOURCE_BUDGET,
        deadline=monotonic() + _MAX_REPLAY_SECONDS,
        index=LITERAL_INDEX,
    ) as sources:
        document_id = record.document_id if isinstance(record, Anchor) else identity
        document = sources.read_document(document_id)
        if isinstance(record, Anchor):
            _ = sources.anchor(record)
        return document, sources.document(document)


def _source_excerpt(
    store: Store,
    records: Mapping[Hash, AnyRecord],
    identity: Hash,
    record: Document | Anchor,
    request: _ProvenanceRequest,
) -> tuple[_SourceStatus, LiveExcerpt | None]:
    try:
        document, extracted = _replay(store, records, identity, record)
    except SourceUnavailableError:
        return "unavailable", None
    except (ObjectReadBudgetError, SourceVerificationDeadlineError):
        return "budget", None
    except FolioError:
        return "integrity_failure", None
    anchor = record if isinstance(record, Anchor) else None
    document_id = anchor.document_id if anchor else identity
    lower, upper = (anchor.start, anchor.end) if anchor else (0, len(extracted.text))
    start = lower if request.start is None else request.start
    end = min(start + MAX_LIVE_EXCERPT, upper) if request.end is None else request.end
    if not lower <= start <= end <= upper:
        message = "Requested Unicode span falls outside the verified source selection"
        raise FolioError(message)
    structure = SourceStructure(
        document_id=document_id,
        parser=extracted.parser,
        regions=extracted.regions,
        limitations=extracted.limitations,
    )
    exact = extracted.text[start:end]
    locators = quote_span(extracted.text, structure, start, exact).locators if exact else ()
    return "verified", LiveExcerpt(
        document_id=document_id,
        anchor_id=identity if anchor else None,
        source_sha256=document.source_sha256,
        text_sha256=document.text_sha256,
        parser=document.parser,
        scope_start=lower,
        scope_end=upper,
        start=start,
        end=end,
        exact=exact,
        locators=locators,
        limitations=extracted.limitations,
        unavailable_regions=sum(not region.available for region in extracted.regions),
        previous_start=max(lower, start - MAX_LIVE_EXCERPT) if start > lower else None,
        next_start=end if end < upper else None,
    )


def workspace_provenance(
    store: Store,
    identity: Hash,
    *,
    start: int | None = None,
    end: int | None = None,
    link_offset: int = 0,
) -> LiveProvenance:
    """Inspect one retained record and page through its direct immutable references."""
    root = digest_filename(identity)
    request = _ProvenanceRequest(start=start, end=end, link_offset=link_offset)
    if (start is None) != (end is None) or (
        start is not None and end is not None and not 0 < end - start <= MAX_LIVE_EXCERPT
    ):
        message = f"Provide an ordered Unicode start/end pair within {MAX_LIVE_EXCERPT} codepoints"
        raise FolioError(message)
    records = load_bounded_records(
        store, TraceLimits().max_workspace_records, cache=RECORD_SNAPSHOTS
    )
    digest = workspace_digest(records)
    record = records.get(root)
    if record is None:
        message = "Requested record is not retained in this workspace"
        raise LiveRecordMissingError(message)
    source_status: _SourceStatus = "not_applicable"
    excerpt = None
    if isinstance(record, (Document, Anchor)):
        source_status, excerpt = _source_excerpt(store, records, root, record, request)
    elif start is not None:
        message = "Unicode spans apply only to a document or anchor"
        raise FolioError(message)
    links, total = _links(records, _link_index(records, digest), root, request.link_offset)
    canonical = canonical_bytes(record)
    size = len(canonical)
    inline = size <= _MAX_RECORD_OUTPUT
    return LiveProvenance(
        workspace_sha256=digest,
        record_id=root,
        record_kind=record.kind,
        canonical_size=size,
        canonical_record=record if inline else None,
        canonical_json=canonical.decode("utf-8") if inline else None,
        source_status=source_status,
        excerpt=excerpt,
        link_offset=request.link_offset,
        next_link_offset=next_page_offset(request.link_offset, _LINK_PAGE_SIZE, total),
        total_links=total,
        links=links,
    )
