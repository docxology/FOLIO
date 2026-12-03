"""Exact literal workspace search with bounded replay and explicit scan coverage."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from time import monotonic
from typing import Final, Literal

from pydantic import Field

from folio.bounded_records import load_bounded_records
from folio.contracts import FolioError, Hash, Record
from folio.extraction_models import ExtractedSource, SourceStructure
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.literal_index import extraction_key
from folio.literal_matcher import literal_offsets, quote_span
from folio.live_corpus import workspace_digest
from folio.record_types import AnyRecord
from folio.search import SearchHit
from folio.source_errors import SourceUnavailableError
from folio.source_models import Document
from folio.source_objects import ObjectReadBudgetError, ObjectReadLimits
from folio.source_verification import SourceVerification, SourceVerificationDeadlineError
from folio.storage import Store
from folio.workspace_cache import LITERAL_INDEX, RECORD_SNAPSHOTS

MAX_LIVE_QUERY: Final = 256
MAX_LIVE_HITS: Final = 50
MAX_LIVE_OFFSET: Final = 1000
MAX_LIVE_DOCUMENT_OFFSET: Final = INSPECTION_LIMITS.workspace_records
LIVE_SOURCE_BUDGET: Final = ObjectReadLimits(32 * 1024 * 1024, 96 * 1024 * 1024)
# Replayed UTF-8 text cannot contain more codepoints than its admitted byte size.
MAX_LIVE_SOURCE_OFFSET: Final = LIVE_SOURCE_BUDGET.object_bytes
_LIVE_SCAN_SECONDS: Final = 8.0
_MAX_FAILURE_ROWS: Final = 30
type _Unavailable = Literal["unavailable", "integrity_failure", "source_budget", "replay_deadline"]


class _SearchWindow(Record):
    query: str = Field(min_length=1, max_length=MAX_LIVE_QUERY)
    limit: int = Field(ge=1, le=MAX_LIVE_HITS)
    offset: int = Field(ge=0, le=MAX_LIVE_OFFSET)
    document_offset: int = Field(ge=0, le=MAX_LIVE_DOCUMENT_OFFSET)
    source_start: int = Field(ge=0, le=MAX_LIVE_SOURCE_OFFSET)


class SearchUnavailable(Record):
    """A document whose source cannot support exact matching."""

    document_id: Hash
    reason: _Unavailable


class SearchContinuation(Record):
    """Locate the first withheld match after the bounded hit offset is exhausted."""

    document_offset: int = Field(ge=0, le=MAX_LIVE_DOCUMENT_OFFSET)
    source_start: int = Field(ge=0, le=MAX_LIVE_SOURCE_OFFSET)


class LiveSearchPage(Record):
    """Exact matches and coverage for a deterministic window of retained documents."""

    kind: Literal["live_search_page"] = "live_search_page"
    matching: Literal["exact_case_sensitive_overlapping"] = "exact_case_sensitive_overlapping"
    workspace_sha256: Hash
    query: str
    hits: tuple[SearchHit, ...]
    offset: int
    next_offset: int | None
    document_offset: int
    next_document_offset: int | None
    source_start: int = Field(default=0, ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    next_match: SearchContinuation | None = None
    total_documents: int
    checked_documents: int
    verified_documents: int
    unavailable_documents: int
    documents_with_unavailable_regions: int
    unavailable: tuple[SearchUnavailable, ...]
    searched_codepoints: int
    scope_complete: bool
    stop_reason: Literal["end", "hit_window", "source_budget", "replay_deadline"]


@dataclass(slots=True)
class _Scan:
    window: _SearchWindow
    hits: list[SearchHit] = field(default_factory=list)
    unavailable: list[SearchUnavailable] = field(default_factory=list)
    checked: int = 0
    failures: int = 0
    regions_missing: int = 0
    codepoints: int = 0
    seen: int = 0
    stop: Literal["end", "hit_window", "source_budget", "replay_deadline"] = "end"
    next_document: int | None = None
    next_match: SearchContinuation | None = None

    def omit(self, identity: Hash, reason: _Unavailable) -> None:
        self.checked += 1
        self.failures += 1
        if len(self.unavailable) < _MAX_FAILURE_ROWS:
            self.unavailable.append(SearchUnavailable(document_id=identity, reason=reason))

    def match(
        self, identity: Hash, extracted: ExtractedSource, *, candidate: bool, source_start: int
    ) -> int | None:
        self.checked += 1
        self.codepoints += len(extracted.text)
        self.regions_missing += any(not region.available for region in extracted.regions)
        if not candidate:
            return None
        structure = SourceStructure(
            document_id=identity,
            parser=extracted.parser,
            regions=extracted.regions,
            limitations=extracted.limitations,
        )
        for start in literal_offsets(extracted.text, self.window.query, start=source_start):
            self.seen += 1
            if self.seen <= self.window.offset:
                continue
            if len(self.hits) == self.window.limit:
                self.stop = "hit_window"
                return start
            span = quote_span(extracted.text, structure, start, self.window.query)
            self.hits.append(
                SearchHit(
                    document_id=identity,
                    start=span.start,
                    end=span.end,
                    exact=span.exact,
                    prefix=span.prefix,
                    suffix=span.suffix,
                    locators=span.locators,
                )
            )
        return None

    def limit_source(
        self,
        index: int,
        total: int,
        identity: Hash,
        reason: Literal["source_budget", "replay_deadline"],
    ) -> None:
        self.stop = reason
        if self.checked == 0:
            self.omit(identity, reason)
            index += 1
        self.next_document = index if index < total else None


def _replay(sources: SourceVerification, document: Document) -> ExtractedSource | _Unavailable:
    try:
        return sources.document(document)
    except SourceVerificationDeadlineError:
        return "replay_deadline"
    except ObjectReadBudgetError:
        return "source_budget"
    except SourceUnavailableError:
        return "unavailable"
    except FolioError:
        return "integrity_failure"


def _scan_documents(
    store: Store,
    records: Mapping[Hash, AnyRecord],
    documents: list[tuple[Hash, Document]],
    window: _SearchWindow,
) -> _Scan:
    scan = _Scan(window)
    deadline = monotonic() + _LIVE_SCAN_SECONDS
    with SourceVerification(
        store, records, read_limits=LIVE_SOURCE_BUDGET, deadline=deadline, index=LITERAL_INDEX
    ) as sources:
        for index, (identity, document) in enumerate(
            documents[window.document_offset :], start=window.document_offset
        ):
            if monotonic() >= deadline:
                scan.stop, scan.next_document = "replay_deadline", index
                break
            observed = _replay(sources, document)
            if isinstance(observed, str) and observed in ("source_budget", "replay_deadline"):
                scan.limit_source(index, len(documents), identity, observed)
                break
            if isinstance(observed, ExtractedSource):
                candidate = LITERAL_INDEX.may_contain(
                    extraction_key(document), observed, window.query
                )
                source_start = window.source_start if index == window.document_offset else 0
                next_start = scan.match(
                    identity, observed, candidate=candidate, source_start=source_start
                )
                if next_start is not None:
                    if window.offset + len(scan.hits) > MAX_LIVE_OFFSET:
                        scan.next_match = SearchContinuation(
                            document_offset=index, source_start=next_start
                        )
                        following = index + 1 if scan.hits[-1].document_id == identity else index
                        scan.next_document = following if following < len(documents) else None
                    break
            else:
                scan.omit(identity, observed)
    return scan


# Keep the existing paging arguments alongside the optional source coordinate.
def workspace_search(  # noqa: PLR0913
    store: Store,
    query: str,
    *,
    limit: int = 30,
    offset: int = 0,
    document_offset: int = 0,
    source_start: int = 0,
) -> LiveSearchPage:
    """Search verified text, optionally starting at a codepoint in the first document.

    The hit offset counts matches from that starting point across subsequent documents.
    Unavailable text stays explicit.
    """
    window = _SearchWindow(
        query=query,
        limit=limit,
        offset=offset,
        document_offset=document_offset,
        source_start=source_start,
    )
    records = load_bounded_records(store, MAX_LIVE_DOCUMENT_OFFSET, cache=RECORD_SNAPSHOTS)
    documents = [
        (identity, item) for identity, item in records.items() if isinstance(item, Document)
    ]
    scan = _scan_documents(store, records, documents, window)
    next_hit = window.offset + len(scan.hits)
    return LiveSearchPage(
        workspace_sha256=workspace_digest(records),
        query=window.query,
        hits=tuple(scan.hits),
        offset=window.offset,
        next_offset=next_hit if scan.stop == "hit_window" and next_hit <= MAX_LIVE_OFFSET else None,
        document_offset=window.document_offset,
        next_document_offset=scan.next_document,
        source_start=window.source_start,
        next_match=scan.next_match,
        total_documents=len(documents),
        checked_documents=scan.checked,
        verified_documents=scan.checked - scan.failures,
        unavailable_documents=scan.failures,
        documents_with_unavailable_regions=scan.regions_missing,
        unavailable=tuple(scan.unavailable),
        searched_codepoints=scan.codepoints,
        scope_complete=(
            scan.stop == "end"
            and window.document_offset
            == window.source_start
            == scan.failures
            == scan.regions_missing
            == 0
        ),
        stop_reason=scan.stop,
    )
