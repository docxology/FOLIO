"""Finite read-only inquiry inspection over the shared freshness authority."""

from collections.abc import Mapping
from time import monotonic
from typing import Final, assert_never

from folio.assessment import Assessment, Run
from folio.bounded_records import RECORD_READ_LIMITS, load_bounded_records
from folio.contracts import FolioError, Hash, Record
from folio.inquiry_cells import inquiry_cells
from folio.inquiry_coverage import coverage_rows, passage_coverage_rows
from folio.inquiry_gaps import source_gaps
from folio.inquiry_models import MAX_INQUIRY_CELLS, InquiryObject
from folio.inquiry_references import inquiry_records
from folio.inquiry_report_models import INSPECTION_LIMITS, InquiryInspection
from folio.inquiry_sources import inquiry_anchors, inquiry_documents, inquiry_frames
from folio.inquiry_validation import validate_inquiry_references
from folio.live_assessment import assessment_origin
from folio.ontology import Frame
from folio.record_validation import RecordValidation
from folio.reporting import build_report
from folio.source_objects import ObjectReadLimits
from folio.source_verification import SourceVerification, SourceVerificationDeadlineError
from folio.storage import Store, digest_filename

_SOURCE_READ_LIMITS: Final = ObjectReadLimits(
    object_bytes=32 * 1024 * 1024, total_bytes=128 * 1024 * 1024
)


def _check_workload(records: Mapping[Hash, Record], inquiry: InquiryObject) -> None:
    positions = {
        identity: len(item.positions)
        for identity, item in records.items()
        if isinstance(item, Frame)
    }
    anchor_ids = frozenset(inquiry.anchor_ids)
    frame_ids = frozenset(inquiry.frame_ids)
    assessment_cells = sum(
        positions.get(item.frame_id, 0)
        for item in records.values()
        if isinstance(item, Assessment)
        and item.anchor_id in anchor_ids
        and item.frame_id in frame_ids
    )
    selected_positions = sum(positions.get(identity, 0) for identity in inquiry.frame_ids)
    budgets = (
        (sum(positions.values()), INSPECTION_LIMITS.workspace_positions, "workspace positions"),
        (assessment_cells, INSPECTION_LIMITS.assessment_cells, "assessment history cells"),
        (selected_positions * len(inquiry.anchor_ids), MAX_INQUIRY_CELLS, "inquiry cells"),
        (
            selected_positions * len(inquiry.document_ids),
            INSPECTION_LIMITS.source_gap_cells,
            "document-position gap cells",
        ),
    )
    for count, limit, label in budgets:
        if count > limit:
            message = f"{label} exceed the inspection limit ({count} > {limit})"
            raise FolioError(message)


def _assessment_origins(records: Mapping[Hash, Record]) -> dict[Hash, Hash | None]:
    """Map each assessment to the inquiry its run recorded; other runs leave it unknown."""
    origins: dict[Hash, Hash | None] = {}
    for identity, item in records.items():
        if isinstance(item, Assessment):
            run = records.get(item.run_id)
            origins[identity] = assessment_origin(run) if isinstance(run, Run) else None
    return origins


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None and monotonic() >= deadline:
        message = "Inquiry inspection reached its replay deadline"
        raise SourceVerificationDeadlineError(message)


def inspect_inquiry(
    store: Store, inquiry_id: Hash, *, deadline: float | None = None
) -> InquiryInspection:
    """Inspect bounded memberships, histories and source gaps without any writes.

    Oversized universes or outputs refuse explicitly rather than silently truncating
    historical evidence. Source extraction failures remain per-document observations.
    """
    _check_deadline(deadline)
    identity = digest_filename(inquiry_id)
    records = load_bounded_records(store, INSPECTION_LIMITS.workspace_records)
    selected = records.get(identity)
    match selected:
        case InquiryObject() as inquiry:
            pass
        case Record() | None:
            message = f"Inquiry is missing or has the wrong kind: {identity}"
            raise FolioError(message)
        case _:
            assert_never(selected)
    _check_workload(records, inquiry)
    retained = inquiry_records(inquiry_id, inquiry, records)
    observed_ids = tuple(entry.id for entry in retained)
    _check_deadline(deadline)
    with SourceVerification(
        store, records, read_limits=_SOURCE_READ_LIMITS, deadline=deadline
    ) as sources:
        eligibility = RecordValidation(
            store, records, sources=sources, read_limits=RECORD_READ_LIMITS
        ).observe(observed_ids)
        _check_deadline(deadline)
        report = build_report(records, eligibility=eligibility, inquiry=inquiry)
        documents = inquiry_documents(sources, inquiry, records)
        retained = tuple(
            entry.model_copy(update={"eligibility": eligibility.get(entry.id)})
            for entry in retained
        )
    _check_deadline(deadline)
    if sum(item.text_length or 0 for item in documents) > INSPECTION_LIMITS.text_codepoints:
        message = "source text exceeds the inquiry inspection text limit"
        raise FolioError(message)
    anchors = inquiry_anchors(inquiry, documents, records)
    result = InquiryInspection(
        inquiry_id=inquiry_id,
        inquiry=inquiry,
        documents=documents,
        anchors=anchors,
        frames=inquiry_frames(inquiry, records),
        cells=(),
        records=retained,
        report=report,
        limits=INSPECTION_LIMITS,
        issues=validate_inquiry_references(inquiry, records),
    )
    populated = result.model_copy(
        update={"cells": inquiry_cells(result, _assessment_origins(records))}
    )
    covered = populated.model_copy(
        update={
            "coverage": coverage_rows(populated),
            "passage_coverage": passage_coverage_rows(populated),
        }
    )
    complete = covered.model_copy(update={"source_gaps": source_gaps(covered)})
    if len(complete.model_dump_json(indent=2).encode("utf-8")) > INSPECTION_LIMITS.output_bytes:
        message = "inquiry inspection exceeds the serialized output limit"
        raise FolioError(message)
    _check_deadline(deadline)
    return complete
