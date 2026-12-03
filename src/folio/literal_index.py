"""Process-wide verified extraction reuse with codepoint-trigram candidate filters.

An entry stores only a successful parser replay keyed by exact source/text hashes,
complete parser provenance and ``INDEX_VERSION``. It never authorizes a read: each
reuse re-hashes both live objects and rechecks the recorded parser backend first.
"""

from dataclasses import dataclass
from typing import Final

from folio.bounded_lru import BoundedLru
from folio.contracts import Hash, canonical_bytes
from folio.extraction_models import ExtractedSource
from folio.source_models import Document

INDEX_VERSION: Final = 1
MAX_INDEX_ENTRIES: Final = 4096
MAX_INDEX_BYTES: Final = 128 * 1024 * 1024
MAX_TRIGRAM_CODEPOINTS: Final = 1024 * 1024
_TRIGRAM_BYTES: Final = 96
_TRIGRAM: Final = 3

type ExtractionKey = tuple[int, Hash, Hash, bytes]


@dataclass(frozen=True, slots=True)
class _Entry:
    extracted: ExtractedSource
    trigrams: frozenset[str] | None


def extraction_key(document: Document) -> ExtractionKey:
    """Bind a reusable extraction to exact bytes, parser provenance and index format."""
    return (
        INDEX_VERSION,
        document.source_sha256,
        document.text_sha256,
        canonical_bytes(document.parser),
    )


def extraction_bytes(extracted: ExtractedSource) -> int:
    """Estimate retained text and structural metadata bytes."""
    return len(extracted.text.encode("utf-8")) + sum(
        len(region.locator.encode("utf-8")) + len((region.reason or "").encode("utf-8"))
        for region in extracted.regions
    )


def codepoint_trigrams(text: str) -> frozenset[str]:
    """Collect every contiguous three-codepoint substring of exact text."""
    return frozenset(text[index : index + _TRIGRAM] for index in range(len(text) - _TRIGRAM + 1))


class ExtractionIndex:
    """Bounded, thread-safe reuse of previously verified successful parser replays."""

    def __init__(
        self, *, max_entries: int = MAX_INDEX_ENTRIES, max_bytes: int = MAX_INDEX_BYTES
    ) -> None:
        """Fix entry and byte budgets."""
        self._entries: BoundedLru[ExtractionKey, _Entry] = BoundedLru(
            max_entries=max_entries, max_weight=max_bytes
        )

    def lookup(self, key: ExtractionKey) -> ExtractedSource | None:
        """Return a candidate extraction; the caller must verify live objects before use."""
        entry = self._entries.get(key)
        return None if entry is None else entry.extracted

    def retain(self, key: ExtractionKey, extracted: ExtractedSource) -> None:
        """Retain one successful replay whose text bytes matched the recorded hash."""
        _ = self._entries.put(key, _Entry(extracted, None), extraction_bytes(extracted))

    def may_contain(self, key: ExtractionKey, extracted: ExtractedSource, query: str) -> bool:
        """Return False only when this exact indexed text lacks a query codepoint trigram."""
        if len(query) < _TRIGRAM:
            return True
        entry = self._entries.get(key)
        if entry is None or entry.extracted is not extracted:
            return True
        trigrams = entry.trigrams
        if trigrams is None:
            if len(extracted.text) > MAX_TRIGRAM_CODEPOINTS:
                return True
            trigrams = codepoint_trigrams(extracted.text)
            weight = extraction_bytes(extracted) + _TRIGRAM_BYTES * len(trigrams)
            _ = self._entries.put(key, _Entry(extracted, trigrams), weight)
        return all(
            query[index : index + _TRIGRAM] in trigrams
            for index in range(len(query) - _TRIGRAM + 1)
        )

    def clear(self) -> None:
        """Release every retained extraction and trigram set."""
        self._entries.clear()

    def usage(self) -> tuple[int, int]:
        """Report retained entry count and estimated bytes."""
        return self._entries.usage()
