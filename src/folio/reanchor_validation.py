"""Pure graph checks for reanchor proposals and independently retained reviews."""

from collections.abc import Mapping
from typing import assert_never

from pydantic import ValidationError

from folio.contracts import Hash, Record
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.source_models import Anchor, Document


def validate_reanchor_references(record: Record, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    """Check typed identities and selected anchor fields without storage mutation."""
    match record:
        case ReanchorProposal():
            try:
                _ = ReanchorProposal.model_validate(record.model_dump())
            except ValidationError as error:
                return (f"Invalid reanchor proposal shape: {error}",)
            return _proposal_references(record, records)
        case ReanchorReview():
            try:
                _ = ReanchorReview.model_validate(record.model_dump())
            except ValidationError as error:
                return (f"Invalid reanchor review shape: {error}",)
            return _review_references(record, records)
        case Record():
            return ()
        case _:
            assert_never(record)


def _proposal_references(
    proposal: ReanchorProposal, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    errors: list[str] = []
    original = records.get(proposal.original_anchor_id)
    match original:
        case Anchor(exact=exact):
            if proposal.exact != exact:
                errors.append("Reanchor quotation differs from its original anchor")
        case Record() | None:
            errors.append("Reanchor proposal requires an existing original anchor")
        case _:
            assert_never(original)
    target = records.get(proposal.target_document_id)
    match target:
        case Document():
            pass
        case Record() | None:
            errors.append("Reanchor proposal requires an existing target document")
        case _:
            assert_never(target)
    return tuple(errors)


def _review_references(review: ReanchorReview, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    referenced = records.get(review.proposal_id)
    match referenced:
        case ReanchorProposal() as proposal:
            pass
        case Record() | None:
            return ("Reanchor review requires an existing proposal",)
        case _:
            assert_never(referenced)
    if review.selected_candidate is None:
        return ()
    if review.selected_candidate >= len(proposal.candidates):
        return ("Reanchor review selected candidate is outside its proposal",)
    candidate = proposal.candidates[review.selected_candidate]
    selected_anchor = records.get(review.new_anchor_id or "")
    match selected_anchor:
        case Anchor() as anchor:
            expected = Anchor(
                document_id=proposal.target_document_id,
                start=candidate.start,
                end=candidate.end,
                exact=candidate.exact,
                prefix=candidate.prefix,
                suffix=candidate.suffix,
            )
            if anchor != expected:
                return ("Reanchor review new anchor differs from the selected candidate",)
            return ()
        case Record() | None:
            return ("Accepted reanchor review requires its selected new anchor",)
        case _:
            assert_never(selected_anchor)
