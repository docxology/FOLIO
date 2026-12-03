"""Create bounded inquiry universes without altering their source records."""

from folio.contracts import Hash
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.records import RecordWriteLimits, put_record
from folio.storage import Store


def create_inquiry(
    store: Store,
    spec: InquirySpec,
    *,
    limits: RecordWriteLimits | None = None,
) -> tuple[Hash, InquiryObject]:
    """Validate the whole declared universe before publishing its inquiry record."""
    inquiry = InquiryObject.model_validate(spec.model_dump())
    return put_record(inquiry, store, limits=limits), inquiry
