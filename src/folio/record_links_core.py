"""Pure typed reference roles for every immutable record kind."""

from typing import assert_never

from folio.assessment import Assessment, Claim, Evidence, Run
from folio.extraction_models import SourceStructure
from folio.ontology import Frame
from folio.record_link_models import RecordLink, many_links, optional_link
from folio.source_models import Anchor, Document


def source_links(record: Document | Anchor | Frame | SourceStructure) -> tuple[RecordLink, ...]:
    """Describe exact references for this model family."""
    match record:
        case Document():
            return (
                RecordLink(
                    field="source_sha256",
                    target_id=record.source_sha256,
                    role="semantic_input",
                    target_kind="source_blob",
                ),
                RecordLink(
                    field="text_sha256",
                    target_id=record.text_sha256,
                    role="semantic_input",
                    target_kind="text_blob",
                ),
                *optional_link("revision_of", record.revision_of, "revision_predecessor"),
            )
        case Anchor():
            return optional_link("document_id", record.document_id, "semantic_input")
        case Frame():
            return (
                *optional_link("parent_frame_id", record.parent_frame_id, "semantic_input"),
                *optional_link("revision_of", record.revision_of, "revision_predecessor"),
            )
        case SourceStructure():
            return optional_link("document_id", record.document_id, "semantic_input")
        case _:
            assert_never(record)


def assessment_links(record: Claim | Evidence | Run | Assessment) -> tuple[RecordLink, ...]:
    """Describe exact references for this model family."""
    match record:
        case Claim():
            return optional_link("anchor_id", record.anchor_id, "semantic_input")
        case Evidence():
            return (
                *optional_link("claim_id", record.claim_id, "semantic_input"),
                *optional_link("document_id", record.document_id, "semantic_input"),
                *optional_link("anchor_id", record.anchor_id, "semantic_input"),
            )
        case Run():
            links = list(many_links("input_ids", record.input_ids, "semantic_input"))
            for field, target in (
                ("prompt_sha256", record.prompt_sha256),
                ("retrieval_snapshot", record.retrieval_snapshot),
            ):
                if target is not None:
                    links.append(
                        RecordLink(
                            field=field,
                            target_id=target,
                            role="semantic_input",
                            target_kind="fingerprint",
                        )
                    )
            return tuple(links)
        case Assessment():
            return (
                *optional_link("anchor_id", record.anchor_id, "semantic_input"),
                *optional_link("frame_id", record.frame_id, "semantic_input"),
                *optional_link("claim_id", record.claim_id, "semantic_input"),
                *optional_link("run_id", record.run_id, "semantic_input"),
                *(
                    link
                    for index, item in enumerate(record.observations)
                    for link in many_links(
                        f"observations[{index}].evidence_ids", item.evidence_ids, "semantic_input"
                    )
                ),
                *optional_link("revision_of", record.revision_of, "revision_predecessor"),
            )
        case _:
            assert_never(record)
