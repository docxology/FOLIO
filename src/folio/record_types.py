"""Closed model-only registry shared by parsing, links and semantic services."""

from typing import Annotated, Final

from pydantic import Field, TypeAdapter

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.assessment import Assessment, Claim, Evidence, Policy, Run
from folio.composition import Configuration
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.p3if_models import P3IFImport
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.source_models import Anchor, Document

type AnyRecord = Annotated[
    Document
    | Anchor
    | Frame
    | Configuration
    | Claim
    | Evidence
    | Run
    | Assessment
    | Policy
    | SourceStructure
    | InquiryObject
    | FrameOperation
    | FrameOperationReview
    | ReanchorProposal
    | ReanchorReview
    | InquiryAction
    | InquiryActionReview
    | InquiryActionOutcome
    | P3IFImport,
    Field(discriminator="kind"),
]
ADAPTER: Final[TypeAdapter[AnyRecord]] = TypeAdapter(AnyRecord)
MODELS: Final = (
    Document,
    Anchor,
    Frame,
    Configuration,
    Claim,
    Evidence,
    Run,
    Assessment,
    Policy,
    SourceStructure,
    InquiryObject,
    FrameOperation,
    FrameOperationReview,
    ReanchorProposal,
    ReanchorReview,
    InquiryAction,
    InquiryActionReview,
    InquiryActionOutcome,
    P3IFImport,
)


def parse_record(data: bytes) -> AnyRecord:
    """Parse untrusted JSON into one supported immutable record kind."""
    return ADAPTER.validate_json(data, strict=True)
