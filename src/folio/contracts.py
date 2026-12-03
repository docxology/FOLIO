"""Immutable wire records and deterministic content identities."""

import hashlib
import json
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Record(BaseModel):
    """Closed, immutable versioned boundary record."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, strict=True, extra="forbid", allow_inf_nan=False
    )
    schema_version: Literal["0.1"] = "0.1"


class FolioError(ValueError):
    """A domain or integrity failure safe to report at the CLI boundary."""

    def __init__(self, message: str) -> None:
        """Retain the specific failed contract."""
        super().__init__(message)


def canonical_bytes(record: Record) -> bytes:
    """Encode a record deterministically, independently of JSON key order."""
    return (
        json.dumps(
            record.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def record_id(record: Record) -> Hash:
    """Identify every semantic field, including schema and provenance."""
    return hashlib.sha256(canonical_bytes(record)).hexdigest()
