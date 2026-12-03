"""Registry-independent replay validation for exact-quote relocation records."""

from collections.abc import Mapping
from typing import assert_never

from folio.contracts import FolioError, Hash, Record, record_id
from folio.literal_matcher import match_extracted
from folio.reanchor_models import REANCHOR_CANDIDATE_LIMIT, ReanchorProposal, ReanchorReview
from folio.reanchor_validation import validate_reanchor_references
from folio.source_models import Anchor, Document
from folio.source_verification import SourceVerification
from folio.storage import Store


def _proposal(anchor: Anchor, target: Document, sources: SourceVerification) -> ReanchorProposal:
    exact = sources.anchor(anchor)
    result = match_extracted(
        record_id(target), sources.document(target), exact, limit=REANCHOR_CANDIDATE_LIMIT
    )
    return ReanchorProposal(
        original_anchor_id=record_id(anchor),
        target_document_id=record_id(target),
        target_structure_id=result.document.structure_id,
        exact=exact,
        candidates=result.candidates,
        truncated=result.truncated,
    )


def build_proposal(store: Store, anchor_id: Hash, target_document_id: Hash) -> ReanchorProposal:
    """Reconstruct exact candidate evidence independently of saved proposals."""
    with SourceVerification(store) as sources:
        anchor = sources.read_anchor(anchor_id)
        target = sources.read_document(target_document_id)
        return _proposal(anchor, target, sources)


def validate_reanchor_record(
    store: Store,
    record: ReanchorProposal | ReanchorReview,
    records: Mapping[Hash, Record],
    *,
    sources: SourceVerification | None = None,
) -> None:
    """Recompute all candidate evidence before imports, verification or acceptance."""
    if sources is None:
        with SourceVerification(store, records) as owned:
            validate_reanchor_record(store, record, records, sources=owned)
        return
    errors = validate_reanchor_references(record, records)
    if errors:
        raise FolioError("; ".join(errors))
    match record:
        case ReanchorProposal() as proposal:
            pass
        case ReanchorReview():
            referenced = records.get(record.proposal_id)
            match referenced:
                case ReanchorProposal() as proposal:
                    pass
                case Record() | None:
                    message = "Reanchor review requires an existing proposal"
                    raise FolioError(message)
                case _:
                    assert_never(referenced)
        case _:
            assert_never(record)
    anchor = records.get(proposal.original_anchor_id)
    target = records.get(proposal.target_document_id)
    if not isinstance(anchor, Anchor) or not isinstance(target, Document):
        message = "Reanchor proposal requires its exact anchor and target document"
        raise FolioError(message)
    expected = _proposal(anchor, target, sources)
    if proposal != expected:
        message = "Reanchor proposal differs from exact source replay"
        raise FolioError(message)
