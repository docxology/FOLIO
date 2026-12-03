"""Bounded, read-only literal search over exact verified Unicode source text."""

from typing import Final, Literal, assert_never

from pydantic import Field

from folio import records as record_registry
from folio.contracts import FolioError, Hash, Record, canonical_bytes
from folio.literal_matcher import SearchDocument, match_extracted
from folio.reanchor_models import QuoteSpan
from folio.source_models import Document
from folio.source_verification import SourceVerification
from folio.storage import Store

MAX_SEARCH_DOCUMENTS: Final = 1000
MAX_SEARCH_RECORDS: Final = 100_000
MAX_SEARCH_CODEPOINTS: Final = 32 * 1024 * 1024
MAX_SEARCH_HITS: Final = 1000


class _SearchRequest(Record):
    """Validate the library's public literal-search input boundary."""

    query: str = Field(min_length=1, max_length=8 * 1024 * 1024)
    document_ids: tuple[Hash, ...] = Field(max_length=MAX_SEARCH_DOCUMENTS)
    limit: int = Field(ge=1, le=MAX_SEARCH_HITS)


class SearchHit(QuoteSpan):
    """A directly citable result; obtaining it does not create an Anchor."""

    document_id: Hash


class LiteralSearchResult(Record):
    """Deterministic document/hash then offset results with explicit scan scope."""

    query: str
    matching: Literal["exact_case_sensitive_overlapping"] = "exact_case_sensitive_overlapping"
    scope: Literal["explicit_documents", "all_documents"]
    document_ids: tuple[Hash, ...]
    scanned_documents: tuple[SearchDocument, ...]
    scanned_codepoints: int = Field(ge=0)
    scope_complete: bool
    hits: tuple[SearchHit, ...]
    limit: int
    truncated: bool


def _all_documents(store: Store) -> tuple[Hash, ...]:
    documents: list[Hash] = []
    for count, (identity, data) in enumerate(store.iter_record_bytes(), start=1):
        if count > MAX_SEARCH_RECORDS:
            message = "Search record scope exceeds its finite record budget; select documents"
            raise FolioError(message)
        record = record_registry.parse_record(data)
        if canonical_bytes(record) != data:
            message = f"Search encountered a noncanonical record: {identity}"
            raise FolioError(message)
        match record:
            case Document():
                documents.append(identity)
                if len(documents) > MAX_SEARCH_DOCUMENTS:
                    message = "Search document scope exceeds its finite budget; select documents"
                    raise FolioError(message)
            case Record():
                pass
            case _:
                assert_never(record)
    return tuple(documents)


def search_literal(
    store: Store, query: str, document_ids: tuple[Hash, ...] = (), *, limit: int = 50
) -> LiteralSearchResult:
    """Find exact case-sensitive overlapping substrings without writing any objects.

    Documents sort by hash and hits by Unicode codepoint offset. One extra match
    proves truncation; budgets refuse rather than treating unscanned text as absent.
    """
    request = _SearchRequest(query=query, document_ids=document_ids, limit=limit)
    identities = tuple(sorted(set(request.document_ids))) if document_ids else _all_documents(store)
    hits: list[SearchHit] = []
    scanned: list[SearchDocument] = []
    codepoints = 0
    truncated = False
    with SourceVerification(store) as sources:
        # Check all selected identities even if the hit limit stops the scan early.
        documents = tuple(sources.read_document(identity) for identity in identities)
        for identity, document in zip(identities, documents, strict=True):
            extracted = sources.document(document)
            codepoints += len(extracted.text)
            if codepoints > MAX_SEARCH_CODEPOINTS:
                message = "Search exceeds its finite text budget; select fewer documents"
                raise FolioError(message)
            result = match_extracted(
                identity, extracted, request.query, limit=request.limit - len(hits)
            )
            scanned.append(result.document)
            hits.extend(
                SearchHit(
                    document_id=identity,
                    start=span.start,
                    end=span.end,
                    exact=span.exact,
                    prefix=span.prefix,
                    suffix=span.suffix,
                    locators=span.locators,
                )
                for span in result.candidates
            )
            truncated = result.truncated
            if truncated:
                break
    return LiteralSearchResult(
        query=request.query,
        scope="explicit_documents" if document_ids else "all_documents",
        document_ids=identities,
        scanned_documents=tuple(scanned),
        scanned_codepoints=codepoints,
        scope_complete=not truncated,
        hits=tuple(hits),
        limit=request.limit,
        truncated=truncated,
    )
