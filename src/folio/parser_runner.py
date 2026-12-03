"""Own one isolated PDF worker and reap it at a finite process boundary."""

import os
import signal
import sys
import time
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

from pydantic import ValidationError

from folio.contracts import FolioError
from folio.extraction_models import ExtractedSource, IngestLimits
from folio.pdf_protocol import PDFWorkerRequest, PDFWorkerResponse

# A nonblocking waitpid costs microseconds, so a short poll bounds exit-detection slack
# (half a poll on average) without a portable kqueue/pidfd split.
_POLL: Final = 0.005
_GRACE: Final = 0.3


def _wait_worker(pid: int, deadline: float) -> int:
    while (remaining := deadline - time.monotonic()) > 0:
        finished, status = os.waitpid(pid, os.WNOHANG)
        if finished:
            return os.waitstatus_to_exitcode(status)
        time.sleep(min(_POLL, remaining))
    message = "PDF parser exceeded its wall-clock deadline"
    raise FolioError(message)


def _signal_worker(pid: int, sig: signal.Signals) -> None:
    with suppress(ProcessLookupError):
        try:
            os.killpg(pid, sig)
        except PermissionError:
            # Some sandboxes permit a parent to signal its child by PID only.
            os.kill(pid, sig)


def _stop_worker(pid: int) -> None:
    """Signal the owned PDF worker and reap its process."""
    _signal_worker(pid, signal.SIGTERM)
    deadline = time.monotonic() + _GRACE
    while time.monotonic() < deadline:
        finished, _ = os.waitpid(pid, os.WNOHANG)
        if finished:
            return
        time.sleep(_POLL)
    _signal_worker(pid, signal.SIGKILL)
    _ = os.waitpid(pid, 0)


def run_pdf_parser(data: bytes, limits: IngestLimits) -> ExtractedSource:
    """Use JSON and private files; no shell, pickles, inherited secrets or network adapter."""
    if len(data) > limits.max_input_bytes:
        message = "PDF source exceeds the input budget"
        raise FolioError(message)
    if not hasattr(os, "posix_spawn"):
        message = "Bounded PDF workers require a supported POSIX runtime"
        raise FolioError(message)
    with TemporaryDirectory(prefix="folio-pdf-") as directory:
        root = Path(directory)
        source, response, request = (
            root / "source.pdf",
            root / "response.json",
            root / "request.json",
        )
        _ = source.write_bytes(data)
        body = PDFWorkerRequest(source=source, response=response, limits=limits)
        _ = request.write_text(body.model_dump_json(), encoding="utf-8")
        environment = {
            name: os.environ[name]
            for name in ("PATH", "LANG", "LC_ALL", "TMPDIR")
            if name in os.environ
        }
        actions = [
            (os.POSIX_SPAWN_OPEN, 0, os.devnull, os.O_RDONLY, 0),
            (os.POSIX_SPAWN_OPEN, 1, os.devnull, os.O_WRONLY, 0),
            (
                os.POSIX_SPAWN_OPEN,
                2,
                str(root / "stderr.txt"),
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            ),
        ]
        pid = os.posix_spawn(
            sys.executable,
            [sys.executable, "-I", "-m", "folio.pdf_worker", str(request)],
            environment,
            file_actions=actions,
            setpgroup=0,
        )
        reaped = False
        try:
            code = _wait_worker(pid, time.monotonic() + limits.wall_seconds)
            reaped = True
            if code != 0 or not response.is_file():
                message = f"PDF parser failed at its process/resource boundary (exit {code})"
                raise FolioError(message)
            max_response = (
                limits.max_text_bytes * 6 + min(limits.max_pages, limits.max_regions) * 512 + 8192
            )
            with response.open("rb") as handle:
                payload = handle.read(max_response + 1)
            if len(payload) > max_response:
                message = "PDF worker response exceeds its output budget"
                raise FolioError(message)
            try:
                result = PDFWorkerResponse.model_validate_json(payload)
            except ValidationError as error:
                message = "PDF worker returned an invalid response schema"
                raise FolioError(message) from error
            if result.error is not None:
                raise FolioError(result.error)
            if result.result is None:
                message = "PDF worker omitted its extraction"
                raise FolioError(message)
            return result.result
        finally:
            if not reaped:
                _stop_worker(pid)
