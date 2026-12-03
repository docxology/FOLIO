"""Captured additive v0.2 records retain their original canonical identities."""

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from folio.contracts import canonical_bytes, record_id
from folio.records import parse_record
from tests.test_legacy_identity import CanonicalCase

CASES = TypeAdapter(tuple[CanonicalCase, ...]).validate_json(
    (Path(__file__).parent / "fixtures" / "v02-canonical.json").read_bytes(),
)


@pytest.mark.parametrize("case", CASES, ids=[case.kind for case in CASES])
def test_v02_additive_records_keep_canonical_bytes_and_ids(case: CanonicalCase) -> None:
    # Given: expected bytes were retained independently in the verified v0.2 bundle.
    original = case.input_json.encode()
    # When
    record = parse_record(original)
    # Then
    assert canonical_bytes(record).decode() == case.canonical_json
    assert record_id(record) == case.canonical_sha256
