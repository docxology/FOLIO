"""Pure cross-record integrity for bounded inquiry membership and ancestry."""

from collections.abc import Mapping
from typing import assert_never

from folio.contracts import Hash, Record, record_id
from folio.inquiry_models import MAX_INQUIRY_CELLS, InquiryObject
from folio.ontology import Frame
from folio.source_models import Anchor, Document


def _revision_failures(inquiry: InquiryObject, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    if inquiry.revision_of is None and any(
        isinstance(item, InquiryObject)
        and item.key == inquiry.key
        and item.revision_of is None
        and record_id(item) != record_id(inquiry)
        for item in records.values()
    ):
        return ("an existing inquiry key requires an explicit revision",)
    visited = {record_id(inquiry)}
    current = inquiry
    while current.revision_of is not None:
        parent_id = current.revision_of
        if parent_id in visited:
            return ("inquiry revision lineage contains a cycle",)
        visited.add(parent_id)
        parent = records.get(parent_id)
        match parent:
            case InquiryObject():
                if parent.key != current.key or parent.version >= current.version:
                    return ("inquiry revisions require the same key and increasing versions",)
                current = parent
            case Record() | None:
                return ("inquiry predecessor is missing or has the wrong kind",)
            case _:
                assert_never(parent)
    if current.version != 1:
        return ("an original inquiry must have version 1",)
    return ()


def _anchor_failures(inquiry: InquiryObject, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    failures: list[str] = []
    for identity in inquiry.anchor_ids:
        record = records.get(identity)
        match record:
            case Anchor() as anchor:
                if anchor.document_id not in inquiry.document_ids:
                    failures.append("inquiry anchor belongs to a document outside its universe")
            case Record() | None:
                failures.append("inquiry anchor is missing or has the wrong kind")
            case _:
                assert_never(record)
    return tuple(failures)


def validate_inquiry_references(
    inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    """Resolve explicit membership, anchor containment, grid bounds and lineage."""
    failures = list(_revision_failures(inquiry, records))
    for identity in inquiry.document_ids:
        record = records.get(identity)
        match record:
            case Document():
                pass
            case Record() | None:
                failures.append("inquiry document is missing or has the wrong kind")
            case _:
                assert_never(record)
    failures.extend(_anchor_failures(inquiry, records))
    positions = 0
    for identity in inquiry.frame_ids:
        record = records.get(identity)
        match record:
            case Frame() as frame:
                positions += len(frame.positions)
            case Record() | None:
                failures.append("inquiry frame is missing or has the wrong kind")
            case _:
                assert_never(record)
    if len(inquiry.anchor_ids) * positions > MAX_INQUIRY_CELLS:
        failures.append("inquiry anchor-position grid exceeds the bounded universe")
    return tuple(dict.fromkeys(failures))
