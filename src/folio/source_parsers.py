"""Recognized deterministic extraction policies and exact parser replay."""

import pyexpat
from importlib.metadata import PackageNotFoundError, version
from typing import Final, Literal, assert_never

from folio.contracts import FolioError
from folio.docx_reader import DOCX_PARSER, DOCX_POLICY1_PARSER, DOCX_POLICY2_PARSER, extract_docx
from folio.extraction_models import ExtractedSource, IngestLimits, SourceRegion
from folio.pdf_reader import (
    BACKEND_UNAVAILABLE,
    PDF_7_0_PARSER,
    PDF_PARSER,
    PYPDF_VERSION,
    extract_pdf,
)
from folio.source_errors import SourceUnavailableError
from folio.source_models import ParserProvenance

type SourceFormat = Literal[".txt", ".md", ".docx", ".pdf"]
UTF8_PARSER: Final = ParserProvenance(name="folio.utf8", version="1")


def decode_utf8(data: bytes) -> str:
    """Decode exact Unicode without normalization or newline conversion."""
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        msg = "Source and extracted text must use valid UTF-8"
        raise FolioError(msg) from error


def _utf8_extraction(data: bytes) -> ExtractedSource:
    """Replay the original uncapped UTF-8 policy, including retained v0.1 history."""
    text = decode_utf8(data)
    return ExtractedSource(
        text=text,
        parser=UTF8_PARSER,
        regions=(SourceRegion(locator="utf8/text", available=True, start=0, end=len(text)),),
    )


def parse_source(
    data: bytes,
    source_format: SourceFormat,
    limits: IngestLimits,
    *,
    preserve_docx_paragraph_properties: bool = False,
) -> ExtractedSource:
    """Identify supported structured bytes before invoking their bounded parser."""
    if len(data) > limits.max_input_bytes:
        msg = "Source exceeds input byte budget"
        raise FolioError(msg)
    match source_format:
        case ".txt" | ".md":
            if len(data) > limits.max_text_bytes:
                msg = "Extracted text exceeds text byte budget"
                raise FolioError(msg)
            return _utf8_extraction(data)
        case ".docx":
            if not data.startswith(b"PK\x03\x04"):
                msg = "Supported source formats require a valid DOCX package signature"
                raise FolioError(msg)
            return extract_docx(
                data, limits, preserve_paragraph_properties=preserve_docx_paragraph_properties
            )
        case ".pdf":
            if not data.startswith(b"%PDF-"):
                msg = "Supported source formats require a valid PDF signature"
                raise FolioError(msg)
            return extract_pdf(data, limits)
        case _:
            assert_never(source_format)


def require_replay_backend(parser: ParserProvenance) -> None:
    """Refuse provenance whose recorded backend is not available in this runtime."""
    if parser == UTF8_PARSER:
        return
    if parser in (DOCX_PARSER, DOCX_POLICY1_PARSER, DOCX_POLICY2_PARSER):
        if pyexpat.version_info < (2, 7, 2):
            msg = "DOCX XML backend unavailable: Expat >= 2.7.2 required"
            raise SourceUnavailableError(msg)
        return
    if parser == PDF_7_0_PARSER:
        # The older policy must be replayed with the matching archived implementation.
        msg = "PDF backend unavailable: replay this record in the original pypdf==7.0.0 environment"
        raise SourceUnavailableError(msg)
    if parser == PDF_PARSER:
        try:
            installed = version("pypdf")
        except PackageNotFoundError as error:
            raise SourceUnavailableError(BACKEND_UNAVAILABLE) from error
        if installed != PYPDF_VERSION:
            raise SourceUnavailableError(BACKEND_UNAVAILABLE)
        return
    msg = "Unsupported parser provenance"
    raise SourceUnavailableError(msg)


def replay_source(data: bytes, parser: ParserProvenance, limits: IngestLimits) -> ExtractedSource:
    """Replay only the complete recognized backend/policy provenance."""
    require_replay_backend(parser)
    if parser == UTF8_PARSER:
        return _utf8_extraction(data)
    if parser == DOCX_PARSER:
        return parse_source(data, ".docx", limits)
    if parser in (DOCX_POLICY1_PARSER, DOCX_POLICY2_PARSER):
        extracted = parse_source(data, ".docx", limits, preserve_docx_paragraph_properties=True)
        return extracted.model_copy(update={"parser": parser})
    return parse_source(data, ".pdf", limits)
