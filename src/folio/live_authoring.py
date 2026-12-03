"""Bounded local dashboard authoring over the immutable FOLIO write APIs."""

from collections.abc import Mapping
from functools import partial
from time import monotonic
from typing import Final, Literal

from pydantic import Field, TypeAdapter

from folio.bounded_records import load_bounded_records
from folio.cli_receipts import AnchorReceipt
from folio.contracts import FolioError, Hash, Record, record_id
from folio.extraction_models import DEFAULT_INGEST_LIMITS
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_corpus import next_page_offset, workspace_digest
from folio.live_evidence import MAX_LIVE_EXCERPT, MAX_LIVE_SOURCE_OFFSET
from folio.live_search import LIVE_SOURCE_BUDGET
from folio.ontology import Frame
from folio.record_types import AnyRecord
from folio.records import RecordWriteLimits, put_prepared_records
from folio.report_freshness import revision_states
from folio.report_models import Freshness
from folio.source import AnchorVerification, ingest_structured_bytes, make_anchor
from folio.source_models import Anchor, Document
from folio.source_parsers import SourceFormat
from folio.storage import Store, digest_filename

MAX_AUTHORING_DOCUMENT_BYTES: Final = DEFAULT_INGEST_LIMITS.max_input_bytes
MAX_AUTHORING_JSON_BYTES: Final = 128 * 1024
_PAGE_SIZE: Final = 30
_PREVIEW_CODEPOINTS: Final = 160
_REPLAY_SECONDS: Final = 10.0
_FORMATS: Final[dict[str, SourceFormat]] = {
    "txt": ".txt",
    "md": ".md",
    "docx": ".docx",
    "pdf": ".pdf",
}
type AuthoringKind = Literal["document", "anchor", "frame"]
_KIND: Final = TypeAdapter(AuthoringKind)


class LiveAnchorSelection(Record):
    """An exact quote plus its declared half-open Unicode source offsets."""

    document_id: Hash
    start: int = Field(ge=0, le=MAX_LIVE_SOURCE_OFFSET)
    end: int = Field(gt=0, le=MAX_LIVE_SOURCE_OFFSET)
    exact: str = Field(min_length=1, max_length=MAX_LIVE_EXCERPT)


class LiveDocumentReceipt(Record):
    """Identify the retained source and its independently retained locator map."""

    document_id: Hash
    document: Document
    structure_id: Hash


class LiveInquiryReceipt(Record):
    """Identify the exact retained inquiry declaration."""

    inquiry_id: Hash
    inquiry: InquiryObject


class LiveInquiryPassageRevision(Record):
    """Select another exact passage and optionally admit its retained document."""

    inquiry_id: Hash
    anchor_id: Hash
    include_document: bool = False


class LiveInquiryConflictError(FolioError):
    """A passage selection targeted an inquiry whose head has changed."""


class AuthoringChoice(Record):
    """Retained record metadata for deliberate inquiry membership selection."""

    id: Hash
    label: str
    document_id: Hash | None = None
    start: int | None = None
    end: int | None = None
    exact: str | None = None
    preview_truncated: bool = False
    key: str | None = None
    version: int | None = None
    position_count: int | None = None


class AuthoringChoices(Record):
    """One immutable metadata window bound to the observed record set."""

    kind: AuthoringKind
    workspace_sha256: Hash
    entries: tuple[AuthoringChoice, ...]
    total: int
    offset: int
    next_offset: int | None


def _json_budget(body: bytes) -> None:
    if len(body) > MAX_AUTHORING_JSON_BYTES:
        message = "Authoring request exceeds its JSON byte budget"
        raise FolioError(message)


def create_live_document(store: Store, data: bytes, source_format: str) -> LiveDocumentReceipt:
    """Retain supplied source bytes without opening a browser-supplied path."""
    recognized = _FORMATS.get(source_format)
    if recognized is None:
        message = "Choose a TXT, Markdown, DOCX or PDF file"
        raise FolioError(message)
    receipt = ingest_structured_bytes(store, data, recognized)
    return LiveDocumentReceipt(
        document_id=receipt.document_id,
        document=receipt.document,
        structure_id=receipt.structure_id,
    )


def create_live_anchor(store: Store, body: bytes) -> AnchorReceipt:
    """Retain a selection only if the submitted quote still matches verified replay."""
    _json_budget(body)
    selection = LiveAnchorSelection.model_validate_json(body)
    if selection.end - selection.start != len(selection.exact):
        message = "Anchor extent must match the selected Unicode text"
        raise FolioError(message)
    identity, anchor = make_anchor(
        store,
        selection.document_id,
        selection.start,
        selection.end,
        verification=AnchorVerification(
            expected_exact=selection.exact,
            read_limits=LIVE_SOURCE_BUDGET,
            deadline=monotonic() + _REPLAY_SECONDS,
        ),
    )
    return AnchorReceipt(anchor_id=identity, anchor=anchor)


