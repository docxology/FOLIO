"""Exact deterministic source extraction and immutable Unicode quotation anchors."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import TypeAdapter, ValidationError

from folio.bundle_files import FileVersion
from folio.contracts import FolioError, Hash, record_id
from folio.extraction_models import (
    DEFAULT_INGEST_LIMITS,
    DocumentValidation,
    ExtractedSource,
    IngestLimits,
    SourceStructure,
    StructuredIngestReceipt,
)
from folio.source_models import Anchor, Document, ParserProvenance
from folio.source_objects import ObjectReadLimits
from folio.source_parsers import SourceFormat, parse_source
from folio.source_verification import SourceVerification
from folio.storage import Store

__all__ = [
    "DEFAULT_INGEST_LIMITS",
    "Anchor",
    "AnchorVerification",
    "Document",
    "DocumentValidation",
    "IngestLimits",
    "ParserProvenance",
    "SourceStructure",
    "StructuredIngestReceipt",
    "anchor_from_verified_text",
    "ingest",
    "ingest_structured",
    "ingest_structured_bytes",
    "make_anchor",
    "read_document_text",
    "read_source_structure",
    "resolve_anchor",
    "validate_anchor",
    "validate_document",
    "validate_source",
    "validate_source_structure",
]
_CONTEXT: Final = 32
_SOURCE_FORMAT: Final = TypeAdapter(SourceFormat)


@dataclass(frozen=True, slots=True)
class AnchorVerification:
    """Match a submitted selection under a bounded replay policy."""

    expected_exact: str
    read_limits: ObjectReadLimits
    deadline: float


def _validated_extraction(store: Store, document: Document) -> ExtractedSource:
    with SourceVerification(store) as verification:
        return verification.document(document)


def _read_extraction(
    store: Store,
    document_id: Hash,
    *,
    read_limits: ObjectReadLimits | None = None,
    deadline: float | None = None,
) -> ExtractedSource:
    with SourceVerification(store, read_limits=read_limits, deadline=deadline) as verification:
        return verification.document(verification.read_document(document_id))


def validate_document(store: Store, document: Document) -> None:
    """Verify source extraction and each retained revision ancestor."""
    _ = _validated_extraction(store, document)


def _read_source(path: Path, limits: IngestLimits) -> bytes:
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as handle:
            metadata = os.fstat(handle.fileno())
            if not stat.S_ISREG(metadata.st_mode):
                msg = "Source must be a regular file"
                raise FolioError(msg)
            if metadata.st_size > limits.max_input_bytes:
                msg = "Source exceeds input byte budget"
                raise FolioError(msg)
            data = handle.read(limits.max_input_bytes + 1)
            if len(data) > limits.max_input_bytes:
                msg = "Source exceeds input byte budget"
                raise FolioError(msg)
            observed = FileVersion.from_stat(metadata)
            if (
                len(data) != observed.size
                or FileVersion.from_stat(os.fstat(handle.fileno())) != observed
                or FileVersion.from_stat(path.stat(follow_symlinks=False)) != observed
            ):
                msg = "Source changed during intake"
                raise FolioError(msg)
    except OSError as error:
        msg = f"Source could not be read: {error.strerror}"
        raise FolioError(msg) from error
    return data


def _format(path: Path) -> SourceFormat:
    try:
        return _SOURCE_FORMAT.validate_python(path.suffix.lower(), strict=True)
    except ValidationError as error:
        msg = "Supported source formats are UTF-8 .txt/.md, DOCX and PDF"
        raise FolioError(msg) from error


def _publish(
    store: Store, data: bytes, extracted: ExtractedSource, revision_of: Hash | None
) -> tuple[Hash, Document]:
    document = Document(
        source_sha256=store.put_blob(data, area="sources"),
        text_sha256=store.put_blob(extracted.text.encode("utf-8"), area="texts"),
        parser=extracted.parser,
        revision_of=revision_of,
    )
    return store.put_record(document), document


def _prepare_ingest(
    path: Path, store: Store, revision_of: Hash | None, limits: IngestLimits
) -> tuple[bytes, ExtractedSource]:
    with SourceVerification(store) as verification:
        if revision_of is not None:
            _ = verification.document(verification.read_document(revision_of))
        source_format = _format(path)
        data = _read_source(path, limits)
        return data, parse_source(data, source_format, limits)


def ingest(path: Path, store: Store, *, revision_of: Hash | None = None) -> tuple[Hash, Document]:
    """Ingest source bytes; retain legacy UTF-8 identities exactly."""
    data, extracted = _prepare_ingest(path, store, revision_of, DEFAULT_INGEST_LIMITS)
    return _publish(store, data, extracted, revision_of)


def ingest_structured(
    path: Path,
    store: Store,
    *,
    revision_of: Hash | None = None,
    limits: IngestLimits = DEFAULT_INGEST_LIMITS,
) -> StructuredIngestReceipt:
    """Publish exact original/extracted bytes and their deterministic citation map."""
    data, extracted = _prepare_ingest(path, store, revision_of, limits)
    return _publish_structured(store, data, extracted, revision_of)


def ingest_structured_bytes(
    store: Store,
    data: bytes,
    source_format: SourceFormat,
) -> StructuredIngestReceipt:
    """Ingest supplied bytes with the same parser and identity rules as file intake."""
    extracted = parse_source(data, source_format, DEFAULT_INGEST_LIMITS)
    return _publish_structured(store, data, extracted, None)


def _publish_structured(
    store: Store,
    data: bytes,
    extracted: ExtractedSource,
    revision_of: Hash | None,
) -> StructuredIngestReceipt:
    document_id, document = _publish(store, data, extracted, revision_of)
    structure = _structure(document_id, extracted)
    return StructuredIngestReceipt(
        document_id=document_id,
        document=document,
        structure_id=store.put_record(structure),
        structure=structure,
    )


def _structure(document_id: Hash, extracted: ExtractedSource) -> SourceStructure:
    return SourceStructure(
        document_id=document_id,
        parser=extracted.parser,
        regions=extracted.regions,
        limitations=extracted.limitations,
    )


def read_document_text(store: Store, document_id: Hash) -> str:
    """Read exact Unicode text only after recognized deterministic parser replay."""
    return _read_extraction(store, document_id).text


def read_source_structure(store: Store, document_id: Hash) -> SourceStructure:
    """Reconstruct the exact citation map without writing legacy records."""
    return _structure(document_id, _read_extraction(store, document_id))


def validate_source_structure(store: Store, structure: SourceStructure) -> None:
    """Reject fabricated locators, bounds, limitations and parser attribution."""
    with SourceVerification(store) as verification:
        verification.structure(structure)


def validate_source(store: Store, document_id: Hash) -> DocumentValidation:
    """Return a finite successful verification receipt without publishing records."""
    extracted = _read_extraction(store, document_id)
    structure = _structure(document_id, extracted)
    return DocumentValidation(
        document_id=document_id,
        parser=structure.parser,
        text_length=len(extracted.text),
        structure_id=record_id(structure),
        limitations=structure.limitations,
    )


def make_anchor(
    store: Store,
    document_id: Hash,
    start: int,
    end: int,
    *,
    verification: AnchorVerification | None = None,
) -> tuple[Hash, Anchor]:
    """Capture a quotation and bounded context from a verified document."""
    text = _read_extraction(
        store,
        document_id,
        read_limits=verification.read_limits if verification else None,
        deadline=verification.deadline if verification else None,
    ).text
    anchor = anchor_from_verified_text(document_id, text, start, end)
    if verification is not None and anchor.exact != verification.expected_exact:
        msg = "Selected text does not match the verified source at these offsets"
        raise FolioError(msg)
    return store.put_record(anchor), anchor


def anchor_from_verified_text(document_id: Hash, text: str, start: int, end: int) -> Anchor:
    """Build a quotation candidate for a caller that has already verified the text."""
    if not 0 <= start < end <= len(text):
        msg = "Anchor range must be nonempty and inside the document"
        raise FolioError(msg)
    return Anchor(
        document_id=document_id,
        start=start,
        end=end,
        exact=text[start:end],
        prefix=text[max(0, start - _CONTEXT) : start],
        suffix=text[end : end + _CONTEXT],
    )


def validate_anchor(store: Store, anchor: Anchor) -> str:
    """Verify an anchor before publication and return its exact quotation."""
    with SourceVerification(store) as verification:
        return verification.anchor(anchor)


def resolve_anchor(store: Store, anchor_id: Hash) -> str:
    """Resolve an immutable anchor after checking its document and quotation."""
    with SourceVerification(store) as verification:
        return verification.anchor(verification.read_anchor(anchor_id))
