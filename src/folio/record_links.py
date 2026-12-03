"""Pure typed reference roles for every immutable record kind."""

from typing import assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.assessment import Assessment, Claim, Evidence, Policy, Run
from folio.composition import Configuration
from folio.contracts import Record
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.p3if_models import P3IFImport
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.record_link_models import (
    LinkRole,
    RecordLink,
    TargetKind,
)
from folio.record_links_core import assessment_links, source_links
from folio.record_links_workflow import action_links, membership_links, operation_links
from folio.record_types import AnyRecord
from folio.source_models import Anchor, Document

__all__ = ["LinkRole", "RecordLink", "TargetKind", "model_links", "record_links"]


def record_links(record: AnyRecord) -> tuple[RecordLink, ...]:
    """Describe references without reading stores, validating, or importing services."""
    match record:
        case Document() | Anchor() | Frame() | SourceStructure():
            links = source_links(record)
        case Claim() | Evidence() | Run() | Assessment():
            links = assessment_links(record)
        case Policy() | InquiryObject() | Configuration():
            links = membership_links(record)
        case FrameOperation() | FrameOperationReview() | ReanchorProposal() | ReanchorReview():
            links = operation_links(record)
        case InquiryAction() | InquiryActionReview() | InquiryActionOutcome():
            links = action_links(record)
        case P3IFImport():
            links = (
                RecordLink(
                    field="document_id", target_id=record.document_id, role="semantic_input"
                ),
                RecordLink(
                    field="structure_id", target_id=record.structure_id, role="semantic_input"
                ),
                *(
                    RecordLink(
                        field=f"frames[{index}].frame_id",
                        target_id=binding.frame_id,
                        role="derivation_output",
                    )
                    for index, binding in enumerate(record.frames)
                ),
            )
        case _:
            assert_never(record)
    return links


def model_links(record: Record) -> tuple[RecordLink, ...]:
    """Adapt the legacy pure-report API's general model mapping to typed records."""
    match record:
        case (
            Document()
            | Anchor()
            | Frame()
            | SourceStructure()
            | Claim()
            | Evidence()
            | Run()
            | Assessment()
            | Policy()
            | InquiryObject()
            | Configuration()
            | FrameOperation()
            | FrameOperationReview()
            | ReanchorProposal()
            | ReanchorReview()
            | InquiryAction()
            | InquiryActionReview()
            | InquiryActionOutcome()
            | P3IFImport()
        ):
            return record_links(record)
        case Record():
            return ()
        case _:
            assert_never(record)