def create_live_inquiry(store: Store, body: bytes) -> LiveInquiryReceipt:
    """Retain a new inquiry after validating the selected reference closure."""
    _json_budget(body)
    spec = InquirySpec.model_validate_json(body)
    if spec.version != 1 or spec.revision_of is not None:
        message = "Dashboard authoring creates original inquiry declarations"
        raise FolioError(message)
    identity, inquiry = create_inquiry(store, spec, limits=_inquiry_write_limits())
    return LiveInquiryReceipt(inquiry_id=identity, inquiry=inquiry)


def _inquiry_write_limits() -> RecordWriteLimits:
    return RecordWriteLimits(
        max_records=INSPECTION_LIMITS.workspace_records,
        source_reads=LIVE_SOURCE_BUDGET,
        deadline=monotonic() + _REPLAY_SECONDS,
    )


def live_inquiry_revision_state(
    inquiry_id: Hash, inquiry: InquiryObject, records: Mapping[Hash, Record]
) -> Freshness:
    """Classify the retained inquiry's exact lineage without consulting unrelated records."""
    lineage = {
        identity: item
        for identity, item in records.items()
        if isinstance(item, InquiryObject) and item.key == inquiry.key
    }
    return revision_states(lineage).get(inquiry_id, "ambiguous")


def _passage_revision(
    spec: LiveInquiryPassageRevision, records: Mapping[Hash, AnyRecord]
) -> tuple[InquiryObject, ...]:
    previous = records.get(spec.inquiry_id)
    anchor = records.get(spec.anchor_id)
    if not isinstance(previous, InquiryObject) or not isinstance(anchor, Anchor):
        message = "Select a retained inquiry and an exact passage"
        raise FolioError(message)
    if spec.anchor_id in previous.anchor_ids:
        message = "This passage is already selected in the inquiry"
        raise FolioError(message)
    documents = previous.document_ids
    if anchor.document_id not in documents:
        if not spec.include_document:
            message = "Explicitly select the passage's source document"
            raise FolioError(message)
        documents = (*documents, anchor.document_id)
    candidate = InquiryObject.model_validate(
        {
            **previous.model_dump(),
            "version": previous.version + 1,
            "revision_of": spec.inquiry_id,
            "document_ids": documents,
            "anchor_ids": (*previous.anchor_ids, spec.anchor_id),
        }
    )
    if records.get(record_id(candidate)) == candidate:
        return (candidate,)
    if live_inquiry_revision_state(spec.inquiry_id, previous, records) != "current":
        message = "The inquiry has changed since this version was opened"
        raise LiveInquiryConflictError(message)
    return (candidate,)


def revise_live_inquiry_passage(store: Store, body: bytes) -> LiveInquiryReceipt:
    """Append one selected passage to the exact current inquiry version after replay."""
    _json_budget(body)
    spec = LiveInquiryPassageRevision.model_validate_json(body)
    (identity,) = put_prepared_records(
        partial(_passage_revision, spec), store, limits=_inquiry_write_limits()
    )
    inquiry = store.get_record(identity, InquiryObject)
    return LiveInquiryReceipt(inquiry_id=identity, inquiry=inquiry)


def _choice(identity: Hash, item: Document | Anchor | Frame) -> AuthoringChoice:
    match item:
        case Document():
            return AuthoringChoice(id=identity, label=f"Document {identity[:12]}")
        case Anchor():
            return AuthoringChoice(
                id=identity,
                label=f"Passage {identity[:12]}",
                document_id=item.document_id,
                start=item.start,
                end=item.end,
                exact=item.exact[:_PREVIEW_CODEPOINTS],
                preview_truncated=len(item.exact) > _PREVIEW_CODEPOINTS,
            )
        case Frame():
            return AuthoringChoice(
                id=identity,
                label=f"{item.key} · v{item.version}",
                key=item.key,
                version=item.version,
                position_count=len(item.positions),
            )


def list_authoring_choices(
    store: Store,
    kind: str,
    *,
    offset: int = 0,
    document_id: Hash | None = None,
) -> AuthoringChoices:
    """List retained documents, anchors or frames without replaying source bytes."""
    selected = _KIND.validate_python(kind)
    maximum = INSPECTION_LIMITS.workspace_records
    if type(offset) is not int or not 0 <= offset <= maximum:
        message = "Choice offset is outside the workspace record budget"
        raise FolioError(message)
    if document_id is not None:
        if selected != "anchor":
            message = "Only anchor choices can be scoped to a document"
            raise FolioError(message)
        document_id = digest_filename(document_id)
    records = load_bounded_records(store, maximum)
    choices: list[tuple[Hash, Document | Anchor | Frame]] = []
    for identity, item in records.items():
        match selected, item:
            case ("document", Document()) | ("frame", Frame()):
                choices.append((identity, item))
            case "anchor", Anchor() if document_id is None or item.document_id == document_id:
                choices.append((identity, item))
            case _:
                continue
    page = choices[offset : offset + _PAGE_SIZE]
    return AuthoringChoices(
        kind=selected,
        workspace_sha256=workspace_digest(records),
        entries=tuple(_choice(identity, item) for identity, item in page),
        total=len(choices),
        offset=offset,
        next_offset=next_page_offset(offset, _PAGE_SIZE, len(choices)),
    )
