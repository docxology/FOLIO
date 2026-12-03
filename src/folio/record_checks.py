"""Single-record semantic checks over a caller-owned validated reference graph."""

from collections.abc import Mapping
from typing import assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.assessment import Assessment, Claim, Evidence, Policy, Run
from folio.assessment_refs import validate_references
from folio.composition import Configuration, compose
from folio.contracts import FolioError, Hash
from folio.extension_references import validate_extension_references
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame, validate_frame_revision
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.p3if_models import P3IFImport
from folio.p3if_projection import check_p3if_projection
from folio.reanchor_check import validate_reanchor_record
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.record_types import AnyRecord
from folio.source_models import Anchor, Document
from folio.source_verification import SourceVerification
from folio.storage import Store


def _validate_source_record(
    record: Document | Anchor | SourceStructure | P3IFImport,
    records: Mapping[Hash, AnyRecord],
    sources: SourceVerification,
) -> None:
    match record:
        case Document():
            _ = sources.document(record)
        case Anchor():
            _ = sources.anchor(record)
        case SourceStructure():
            sources.structure(record)
        case P3IFImport():
            document = sources.read_document(record.document_id)
            _ = check_p3if_projection(
                record, records, document, sources.document(document).text.encode("utf-8")
            )
        case _:
            assert_never(record)


def validate_one(
    record: AnyRecord,
    store: Store,
    records: Mapping[Hash, AnyRecord],
    sources: SourceVerification,
) -> None:
    """Check local semantics while the orchestrator owns closure and file validity."""
    errors = (
        *validate_references(record, records),
        *validate_extension_references(record, records),
    )
    if errors:
        raise FolioError("; ".join(errors))
    match record:
        case Document() | Anchor() | SourceStructure() | P3IFImport():
            _validate_source_record(record, records, sources)
        case Frame():
            validate_frame_revision(record, records)
        case Configuration():
            frames = {key: value for key, value in records.items() if isinstance(value, Frame)}
            result = compose(record, frames)
            if not result.valid:
                raise FolioError("; ".join(result.violations))
        case ReanchorProposal() | ReanchorReview():
            validate_reanchor_record(store, record, records, sources=sources)
        case (
            Claim()
            | Evidence()
            | Run()
            | Assessment()
            | Policy()
            | InquiryObject()
            | FrameOperation()
            | FrameOperationReview()
            | InquiryAction()
            | InquiryActionReview()
            | InquiryActionOutcome()
        ):
            pass
        case _:
            assert_never(record)
