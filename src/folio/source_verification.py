"""Finite operation-owned deterministic source and quotation verification."""

from collections import OrderedDict
from collections.abc import Mapping
from time import monotonic
from types import TracebackType
from typing import Final, Self, assert_never

from folio.contracts import FolioError, Hash, Record, canonical_bytes, record_id
from folio.extraction_models import (
    DEFAULT_INGEST_LIMITS,
    ExtractedSource,
    SourceStructure,
    validate_structure_text,
)
from folio.literal_index import ExtractionIndex, extraction_bytes, extraction_key
from folio.source_errors import SourceUnavailableError
from folio.source_models import Anchor, Document
from folio.source_objects import ObjectReadLimits, SourceObjects
from folio.source_parsers import replay_source, require_replay_backend
from folio.storage import Store

__all__ = ["SourceUnavailableError", "SourceVerification"]
_CONTEXT: Final = 32
_CACHE_BYTES: Final = 32 * 1024 * 1024
_CACHE_ENTRIES: Final = 4096
type _ExtractionKey = tuple[Hash, Hash, bytes]


class SourceVerificationDeadlineError(FolioError):
    """A finite request has no remaining time for another parser replay."""


class SourceVerification:
    """Reuse successful extraction and ancestry only during one owned operation."""

    def __init__(
        self,
        store: Store,
        records: Mapping[Hash, Record] | None = None,
        *,
        read_limits: ObjectReadLimits | None = None,
        deadline: float | None = None,
        index: ExtractionIndex | None = None,
    ) -> None:
        """Accept a caller-owned graph snapshot, including unpublished typed records.

        An optional shared index can supply an earlier successful replay only after this
        operation admits and hashes both live objects and the recorded backend is present.
        """
        self._objects: SourceObjects = SourceObjects(store, limits=read_limits)
        self._index: ExtractionIndex | None = index
        self._records: Mapping[Hash, Record] | None = records
        self._deadline: float | None = deadline
        self._extractions: OrderedDict[_ExtractionKey, tuple[ExtractedSource, int]] = OrderedDict()
        self._completed: OrderedDict[Hash, None] = OrderedDict()
        self._cache_bytes: int = 0
        self._active: bool = False
        self._entered: bool = False

    def __enter__(self) -> Self:
        """Start a single-use verification context."""
        if self._entered:
            msg = "Source verification context cannot be reused"
            raise FolioError(msg)
        self._active = True
        self._entered = True
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        _error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        """Accept success only after every used object's version and hash still match."""
        try:
            if error_type is None:
                self._objects.revalidate()
        finally:
            self._active = False
            self._extractions.clear()
            self._completed.clear()
            self._cache_bytes = 0
            self._objects.clear()

    def _document_record(self, identity: Hash) -> Document:
        if self._records is None:
            return self._objects.record(identity, Document)
        record = self._records.get(identity)
        match record:
            case Document():
                if record_id(record) != identity:
                    msg = "Source document record differs from its identity"
                    raise FolioError(msg)
                return record
            case None:
                msg = f"Source document unavailable: {identity}"
                raise SourceUnavailableError(msg)
            case Record():
                msg = f"Invalid Document record: {identity}"
                raise FolioError(msg)
            case _:
                assert_never(record)

    def _extract(self, document: Document) -> ExtractedSource:
        _ = self._remaining_replay_time()
        key = (document.source_sha256, document.text_sha256, canonical_bytes(document.parser))
        cached = self._extractions.get(key)
        if cached is not None:
            self._extractions.move_to_end(key)
            return cached[0]
        reused = self._index.lookup(extraction_key(document)) if self._index else None
        if reused is not None:
            # Same admission, hash and backend checks as replay, without the parser run.
            self._objects.observe("sources", document.source_sha256)
            self._objects.observe("texts", document.text_sha256)
            require_replay_backend(document.parser)
            _ = self._remaining_replay_time()
            self._remember(key, reused)
            return reused
        source = self._objects.read("sources", document.source_sha256)
        text = self._objects.read("texts", document.text_sha256)
        remaining = self._remaining_replay_time()
        limits = DEFAULT_INGEST_LIMITS
        if remaining < limits.wall_seconds:
            limits = limits.model_copy(update={"wall_seconds": remaining})
        try:
            extracted = replay_source(source, document.parser, limits)
        except FolioError:
            # A worker shortened to the enclosing deadline may report its own timeout.
            _ = self._remaining_replay_time()
            raise
        _ = self._remaining_replay_time()
        if text != extracted.text.encode("utf-8"):
            msg = "Extracted text differs from the recorded source parser replay"
            raise FolioError(msg)
        if self._index is not None:
            self._index.retain(extraction_key(document), extracted)
        self._remember(key, extracted)
        return extracted

    def _remaining_replay_time(self) -> float:
        worker_limit = DEFAULT_INGEST_LIMITS.wall_seconds
        if self._deadline is None:
            return worker_limit
        remaining = self._deadline - monotonic()
        if remaining <= 0:
            message = "Source verification reached its replay deadline"
            raise SourceVerificationDeadlineError(message)
        return min(remaining, worker_limit)

    def _remember(self, key: _ExtractionKey, extracted: ExtractedSource) -> None:
        size = extraction_bytes(extracted)
        if size <= _CACHE_BYTES:
            while self._extractions and (
                self._cache_bytes + size > _CACHE_BYTES or len(self._extractions) >= _CACHE_ENTRIES
            ):
                _, (_, removed) = self._extractions.popitem(last=False)
                self._cache_bytes -= removed
            self._extractions[key] = (extracted, size)
            self._cache_bytes += size

    def read_document(self, identity: Hash) -> Document:
        """Read a document dependency through this operation's object observations."""
        if not self._active:
            msg = "Source verification requires an active context"
            raise FolioError(msg)
        return self._document_record(identity)

    def read_anchor(self, identity: Hash) -> Anchor:
        """Load a retained anchor and recheck its identity when verification exits."""
        if not self._active:
            msg = "Source verification requires an active context"
            raise FolioError(msg)
        return self._objects.record(identity, Anchor)

    def document(self, document: Document) -> ExtractedSource:
        """Verify exact extraction and retained ancestry once per successful identity."""
        if not self._active:
            msg = "Source verification requires an active context"
            raise FolioError(msg)
        extracted = self._extract(document)
        current = document
        leaf = record_id(document)
        visited: set[Hash] = set()
        while (identity := record_id(current)) not in self._completed:
            if identity in visited:
                msg = "Revision lineage contains a cycle"
                raise FolioError(msg)
            visited.add(identity)
            if identity != leaf:
                _ = self._extract(current)
            if current.revision_of is None:
                break
            current = self._document_record(current.revision_of)
        for identity in visited:
            self._completed[identity] = None
            if len(self._completed) > _CACHE_ENTRIES:
                _ = self._completed.popitem(last=False)
        return extracted

    def anchor(self, anchor: Anchor) -> str:
        """Reject quote, span or bounded-context mismatch against verified extraction."""
        text = self.document(self._document_record(anchor.document_id)).text
        if not 0 <= anchor.start < anchor.end <= len(text):
            msg = "Anchor range falls outside its immutable document"
            raise FolioError(msg)
        if (
            text[anchor.start : anchor.end] != anchor.exact
            or text[max(0, anchor.start - _CONTEXT) : anchor.start] != anchor.prefix
            or text[anchor.end : anchor.end + _CONTEXT] != anchor.suffix
        ):
            msg = "Anchor quotation or context does not match its document"
            raise FolioError(msg)
        return anchor.exact

    def structure(self, structure: SourceStructure) -> None:
        """Reject fabricated locators, bounds, limitations and parser attribution."""
        extracted = self.document(self._document_record(structure.document_id))
        errors = validate_structure_text(structure, extracted.text)
        if errors:
            raise FolioError("; ".join(errors))
        expected = SourceStructure(
            document_id=structure.document_id,
            parser=extracted.parser,
            regions=extracted.regions,
            limitations=extracted.limitations,
        )
        if structure != expected:
            msg = "Source structure differs from recognized parser replay"
            raise FolioError(msg)
