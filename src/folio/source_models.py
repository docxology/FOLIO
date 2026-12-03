"""Stable source and quotation record schemas, without service dependencies."""

from typing import Literal, Self

from pydantic import Field, model_validator

from folio.contracts import FolioError, Hash, Record


class ParserProvenance(Record):
    """The complete extraction policy bound into a document's identity."""

    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    encoding: Literal["utf-8"] = "utf-8"
    normalization: Literal["none"] = "none"
    newline_policy: Literal["preserve"] = "preserve"


class Document(Record):
    """Bind original bytes, exact extracted text, provenance, and revision lineage."""

    kind: Literal["document"] = "document"
    source_sha256: Hash
    text_sha256: Hash
    parser: ParserProvenance
    revision_of: Hash | None = None


class Anchor(Record):
    """A nonempty half-open span measured in Python Unicode code points."""

    kind: Literal["anchor"] = "anchor"
    document_id: Hash
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    exact: str = Field(min_length=1)
    prefix: str
    suffix: str
    offset_unit: Literal["unicode_codepoint"] = "unicode_codepoint"

    @model_validator(mode="after")
    def valid_span(self) -> Self:
        """Reject empty spans and quotations inconsistent with their extent."""
        if self.end <= self.start or len(self.exact) != self.end - self.start:
            message = "Anchor must describe a nonempty exact Unicode span"
            raise FolioError(message)
        return self
