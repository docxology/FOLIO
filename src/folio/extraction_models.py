"""Closed extraction boundaries and source-structure citation records."""

from typing import Final, Literal, Self

from pydantic import Field, model_validator

from folio.contracts import FolioError, Hash, Record
from folio.source_models import Document, ParserProvenance


class SourceRegion(Record):
    """A stable structural locator and an optional exact Unicode text span."""

    locator: str = Field(min_length=1)
    available: bool
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    reason: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def valid_availability(self) -> Self:
        """Keep available spans distinct from explicitly unavailable content."""
        if self.available:
            if self.start is None or self.end is None or self.end < self.start or self.reason:
                msg = "Available source regions require an ordered span and no reason"
                raise FolioError(msg)
        elif self.start is not None or self.end is not None or self.reason is None:
            msg = "Unavailable source regions require a reason and no span"
            raise FolioError(msg)
        return self


class SourceStructure(Record):
    """Replayable structural citations bound to one immutable document."""

    kind: Literal["source_structure"] = "source_structure"
    document_id: Hash
    parser: ParserProvenance
    regions: tuple[SourceRegion, ...]
    limitations: tuple[str, ...] = ()


class IngestLimits(Record):
    """Finite parser budgets; decoder limits are not a hard process RAM ceiling."""

    max_input_bytes: int = Field(default=32 * 1024 * 1024, gt=0, le=32 * 1024 * 1024)
    max_text_bytes: int = Field(default=8 * 1024 * 1024, gt=0, le=8 * 1024 * 1024)
    max_pages: int = Field(default=1000, gt=0, le=1000)
    max_regions: int = Field(default=100_000, gt=0, le=100_000)
    max_xml_depth: int = Field(default=128, gt=0, le=128)
    max_xml_nodes: int = Field(default=250_000, gt=0, le=250_000)
    max_xml_text_bytes: int = Field(default=32 * 1024 * 1024, gt=0, le=32 * 1024 * 1024)
    max_xml_name_bytes: int = Field(default=4096, gt=0, le=4096)
    max_xml_metadata_bytes: int = Field(default=4 * 1024 * 1024, gt=0, le=4 * 1024 * 1024)
    max_structure_metadata_bytes: int = Field(default=4 * 1024 * 1024, gt=0, le=4 * 1024 * 1024)
    max_archive_members: int = Field(default=4096, gt=0, le=4096)
    max_member_bytes: int = Field(default=16 * 1024 * 1024, gt=0, le=16 * 1024 * 1024)
    max_archive_total_bytes: int = Field(default=64 * 1024 * 1024, gt=0, le=64 * 1024 * 1024)
    max_compression_ratio: int = Field(default=200, gt=0, le=200)
    wall_seconds: float = Field(default=15.0, gt=0, le=15.0)
    cpu_seconds: int = Field(default=10, gt=0, le=10)
    max_decoded_stream_bytes: int = Field(default=8 * 1024 * 1024, gt=0, le=8 * 1024 * 1024)


DEFAULT_INGEST_LIMITS: Final = IngestLimits()


class ExtractedSource(Record):
    """Typed parser output before the immutable document identity exists."""

    text: str
    parser: ParserProvenance
    regions: tuple[SourceRegion, ...]
    limitations: tuple[str, ...] = ()


class StructuredIngestReceipt(Record):
    """Identities and exact typed records published by structured ingestion."""

    document_id: Hash
    document: Document
    structure_id: Hash
    structure: SourceStructure


class DocumentValidation(Record):
    """Successful deterministic replay of the document and revision lineage."""

    document_id: Hash
    valid: Literal[True] = True
    parser: ParserProvenance
    text_length: int = Field(ge=0)
    structure_id: Hash
    limitations: tuple[str, ...] = ()


def validate_structure_text(structure: SourceStructure, text: str) -> tuple[str, ...]:
    """Pure bounds and locator validation against exact stored Unicode text."""
    errors: list[str] = []
    locators: set[str] = set()
    for region in structure.regions:
        if region.locator in locators:
            errors.append(f"Duplicate source locator: {region.locator}")
        locators.add(region.locator)
        if region.available and (region.end is None or region.end > len(text)):
            errors.append(f"Source region exceeds document text: {region.locator}")
    return tuple(errors)
