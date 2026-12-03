"""Dedicated finite PDF parser process; not an application server."""

import resource
import sys
from pathlib import Path
from typing import Final

from pypdf.errors import LimitReachedError, PdfReadError

from folio.contracts import FolioError
from folio.pdf_protocol import PDFWorkerRequest, PDFWorkerResponse
from folio.pdf_reader import decode_pdf

_ARG_COUNT: Final = 2


def enforce_cpu_budget(seconds: int) -> None:
    """Refuse parsing if the child CPU resource boundary is unavailable."""
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds + 1))
        if resource.getrlimit(resource.RLIMIT_CPU) != (seconds, seconds + 1):
            message = "PDF CPU resource boundary could not be verified"
            raise FolioError(message)
    except (OSError, ValueError) as error:
        message = "PDF CPU resource boundary is unavailable"
        raise FolioError(message) from error


def main() -> None:
    """Read parent-owned JSON, enforce CPU budget, and emit one typed outcome."""
    if len(sys.argv) != _ARG_COUNT:
        message = "PDF worker requires one parent-owned request file"
        raise FolioError(message)
    request = PDFWorkerRequest.model_validate_json(Path(sys.argv[1]).read_bytes())
    try:
        enforce_cpu_budget(request.limits.cpu_seconds)
        data = request.source.read_bytes()
        result = PDFWorkerResponse(result=decode_pdf(data, request.limits))
    except (FolioError, LimitReachedError, PdfReadError, MemoryError) as error:
        result = PDFWorkerResponse(error=f"PDF extraction failed: {error}")
    _ = request.response.write_text(result.model_dump_json(), encoding="utf-8")


if __name__ == "__main__":
    main()
