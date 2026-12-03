"""Bounded catalog of retained inquiry declarations, with no source replay."""

import hashlib
from collections import Counter
from typing import Final, Literal

from pydantic import Field

from folio.bounded_lru import BoundedLru
from folio.bounded_records import load_bounded_records
from folio.contracts import FolioError, Hash, Record
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_corpus import workspace_digest
from folio.ontology import Scope
from folio.storage import Store
from folio.workspace_cache import RECORD_SNAPSHOTS, projection_cache

DEFAULT_INQUIRY_LIST_LIMIT: Final = 25
MAX_INQUIRY_LIST_LIMIT: Final = 100
MAX_INQUIRY_LIST_BYTES: Final = 4 * 1024 * 1024
MAX_INQUIRY_LIST_QUERY: Final = 256


class InquiryCatalogEntry(Record):
    """A retained declaration and its declared memberships and revision links."""

    inquiry_id: Hash
    key: str
    version: int = Field(ge=1)
    name: str
    question: str
    scope: Scope
    document_count: int = Field(ge=0)
    anchor_count: int = Field(ge=0)
    frame_count: int = Field(ge=0)
    revision_of: Hash | None
    revision_of_retained: bool | None
    declared_successor_count: int = Field(ge=0)


class InquiryCatalog(Record):
    """A page sorted by key, descending version, then inquiry ID."""

    kind: Literal["inquiry_catalog"] = "inquiry_catalog"
    interpretation: Literal["declared_metadata"] = "declared_metadata"
    catalog_sha256: Hash
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1, le=MAX_INQUIRY_LIST_LIMIT)
    next_offset: int | None
    entries: tuple[InquiryCatalogEntry, ...]


_CATALOGS: Final[BoundedLru[tuple[Hash, int, int, str | None], InquiryCatalog]] = projection_cache()


def _entry(
    identity: Hash,
    inquiry: InquiryObject,
    inquiries: dict[Hash, InquiryObject],
    successors: Counter[Hash],
) -> InquiryCatalogEntry:
    predecessor = inquiry.revision_of
    return InquiryCatalogEntry(
        inquiry_id=identity,
        key=inquiry.key,
        version=inquiry.version,
        name=inquiry.name,
        question=inquiry.question,
        scope=inquiry.scope,
        document_count=len(inquiry.document_ids),
        anchor_count=len(inquiry.anchor_ids),
        frame_count=len(inquiry.frame_ids),
        revision_of=predecessor,
        revision_of_retained=None if predecessor is None else predecessor in inquiries,
        declared_successor_count=successors[identity],
    )


def list_inquiries(
    store: Store,
    *,
    limit: int = DEFAULT_INQUIRY_LIST_LIMIT,
    offset: int = 0,
    query: str | None = None,
) -> InquiryCatalog:
    """List exact declarations and link presence, without validating their references."""
    maximum = INSPECTION_LIMITS.workspace_records
    if type(limit) is not int or not 1 <= limit <= MAX_INQUIRY_LIST_LIMIT:
        message = f"Inquiry list limit must be an integer from 1 to {MAX_INQUIRY_LIST_LIMIT}"
        raise FolioError(message)
    if type(offset) is not int or not 0 <= offset <= maximum:
        message = f"Inquiry list offset must be an integer from 0 to {maximum}"
        raise FolioError(message)
    if query is not None and (type(query) is not str or len(query) > MAX_INQUIRY_LIST_QUERY):
        message = f"Inquiry query must be text within {MAX_INQUIRY_LIST_QUERY} codepoints"
        raise FolioError(message)
    needle = query.casefold() if query else ""

    records = load_bounded_records(store, maximum, cache=RECORD_SNAPSHOTS)
    key = (workspace_digest(records), limit, offset, query)
    cached = _CATALOGS.get(key)
    if cached is not None:
        return cached
    inquiries = {
        identity: record
        for identity, record in records.items()
        if isinstance(record, InquiryObject)
    }
    successors = Counter(
        inquiry.revision_of for inquiry in inquiries.values() if inquiry.revision_of is not None
    )
    ordered = sorted(
        (
            identity
            for identity, item in inquiries.items()
            if not needle
            or any(
                needle in field.casefold()
                for field in (identity, item.key, item.name, item.question)
            )
        ),
        key=lambda identity: (inquiries[identity].key, -inquiries[identity].version, identity),
    )
    end = offset + limit
    catalog = InquiryCatalog(
        catalog_sha256=hashlib.sha256("\n".join(ordered).encode("ascii")).hexdigest(),
        total=len(ordered),
        offset=offset,
        limit=limit,
        next_offset=end if end < len(ordered) else None,
        entries=tuple(
            _entry(identity, inquiries[identity], inquiries, successors)
            for identity in ordered[offset:end]
        ),
    )
    if len(catalog.model_dump_json(indent=2).encode("utf-8")) > MAX_INQUIRY_LIST_BYTES:
        message = "Inquiry list exceeds its 4 MiB output limit; request a smaller page"
        raise FolioError(message)
    _ = _CATALOGS.put(key, catalog, len(catalog.entries) + 1)
    return catalog
