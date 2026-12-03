"""Captured v0.1 wire inputs retain their exact canonical bytes and identities."""

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from folio.contracts import Hash, Record, canonical_bytes, record_id
from folio.records import parse_record


class CanonicalCase(Record):
    """A captured pre-expansion input and independent expected wire identity."""

    kind: str
    input_json: str
    canonical_json: str
    canonical_sha256: Hash


CASES = TypeAdapter(tuple[CanonicalCase, ...]).validate_json(
    (Path(__file__).parent / "fixtures" / "v01-canonical.json").read_bytes(),
)


@pytest.mark.parametrize("case", CASES, ids=[case.kind for case in CASES])
def test_v01_defaults_and_canonical_bytes_remain_compatible(case: CanonicalCase) -> None:
    # Given: inputs were captured before expansion with default fields omitted.
    original = case.input_json.encode()
    # When
    record = parse_record(original)
    # Then
    assert canonical_bytes(record).decode() == case.canonical_json
    assert record_id(record) == case.canonical_sha256
