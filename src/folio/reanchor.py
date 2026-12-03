"""Exact-quote relocation proposals with explicit append-only review acceptance."""

from typing import assert_never

from folio import records as record_registry
from folio.contracts import FolioError, Hash, record_id
from folio.reanchor_check import build_proposal, validate_reanchor_record
from folio.reanchor_models import (
    ReanchorProposal,
    ReanchorReceipt,
    ReanchorReview,
    ReanchorReviewSpec,
)
from folio.source_models import Anchor
from folio.storage import Store


def propose_reanchor(
    store: Store, anchor_id: Hash, target_document_id: Hash
) -> tuple[Hash, ReanchorProposal]:
    """Save deterministic exact candidates without creating or moving an Anchor."""
    proposal = build_proposal(store, anchor_id, target_document_id)
    return record_registry.put_record(proposal, store), proposal


def review_reanchor(store: Store, proposal_id: Hash, spec: ReanchorReviewSpec) -> ReanchorReceipt:
    """Retain one independent decision; acceptance requires an explicit candidate."""
    checked = ReanchorReviewSpec.model_validate(spec.model_dump())
    proposal = store.get_record(proposal_id, ReanchorProposal)
    validate_reanchor_record(store, proposal, record_registry.load_records(store))
    anchor: Anchor | None = None
    match checked.decision:
        case "accepted":
            selected = checked.selected_candidate
            if selected is None or selected >= len(proposal.candidates):
                message = "Accepted reanchor review requires an existing selected candidate"
                raise FolioError(message)
            candidate = proposal.candidates[selected]
            anchor = Anchor(
                document_id=proposal.target_document_id,
                start=candidate.start,
                end=candidate.end,
                exact=candidate.exact,
                prefix=candidate.prefix,
                suffix=candidate.suffix,
            )
        case "rejected":
            pass
        case _:
            assert_never(checked.decision)
    anchor_id = record_id(anchor) if anchor is not None else None
    review = ReanchorReview(
        decision=checked.decision,
        selected_candidate=checked.selected_candidate,
        reviewer=checked.reviewer,
        rationale=checked.rationale,
        reviewed_at=checked.reviewed_at,
        proposal_id=proposal_id,
        new_anchor_id=anchor_id,
    )
    pending = (review,) if anchor is None else (anchor, review)
    _ = record_registry.put_records(pending, store)
    return ReanchorReceipt(
        review_id=record_id(review), review=review, new_anchor_id=anchor_id, new_anchor=anchor
    )
