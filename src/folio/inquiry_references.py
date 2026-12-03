"""Bounded identity-preserving reference closure for inquiry provenance."""

from collections.abc import Mapping
from itertools import chain
from typing import Final, assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome
from folio.assessment import Assessment, Policy
from folio.contracts import Hash, Record
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import InspectionRecord
from folio.operation_models import FrameOperation
from folio.reanchor_models import ReanchorProposal
from folio.record_links import LinkRole, record_links
from folio.record_types import AnyRecord

_REVERSE_ROLES: Final[frozenset[LinkRole]] = frozenset(
    {"review_target", "derivation_output", "revision_predecessor"}
)


def _associated(record: AnyRecord, inquiry: InquiryObject, inquiry_id: Hash) -> bool:
    match record:
        case Assessment():
            result = record.anchor_id in inquiry.anchor_ids and record.frame_id in inquiry.frame_ids
        case Policy():
            result = record.frame_id in inquiry.frame_ids
        case FrameOperation():
            result = bool(
                set(inquiry.frame_ids).intersection(
                    (*record.input_frame_ids, *record.output_frame_ids)
                )
            )
        case SourceStructure():
            result = record.document_id in inquiry.document_ids
        case ReanchorProposal():
            result = (
                record.original_anchor_id in inquiry.anchor_ids
                or record.target_document_id in inquiry.document_ids
            )
        case InquiryAction():
            result = record.inquiry_id == inquiry_id
        case Record():
            result = False
        case _:
            assert_never(record)
    return result


def inquiry_records(
    inquiry_id: Hash, inquiry: InquiryObject, records: Mapping[Hash, AnyRecord]
) -> tuple[InspectionRecord, ...]:
    """Retain dependencies, relevant revisions, operations and independent reviews."""
    selected = {inquiry_id, *inquiry.document_ids, *inquiry.anchor_ids, *inquiry.frame_ids}
    forward: dict[Hash, tuple[Hash, ...]] = {}
    reverse: dict[Hash, list[Hash]] = {}
    for identity, record in records.items():
        if _associated(record, inquiry, inquiry_id):
            selected.add(identity)
        links = tuple(link for link in record_links(record) if link.target_kind == "record")
        forward[identity] = tuple(link.target_id for link in links)
        for link in links:
            if link.role in _REVERSE_ROLES:
                reverse.setdefault(link.target_id, []).append(identity)
        # Outcomes reference the action as a semantic input, unlike independent reviews.
        if isinstance(record, InquiryActionOutcome):
            reverse.setdefault(record.action_id, []).append(identity)

    pending = list(selected)
    while pending:
        identity = pending.pop()
        for neighbor in chain(forward.get(identity, ()), reverse.get(identity, ())):
            if neighbor not in selected:
                selected.add(neighbor)
                pending.append(neighbor)
    return tuple(
        InspectionRecord(id=key, record=records[key]) for key in sorted(selected) if key in records
    )
