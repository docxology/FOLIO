"""Single-document exact matching independent of the record registry."""

from collections.abc import Iterator
from itertools import islice
from typing import Final

from pydantic import Field

from folio.contracts import Hash, Record, record_id
from folio.extraction_models import ExtractedSource, SourceRegion, SourceStructure
from folio.reanchor_models import QuoteSpan
from folio.source_verification import SourceVerification
from folio.storage import Store

_CONTEXT: Final = 32


class SearchDocument(Record):
    """Actual scanned source scope, including explicitly unavailable structures."""

    document_id: Hash
    structure_id: Hash
    text_length: int = Field(ge=0)
    limitations: tuple[str, ...]
    unavailable_regions: tuple[SourceRegion, ...]


class DocumentMatches(Record):
    """A complete verified source scope with bounded exact quotation matches."""

    document: SearchDocument
    candidates: tuple[QuoteSpan, ...]
    truncated: bool


def quote_span(text: str, structure: SourceStructure, start: int, exact: str) -> QuoteSpan:
    """Capture a verified literal hit, sharing its immutable quotation across repeats."""
    end = start + len(exact)
    return QuoteSpan(
        start=start,
        end=end,
        exact=exact,
        prefix=text[max(0, start - _CONTEXT) : start],
        suffix=text[end : end + _CONTEXT],
        locators=tuple(
            region.locator
            for region in structure.regions
            if region.available
            and region.start is not None
            and region.end is not None
            and region.start < end
            and region.end > start
        ),
    )


def literal_offsets(text: str, query: str, *, start: int = 0) -> Iterator[int]:
    """Yield overlapping exact matches for a validated nonempty query."""
    position = text.find(query, start)
    while position >= 0:
        yield position
        position = text.find(query, position + 1)


def match_extracted(
    document_id: Hash, extracted: ExtractedSource, query: str, *, limit: int
) -> DocumentMatches:
    """Match one already verified extraction without replaying it a second time."""
    text = extracted.text
    structure = SourceStructure(
        document_id=document_id,
        parser=extracted.parser,
        regions=extracted.regions,
        limitations=extracted.limitations,
    )
    positions = literal_offsets(text, query)
    candidates = tuple(
        quote_span(text, structure, start, query) for start in islice(positions, limit)
    )
    return DocumentMatches(
        document=SearchDocument(
            document_id=document_id,
            structure_id=record_id(structure),
            text_length=len(text),
            limitations=structure.limitations,
            unavailable_regions=tuple(
                region for region in structure.regions if not region.available
            ),
        ),
        candidates=candidates,
        truncated=next(positions, None) is not None,
    )


def match_document(store: Store, document_id: Hash, query: str, *, limit: int) -> DocumentMatches:
    """Match validated nonempty text literally, retaining at most the caller's bound."""
    with SourceVerification(store) as sources:
        document = sources.read_document(document_id)
        return match_extracted(document_id, sources.document(document), query, limit=limit)
