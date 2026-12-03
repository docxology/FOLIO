"""Observed citation integrity, independent of revision freshness and judgments."""

from typing import Literal

from folio.contracts import Record

type EligibilityState = Literal["verified", "unavailable", "mismatch"]
type CitationEligibility = Literal["unchecked", "verified", "unavailable", "mismatch"]


class RecordEligibility(Record):
    """The observed integrity of a record's required reference closure."""

    state: EligibilityState
    reasons: tuple[str, ...] = ()
