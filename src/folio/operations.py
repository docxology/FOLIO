"""Publish validated operation graphs and retain independent review decisions."""

from folio.contracts import Hash, record_id
from folio.operation_models import (
    DerivationSpec,
    FrameOperation,
    FrameOperationReceipt,
    FrameOperationReview,
    OperationInspection,
    OperationReviewSpec,
    OperationStatus,
    RelationSpec,
)
from folio.records import load_records, put_record, put_records
from folio.storage import Store


def derive_frames(store: Store, spec: DerivationSpec) -> FrameOperationReceipt:
    """Validate a complete derivation before append-only publication.

    Validation failures publish nothing. Each subsequent object publication is atomic;
    an OS failure can leave valid output frames before the operation is published.
    """
    identities = tuple(record_id(frame) for frame in spec.output_frames)
    operation = FrameOperation.model_validate(
        spec.model_dump(exclude={"output_frames"}) | {"output_frame_ids": identities}
    )
    published = put_records((*spec.output_frames, operation), store)
    identity = published[-1]
    return FrameOperationReceipt(
        operation_id=identity,
        operation=operation,
        output_frame_ids=identities,
        output_frames=spec.output_frames,
    )


def propose_relation(store: Store, spec: RelationSpec) -> FrameOperationReceipt:
    """Publish a scoped proposal without editing any existing frame relation."""
    operation = FrameOperation.model_validate(spec.model_dump() | {"action": "relation"})
    return FrameOperationReceipt(operation_id=put_record(operation, store), operation=operation)


def review_operation(
    store: Store, operation_id: Hash, spec: OperationReviewSpec
) -> tuple[Hash, FrameOperationReview]:
    """Append an attributable decision while preserving all independent reviews."""
    review = FrameOperationReview.model_validate(spec.model_dump() | {"operation_id": operation_id})
    return put_record(review, store), review


def _review_status(reviews: tuple[FrameOperationReview, ...]) -> OperationStatus:
    if not reviews:
        return "unreviewed"
    if len({review.decision for review in reviews}) > 1:
        return "conflicting"
    return reviews[0].decision


def inspect_operation(store: Store, operation_id: Hash) -> OperationInspection:
    """Return every decision and explicit conflict status, with no promotion step."""
    operation = store.get_record(operation_id, FrameOperation)
    reviews = tuple(
        (identity, record)
        for identity, record in sorted(load_records(store).items())
        if isinstance(record, FrameOperationReview) and record.operation_id == operation_id
    )
    review_records = tuple(record for _, record in reviews)
    return OperationInspection(
        operation_id=operation_id,
        operation=operation,
        status=_review_status(review_records),
        review_ids=tuple(identity for identity, _ in reviews),
        reviews=review_records,
    )
