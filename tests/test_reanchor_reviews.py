"""Review import boundaries reject inconsistent anchors and fabricated decisions."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError
from folio.reanchor import propose_reanchor, review_reanchor
from folio.reanchor_models import REANCHOR_CANDIDATE_LIMIT, ReanchorReview, ReanchorReviewSpec
from folio.records import put_record
from folio.source_models import Document
from tests.reanchor_fixtures import REVIEWED_AT, review_spec, sources


def test_wrong_selected_anchor_refuses_when_review_is_imported(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "prefix quote moved")
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    review = ReanchorReview(
        proposal_id=proposal_id,
        decision="accepted",
        selected_candidate=0,
        new_anchor_id=fixture.anchor_id,
        reviewer="reader",
        rationale="checked",
        reviewed_at=REVIEWED_AT,
    )
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="selected candidate"):
        _ = put_record(review, fixture.store)
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_wrong_proposal_type_refuses_when_review_is_saved(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError):
        _ = review_reanchor(fixture.store, fixture.anchor_id, review_spec())
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_fabricated_spec_refuses_when_acceptance_omits_explicit_selection(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    spec = review_spec().model_copy(update={"selected_candidate": None})
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(ValidationError):
        _ = review_reanchor(fixture.store, proposal_id, spec)
    assert tuple(fixture.store.iter_record_bytes()) == before


@pytest.mark.parametrize("field", ["reviewer", "rationale"])
def test_blank_authorship_refuses_when_review_is_parsed(field: str) -> None:
    # Given
    data = review_spec().model_dump() | {field: "  "}
    # When / Then
    with pytest.raises(ValidationError):
        _ = ReanchorReviewSpec.model_validate(data)


def test_naive_timestamp_refuses_when_review_is_parsed() -> None:
    # Given
    data = review_spec().model_dump() | {"reviewed_at": REVIEWED_AT.replace(tzinfo=None)}
    # When / Then
    with pytest.raises(ValidationError):
        _ = ReanchorReviewSpec.model_validate(data)


def test_fabricated_review_shape_refuses_when_record_is_imported(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    receipt = review_reanchor(fixture.store, proposal_id, review_spec())
    malformed = receipt.review.model_copy(update={"decision": "rejected"})
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="shape"):
        _ = put_record(malformed, fixture.store)
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_truncated_proposal_accepts_only_explicit_choice_when_reviewed(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "quote " * (REANCHOR_CANDIDATE_LIMIT + 1))
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    # When
    receipt = review_reanchor(
        fixture.store, proposal_id, review_spec(candidate=REANCHOR_CANDIDATE_LIMIT - 1)
    )
    # Then
    assert receipt.new_anchor is not None
    assert receipt.new_anchor.start == 6 * (REANCHOR_CANDIDATE_LIMIT - 1)


def test_corrupt_source_refuses_before_review_write_when_original_is_unavailable(
    tmp_path: Path,
) -> None:
    # Given
    fixture = sources(tmp_path)
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    original = fixture.store.get_record(fixture.original_id, Document)
    _ = (fixture.store.workspace / "sources" / original.source_sha256).write_bytes(b"tampered")
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="SHA-256"):
        _ = review_reanchor(fixture.store, proposal_id, review_spec())
    assert tuple(fixture.store.iter_record_bytes()) == before
