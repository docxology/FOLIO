"""Inquiry creation retains a bounded, explicit and revisioned universe."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError, record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_validation import validate_inquiry_references
from folio.records import verify_workspace
from folio.source import ingest, make_anchor
from tests.domain_fixtures import frame, inquiry_fixture


def test_create_inquiry_publishes_explicit_universe_when_refs_resolve(tmp_path: Path) -> None:
    # Given: real source bytes, an exact anchor and an independently preserved frame.
    store, spec = inquiry_fixture(tmp_path)
    # When: the inquiry is created.
    identity, inquiry = create_inquiry(store, spec)
    # Then: the exact universe is addressable and passes shared workspace integrity.
    assert store.get_record(identity, InquiryObject) == inquiry
    assert inquiry.anchor_ids == spec.anchor_ids
    assert verify_workspace(store) == ()


def test_inquiry_rejects_anchor_outside_documents_when_created(tmp_path: Path) -> None:
    # Given: an anchor belongs to a document excluded from the inquiry.
    store, spec = inquiry_fixture(tmp_path)
    source = tmp_path / "other.txt"
    _ = source.write_text("other", encoding="utf-8")
    document_id, _ = ingest(source, store)
    anchor_id, _ = make_anchor(store, document_id, 0, 5)
    invalid = InquirySpec.model_validate(spec.model_dump() | {"anchor_ids": (anchor_id,)})
    before = tuple(store.iter_record_bytes())
    # When / Then: validation rejects publication without leaving a partial inquiry.
    with pytest.raises(FolioError):
        _ = create_inquiry(store, invalid)
    assert tuple(store.iter_record_bytes()) == before


@pytest.mark.parametrize("field", ["document_ids", "anchor_ids", "frame_ids"])
def test_inquiry_rejects_duplicate_ids_when_parsed(tmp_path: Path, field: str) -> None:
    # Given: the same member appears twice in one explicit membership set.
    _, spec = inquiry_fixture(tmp_path)
    # When / Then: duplicate membership cannot inflate the inquiry universe.
    with pytest.raises(ValidationError):
        _ = InquirySpec.model_validate(spec.model_dump() | {field: ("a" * 64, "a" * 64)})


@pytest.mark.parametrize(
    ("field", "count"), [("document_ids", 201), ("anchor_ids", 201), ("frame_ids", 31)]
)
def test_inquiry_rejects_oversized_universe_when_parsed(
    tmp_path: Path, field: str, count: int
) -> None:
    # Given: unique members exceed one explicit universe cardinality bound.
    _, spec = inquiry_fixture(tmp_path)
    identities = tuple(f"{number:064x}" for number in range(count))
    # When / Then: the trust boundary refuses the unbounded request.
    with pytest.raises(ValidationError):
        _ = InquirySpec.model_validate(spec.model_dump() | {field: identities})


@pytest.mark.parametrize("field", ["document_ids", "anchor_ids", "frame_ids"])
def test_inquiry_rejects_wrong_kind_when_created(tmp_path: Path, field: str) -> None:
    # Given: every ID exists but identifies the wrong kind for its field.
    store, spec = inquiry_fixture(tmp_path)
    identity = spec.frame_ids[0] if field != "frame_ids" else spec.document_ids[0]
    invalid = InquirySpec.model_validate(spec.model_dump() | {field: (identity,)})
    # When / Then: existence alone cannot satisfy a typed membership reference.
    with pytest.raises(FolioError):
        _ = create_inquiry(store, invalid)


def test_inquiry_rejects_grid_beyond_bound_when_refs_resolve(tmp_path: Path) -> None:
    # Given: legal individual cardinalities would expand to more than 10,000 cells.
    store, spec = inquiry_fixture(tmp_path)
    document_id = spec.document_ids[0]
    identities = tuple(make_anchor(store, document_id, 0, end)[0] for end in range(1, 12))
    large = frame(positions=tuple(f"p{number}" for number in range(1000)))
    frame_id = store.put_record(large)
    invalid = InquirySpec.model_validate(
        spec.model_dump() | {"anchor_ids": identities, "frame_ids": (frame_id,)}
    )
    # When / Then: the resolved anchor-position product is bounded before publication.
    with pytest.raises(FolioError):
        _ = create_inquiry(store, invalid)


def test_inquiry_revision_preserves_key_when_version_increases(tmp_path: Path) -> None:
    # Given: one immutable inquiry with a separately authored next question.
    store, spec = inquiry_fixture(tmp_path)
    original_id, original = create_inquiry(store, spec)
    revision = InquirySpec.model_validate(
        spec.model_dump() | {"version": 2, "revision_of": original_id, "question": "What changed?"}
    )
    # When: a same-key increasing revision is published.
    revised_id, revised = create_inquiry(store, revision)
    # Then: both versions remain independently addressable.
    assert revised.revision_of == original_id
    assert store.get_record(original_id, InquiryObject) == original
    assert revised_id != original_id


@pytest.mark.parametrize(
    "change",
    [{"version": 2}, {"version": 1}, {"version": 2, "key": "different"}],
)
def test_inquiry_rejects_invalid_revision_when_resolved(
    tmp_path: Path, change: dict[str, str | int]
) -> None:
    # Given: a proposed successor has missing ancestry, repeated version or changed key.
    store, spec = inquiry_fixture(tmp_path)
    original_id, _ = create_inquiry(store, spec)
    changes = {"revision_of": original_id} | change
    if change == {"version": 2}:
        changes["revision_of"] = "f" * 64
    invalid = InquirySpec.model_validate(spec.model_dump() | changes)
    # When / Then: invalid revision linkage fails before a new record is written.
    with pytest.raises(FolioError):
        _ = create_inquiry(store, invalid)


def test_pure_inquiry_validator_reports_missing_refs_when_store_is_absent(tmp_path: Path) -> None:
    # Given: a fully parsed inquiry whose referenced records are unavailable.
    _, spec = inquiry_fixture(tmp_path)
    inquiry = InquiryObject.model_validate(spec.model_dump())
    # When: pure reference validation sees only the inquiry itself.
    failures = validate_inquiry_references(inquiry, {record_id(inquiry): inquiry})
    # Then: every independent kind of missing membership remains explicit.
    assert len(failures) == 3


def test_inquiry_rejects_reauthored_original_when_key_already_exists(tmp_path: Path) -> None:
    # Given: an original inquiry key already has its immutable first definition.
    store, spec = inquiry_fixture(tmp_path)
    _ = create_inquiry(store, spec)
    reauthored = InquirySpec.model_validate(spec.model_dump() | {"question": "A new question?"})
    original = tuple(store.iter_record_bytes())
    # When / Then: reusing the stable key requires an explicit successor record.
    with pytest.raises(FolioError):
        _ = create_inquiry(store, reauthored)
    assert tuple(store.iter_record_bytes()) == original
