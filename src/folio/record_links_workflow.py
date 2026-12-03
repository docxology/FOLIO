"""Pure typed reference roles for every immutable record kind."""

from typing import assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.assessment import Policy
from folio.composition import Configuration
from folio.inquiry_models import InquiryObject
from folio.operation_models import FrameOperation, FrameOperationReview
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.record_link_models import RecordLink, many_links, optional_link


def configuration_links(record: Configuration) -> tuple[RecordLink, ...]:
    """Retain selections and constraint operands as explicit frame memberships."""
    links = [
        link
        for index, item in enumerate(record.selections)
        for link in optional_link(f"selections[{index}].frame_id", item.frame_id, "membership")
    ]
    for index, constraint in enumerate(record.constraints):
        for field, options in (("members", constraint.members), ("required", constraint.required)):
            for option_index, item in enumerate(options):
                links.extend(
                    optional_link(
                        f"constraints[{index}].{field}[{option_index}].frame_id",
                        item.frame_id,
                        "membership",
                    )
                )
    return tuple(links)


def frame_operation_links(record: FrameOperation) -> tuple[RecordLink, ...]:
    """Separate operation inputs from declared derived frame outputs."""
    links = [
        *many_links("input_frame_ids", record.input_frame_ids, "semantic_input"),
        *many_links("output_frame_ids", record.output_frame_ids, "derivation_output"),
        *optional_link("run_id", record.run_id, "semantic_input"),
    ]
    for index, mapping in enumerate(record.position_mappings):
        links.extend(
            optional_link(
                f"position_mappings[{index}].source.frame_id",
                mapping.source.frame_id,
                "semantic_input",
            )
        )
        links.extend(
            optional_link(
                f"position_mappings[{index}].target.frame_id",
                mapping.target.frame_id,
                "derivation_output",
            )
        )
    if record.relation is not None:
        for index, item in enumerate(record.relation.endpoints):
            links.extend(
                optional_link(
                    f"relation.endpoints[{index}].frame_id", item.frame_id, "semantic_input"
                )
            )
    return tuple(links)


def membership_links(record: Policy | InquiryObject | Configuration) -> tuple[RecordLink, ...]:
    """Describe exact references for this model family."""
    match record:
        case Policy():
            return (
                *optional_link("frame_id", record.frame_id, "membership"),
                *many_links("document_ids", record.document_ids, "membership"),
            )
        case InquiryObject():
            return (
                *many_links("document_ids", record.document_ids, "membership"),
                *many_links("anchor_ids", record.anchor_ids, "membership"),
                *many_links("frame_ids", record.frame_ids, "membership"),
                *optional_link("revision_of", record.revision_of, "revision_predecessor"),
            )
        case Configuration():
            return configuration_links(record)
        case _:
            assert_never(record)


def operation_links(
    record: FrameOperation | FrameOperationReview | ReanchorProposal | ReanchorReview,
) -> tuple[RecordLink, ...]:
    """Describe exact references for this model family."""
    match record:
        case FrameOperation():
            return frame_operation_links(record)
        case FrameOperationReview():
            return optional_link("operation_id", record.operation_id, "review_target")
        case ReanchorProposal():
            return (
                *optional_link("original_anchor_id", record.original_anchor_id, "semantic_input"),
                *optional_link("target_document_id", record.target_document_id, "semantic_input"),
                RecordLink(
                    field="target_structure_id",
                    target_id=record.target_structure_id,
                    role="semantic_input",
                    target_kind="fingerprint",
                ),
            )
        case ReanchorReview():
            return (
                *optional_link("proposal_id", record.proposal_id, "review_target"),
                *optional_link("new_anchor_id", record.new_anchor_id, "derivation_output"),
            )
        case _:
            assert_never(record)


def action_links(
    record: InquiryAction | InquiryActionReview | InquiryActionOutcome,
) -> tuple[RecordLink, ...]:
    """Describe exact references for this model family."""
    match record:
        case InquiryAction():
            return (
                *optional_link("inquiry_id", record.inquiry_id, "semantic_input"),
                *(
                    link
                    for index, item in enumerate(record.alternatives)
                    for link in optional_link(
                        f"alternatives[{index}].position.frame_id",
                        item.position.frame_id,
                        "semantic_input",
                    )
                ),
                *many_links("context_ids", record.context_ids, "semantic_input"),
                *optional_link("revision_of", record.revision_of, "revision_predecessor"),
            )
        case InquiryActionReview():
            return optional_link("action_id", record.action_id, "review_target")
        case InquiryActionOutcome():
            return (
                *optional_link("action_id", record.action_id, "semantic_input"),
                *(
                    link
                    for index, item in enumerate(record.observations)
                    for link in optional_link(
                        f"observations[{index}].position.frame_id",
                        item.position.frame_id,
                        "semantic_input",
                    )
                ),
                *many_links("evidence_ids", record.evidence_ids, "semantic_input"),
                *many_links("review_ids", record.review_ids, "semantic_input"),
                *optional_link("revision_of", record.revision_of, "revision_predecessor"),
            )
        case _:
            assert_never(record)
