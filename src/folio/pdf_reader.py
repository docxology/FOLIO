"""Pinned text-layer PDF extraction; documents never execute code or OCR."""

from contextlib import closing
from importlib.metadata import version
from io import BytesIO
from typing import Final

from pypdf import PdfReader, apply_configuration
from pypdf.errors import LimitReachedError, PdfReadError

from folio.contracts import FolioError
from folio.extraction_models import ExtractedSource, IngestLimits, SourceRegion
from folio.parser_runner import run_pdf_parser
from folio.source_models import ParserProvenance

PYPDF_VERSION: Final = "7.2.0"
PDF_PARSER: Final = ParserProvenance(name="folio.pdf.pypdf", version=f"{PYPDF_VERSION}-policy1")
PDF_7_0_PARSER: Final = ParserProvenance(name="folio.pdf.pypdf", version="7.0.0-policy1")
BACKEND_UNAVAILABLE: Final = (
    f"PDF backend unavailable: recorded policy requires pypdf=={PYPDF_VERSION}"
)
_SEPARATOR: Final = "\n\f\n"


def _admit_pdf(data: bytes, limits: IngestLimits) -> None:
    if len(data) > limits.max_input_bytes:
        message = "PDF source exceeds the child input budget"
        raise FolioError(message)
    if version("pypdf") != PYPDF_VERSION:
        raise FolioError(BACKEND_UNAVAILABLE)


def extract_pdf(data: bytes, limits: IngestLimits) -> ExtractedSource:
    """Run untrusted PDF parsing in an owned process with deadline and CPU limits."""
    _admit_pdf(data, limits)
    return run_pdf_parser(data, limits)


def decode_pdf(data: bytes, limits: IngestLimits) -> ExtractedSource:
    """Decode inside the bounded worker with all pypdf stream limits kept active."""
    _admit_pdf(data, limits)
    regions: list[SourceRegion] = []
    pieces: list[str] = []
    length = 0
    output_bytes = 0
    bound = limits.max_decoded_stream_bytes
    with (
        BytesIO(data) as stream,
        apply_configuration(
            maximum_declared_stream_length=bound,
            zlib_maximum_output_length=bound,
            zlib_maximum_recovery_input_length=min(bound, 1_000_000),
            array_based_stream_maximum_output_length=bound,
            lzw_maximum_output_length=bound,
            run_length_maximum_output_length=bound,
            brotli_maximum_output_length=bound,
            stream_decoding_work_maximum_length=bound,
        ),
        closing(PdfReader(stream, strict=True)) as reader,
    ):
        if reader.is_encrypted:
            message = "encrypted_pdf: encrypted PDFs are unsupported"
            raise FolioError(message)
        if len(reader.pages) > min(limits.max_pages, limits.max_regions):
            message = "PDF page count exceeds the parser budget"
            raise FolioError(message)
        for number, page in enumerate(reader.pages, start=1):
            locator = f"pdf/page/{number}"
            try:
                text = page.extract_text()
            except LimitReachedError:
                raise
            except PdfReadError:
                regions.append(
                    SourceRegion(locator=locator, available=False, reason="page_extraction_failed")
                )
                continue
            if not text.strip():
                regions.append(
                    SourceRegion(locator=locator, available=False, reason="no_extractable_text")
                )
                continue
            gap = _SEPARATOR if pieces else ""
            pieces.append(gap)
            length += len(gap)
            output_bytes += len(gap.encode())
            output_bytes += len(text.encode("utf-8"))
            if output_bytes > limits.max_text_bytes:
                message = "PDF extracted text exceeds the output budget"
                raise FolioError(message)
            regions.append(
                SourceRegion(locator=locator, available=True, start=length, end=length + len(text))
            )
            length += len(text)
            pieces.append(text)
    if not pieces:
        message = (
            "no_extractable_text: PDF has no available text layer; "
            "image-only/scanned material may require OCR"
        )
        raise FolioError(message)
    return ExtractedSource(
        text="".join(pieces),
        parser=PDF_PARSER,
        regions=tuple(regions),
        limitations=(
            "Text layer only; no OCR or guaranteed visual reading order.",
            "Page locators address stored extraction, not source byte offsets.",
            "Deadline, CPU and decoding budgets are not a hard process RAM ceiling.",
        ),
    )
