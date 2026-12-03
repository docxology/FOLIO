"""Additive typed-reference checks without changing legacy annotation semantics."""

from collections.abc import Mapping
from typing import assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.action_validation import validate_action_references
from folio.contracts import Hash, Record
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.inquiry_validation import validate_inquiry_references
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.operation_validation import (
    validate_operation_references,
    validate_operation_review_references,
)
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.reanchor_validation import validate_reanchor_references
from folio.source_models import Document


def _structure_references(
    record: SourceStructure,
    records: Mapping[Hash, Record],
) -> tuple[str, ...]:
    document = records.get(record.document_id)
    match document:
        case Document():
            return (
                ("Source structure parser differs from its document",)
                if document.parser != record.parser
                else ()
            )
        case Record() | None:
            return ("Source structure requires an existing document",)
        case _:
            assert_never(document)


def validate_extension_references(
    record: Record,
    records: Mapping[Hash, Record],
) -> tuple[str, ...]:
    """Resolve new immutable record kinds through pure model-only validators."""
    errors: tuple[str, ...]
    match record:
        case SourceStructure():
            errors = _structure_references(record, records)
        case InquiryObject():
            errors = validate_inquiry_references(record, records)
        case FrameOperation():
            errors = validate_operation_references(record, records)
        case FrameOperationReview():
            errors = validate_operation_review_references(record, records)
        case ReanchorProposal() | ReanchorReview():
            errors = validate_reanchor_references(record, records)
        case InquiryAction() | InquiryActionReview() | InquiryActionOutcome():
            errors = validate_action_references(record, records)
        case Record():
            errors = ()
        case _:
            assert_never(record)

    return errors
