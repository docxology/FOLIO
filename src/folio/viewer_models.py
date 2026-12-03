"""Finite export budgets and source-bound offline viewer receipts."""

from pathlib import Path
from typing import Literal

from pydantic import Field

from folio.contracts import Hash, Record


class ViewerLimits(Record):
    """Bound the entire HTML file without omitting any selected inquiry data."""

    max_bytes: int = Field(default=8 * 1024 * 1024, gt=0, le=8 * 1024 * 1024)


class ViewerReceipt(Record):
    """Identify a newly created, immutable snapshot of a validated inquiry."""

    kind: Literal["offline_viewer"] = "offline_viewer"
    inquiry_id: Hash
    destination: Path
    bytes_written: int = Field(gt=0)
    sha256: Hash
    document_count: int = Field(ge=0)
    passage_count: int = Field(ge=0)
    cell_count: int = Field(ge=0)
