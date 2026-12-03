"""Relocation preserves original quotations and requires explicit independent review."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.contracts import FolioError, canonical_bytes
from folio.reanchor import propose_reanchor, review_reanchor
from folio.reanchor_models import REANCHOR_CANDIDATE_LIMIT, ReanchorReview, ReanchorReviewSpec
from folio.records import put_record, verify_workspace
from folio.source import Anchor, resolve_anchor
from tests.reanchor_fixtures import REVIEWED_AT, review_spec, sources


def test_proposal_retains_exact_candidate_when_quote_moves_in_revision(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "new prefix quote suffix")
    original = canonical_bytes(fixture.store.get_record(fixture.anchor_id, Anchor))
    # When
    _, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    # Then
    assert len(proposal.candidates) == 1
    assert proposal.candidates[0].start == 11
    assert proposal.candidates[0].exact == "quote"
    assert proposal.candidates[0].locators == ("utf8/text",)
    assert not proposal.truncated
    assert canonical_bytes(fixture.store.get_record(fixture.anchor_id, Anchor)) == original
    assert len(tuple(fixture.store.iter_record_bytes())) == 4


def test_acceptance_creates_new_anchor_when_candidate_is_explicitly_selected(
    tmp_path: Path,
) -> None:
    # Given
    fixture = sources(tmp_path, "quote first quote second")
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    # When
    receipt = review_reanchor(fixture.store, proposal_id, review_spec(candidate=1))
    # Then
    assert receipt.new_anchor is not None
    assert receipt.new_anchor.start == 12
    assert receipt.new_anchor.document_id == fixture.target_id
    assert receipt.new_anchor_id is not None
    assert resolve_anchor(fixture.store, receipt.new_anchor_id) == "quote"
    assert resolve_anchor(fixture.store, fixture.anchor_id) == "quote"
    assert fixture.store.get_record(fixture.anchor_id, Anchor).document_id == fixture.original_id
    assert verify_workspace(fixture.store) == ()


def test_rejection_creates_only_review_when_quote_has_no_candidate(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "changed passage")
    proposal_id, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    before = len(tuple(fixture.store.iter_record_bytes()))
    # When
    receipt = review_reanchor(fixture.store, proposal_id, review_spec("rejected", None))
    # Then
    assert proposal.candidates == ()
    assert receipt.new_anchor is None
    assert receipt.new_anchor_id is None
    assert len(tuple(fixture.store.iter_record_bytes())) == before + 1
    assert verify_workspace(fixture.store) == ()


@pytest.mark.parametrize("candidate", [1, 20])
def test_unknown_candidate_refuses_before_write_when_accepting(
    tmp_path: Path, candidate: int
) -> None:
    # Given
    fixture = sources(tmp_path)
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="candidate"):
        _ = review_reanchor(fixture.store, proposal_id, review_spec(candidate=candidate))
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_unique_candidate_still_requires_selection_when_review_is_parsed() -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = review_spec(candidate=None)


def test_acceptance_refuses_when_no_exact_candidate_exists(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "different text")
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="candidate"):
        _ = review_reanchor(fixture.store, proposal_id, review_spec())
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_bounded_candidates_are_explicit_when_repetitions_exceed_limit(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "quote " * (REANCHOR_CANDIDATE_LIMIT + 1))
    # When
    _, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    # Then
    assert proposal.truncated
    assert len(proposal.candidates) == REANCHOR_CANDIDATE_LIMIT
    assert proposal.candidates[-1].start == 6 * (REANCHOR_CANDIDATE_LIMIT - 1)


def test_conflicting_reviews_survive_when_readers_disagree(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    accepted = review_reanchor(fixture.store, proposal_id, review_spec())
    rejected_spec = ReanchorReviewSpec(
        decision="rejected",
        reviewer="second reader",
        rationale="context disputed",
        reviewed_at=REVIEWED_AT,
    )
    # When
    rejected = review_reanchor(fixture.store, proposal_id, rejected_spec)
    # Then
    assert rejected.review_id != accepted.review_id
    assert fixture.store.get_record(accepted.review_id, ReanchorReview).decision == "accepted"
    assert fixture.store.get_record(rejected.review_id, ReanchorReview).decision == "rejected"
    assert verify_workspace(fixture.store) == ()


def test_fabricated_context_refuses_when_proposal_is_imported(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    _, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    candidate = proposal.candidates[0].model_copy(update={"prefix": "fabricated"})
    changed = proposal.model_copy(update={"candidates": (candidate,)})
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="replay"):
        _ = put_record(changed, fixture.store)
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_missing_candidate_refuses_when_truncation_claim_is_fabricated(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "quote quote")
    _, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    changed = proposal.model_copy(update={"candidates": proposal.candidates[:1]})
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="replay"):
        _ = put_record(changed, fixture.store)
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_fabricated_locator_refuses_when_proposal_is_imported(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    _, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    candidate = proposal.candidates[0].model_copy(update={"locators": ("pdf/page/999",)})
    changed = proposal.model_copy(update={"candidates": (candidate,)})
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="replay"):
        _ = put_record(changed, fixture.store)
    assert tuple(fixture.store.iter_record_bytes()) == before


@pytest.mark.parametrize("field", ["original_anchor_id", "target_document_id"])
def test_wrong_reference_type_refuses_when_proposal_is_imported(tmp_path: Path, field: str) -> None:
    # Given
    fixture = sources(tmp_path)
    _, proposal = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    identity = fixture.target_id if field == "original_anchor_id" else fixture.anchor_id
    changed = proposal.model_copy(update={field: identity})
    before = tuple(fixture.store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="existing"):
        _ = put_record(changed, fixture.store)
    assert tuple(fixture.store.iter_record_bytes()) == before
