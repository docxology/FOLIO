"""Closed JSON messages for the task-owned PDF parser process."""

from pathlib import Path
from typing import Self

from pydantic import model_validator

from folio.contracts import FolioError, Record
from folio.extraction_models import ExtractedSource, IngestLimits


class PDFWorkerRequest(Record):
    """Parent-selected private file paths and finite parser budgets."""

    source: Path
    response: Path
    limits: IngestLimits


class PDFWorkerResponse(Record):
    """Exactly one successful extraction or explicit parser failure."""

    result: ExtractedSource | None = None
    error: str | None = None

    @model_validator(mode="after")
    def one_outcome(self) -> Self:
        """Prevent an empty response from being mistaken for extracted empty text."""
        if (self.result is None) == (self.error is None):
            message = "PDF worker response requires exactly one outcome"
            raise FolioError(message)
        return self
