"""Read exact inquiry source material without publishing or repairing objects."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, assert_never

from folio.contracts import FolioError, Hash, Record
from folio.extraction_models import SourceStructure
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import (
    INSPECTION_LIMITS,
    InquiryAnchor,
    InquiryDocument,
    InquiryFrame,
)
from folio.ontology import Frame
from folio.source_models import Anchor, Document
from folio.source_objects import ObjectReadBudgetError
from folio.source_verification import SourceUnavailableError, SourceVerification

if TYPE_CHECKING:
    from folio.report_eligibility import CitationEligibility


def inquiry_documents(
    sources: SourceVerification, inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> tuple[InquiryDocument, ...]:
    """Expose per-source extraction failures independently of successful peers."""
    results: list[InquiryDocument] = []
    text_codepoints = 0
    for identity in inquiry.document_ids:
        record = records.get(identity)
        match record:
            case Document():
                try:
                    extracted = sources.document(record)
                    text = extracted.text
                    structure = SourceStructure(
                        document_id=identity,
                        parser=extracted.parser,
                        regions=extracted.regions,
                        limitations=extracted.limitations,
                    )
                except ObjectReadBudgetError:
                    raise
                except (SourceUnavailableError, OSError, UnicodeError) as error:
                    results.append(
                        InquiryDocument(
                            document_id=identity,
                            document=record,
                            available=False,
                            citation_eligibility="unavailable",
                            reasons=(str(error),),
                        )
                    )
                except FolioError as error:
                    results.append(
                        InquiryDocument(
                            document_id=identity,
                            document=record,
                            available=False,
                            citation_eligibility="mismatch",
                            reasons=(str(error),),
                        )
                    )
                else:
                    text_codepoints += len(text)
                    if text_codepoints > INSPECTION_LIMITS.text_codepoints:
                        message = "source text exceeds the inquiry inspection text limit"
                        raise FolioError(message)
                    results.append(
                        InquiryDocument(
                            document_id=identity,
                            document=record,
                            available=True,
                            citation_eligibility="verified",
                            text=text,
                            text_length=len(text),
                            structure=structure,
                        )
                    )
            case Record() | None:
                results.append(
                    InquiryDocument(
                        document_id=identity,
                        document=None,
                        available=False,
                        citation_eligibility="unavailable",
                        reasons=("inquiry document is missing or has the wrong kind",),
                    )
                )
            case _:
                assert_never(record)
    return tuple(results)


def inquiry_anchors(
    inquiry: InquiryObject, documents: tuple[InquiryDocument, ...], records: Mapping[Hash, Record]
) -> tuple[InquiryAnchor, ...]:
    """Check selected quotations against the exact already-replayed document text."""
    sources = {item.document_id: item for item in documents}
    results: list[InquiryAnchor] = []
    for identity in inquiry.anchor_ids:
        record = records.get(identity)
        match record:
            case Anchor():
                source = sources.get(record.document_id)
                reasons: tuple[str, ...] = ()
                state: CitationEligibility = "verified"
                if source is None:
                    reasons = ("anchor document is outside the inquiry universe",)
                    state = "unavailable"
                elif source.text is None:
                    reasons = source.reasons
                    state = source.citation_eligibility
                elif (
                    source.text[record.start : record.end] != record.exact
                    or record.prefix != source.text[max(0, record.start - 32) : record.start]
                    or record.suffix != source.text[record.end : record.end + 32]
                ):
                    reasons = ("anchor quotation or context differs from exact source text",)
                    state = "mismatch"
                results.append(
                    InquiryAnchor(
                        anchor_id=identity,
                        anchor=record,
                        available=not reasons,
                        citation_eligibility=state,
                        reasons=reasons,
                    )
                )
            case Record() | None:
                results.append(
                    InquiryAnchor(
                        anchor_id=identity,
                        anchor=None,
                        available=False,
                        citation_eligibility="unavailable",
                        reasons=("inquiry anchor is missing or has the wrong kind",),
                    )
                )
            case _:
                assert_never(record)
    return tuple(results)


def inquiry_frames(
    inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> tuple[InquiryFrame, ...]:
    """Resolve exact frame definitions without substituting revisions or labels."""
    results: list[InquiryFrame] = []
    for identity in inquiry.frame_ids:
        record = records.get(identity)
        match record:
            case Frame():
                results.append(InquiryFrame(frame_id=identity, frame=record, available=True))
            case Record() | None:
                results.append(
                    InquiryFrame(
                        frame_id=identity,
                        frame=None,
                        available=False,
                        reasons=("inquiry frame is missing or has the wrong kind",),
                    )
                )
            case _:
                assert_never(record)
    return tuple(results)
