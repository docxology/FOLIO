"""Bounded HTTP access to one explicitly selected local workspace."""

import json
import re
from collections.abc import Callable, Generator
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from secrets import compare_digest, token_urlsafe
from socket import SHUT_RD, socket
from threading import BoundedSemaphore, Timer
from time import monotonic
from typing import Final, Literal, NoReturn, cast, final, override
from urllib.parse import parse_qsl

from pydantic import ValidationError

from folio.contracts import FolioError, Hash, Record
from folio.inquiry_catalog import (
    DEFAULT_INQUIRY_LIST_LIMIT,
    MAX_INQUIRY_LIST_LIMIT,
    MAX_INQUIRY_LIST_QUERY,
    list_inquiries,
)
from folio.inquiry_models import InquiryObject
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_assessment import (
    LiveAssessmentConflictError,
    create_live_assessment,
    review_live_assessment,
    revise_live_assessment,
)
from folio.live_assessment_context import assessment_context
from folio.live_authoring import (
    MAX_AUTHORING_DOCUMENT_BYTES,
    MAX_AUTHORING_JSON_BYTES,
    LiveInquiryConflictError,
    create_live_anchor,
    create_live_document,
    create_live_inquiry,
    list_authoring_choices,
    live_inquiry_revision_state,
    revise_live_inquiry_passage,
)
from folio.live_corpus import inspect_workspace
from folio.live_evidence import (
    MAX_LIVE_DOCUMENT_OFFSET,
    MAX_LIVE_EXCERPT,
    MAX_LIVE_HITS,
    MAX_LIVE_LINK_OFFSET,
    MAX_LIVE_OFFSET,
    MAX_LIVE_QUERY,
    MAX_LIVE_SOURCE_OFFSET,
    LiveRecordMissingError,
    workspace_provenance,
    workspace_search,
)
from folio.operator_analytics import build_operator_analytics
from folio.operator_models import OperatorAnalytics
from folio.p3if_change_evidence import (
    P3IFChangeEvidenceRequest,
    P3IFChangeMissingError,
    preview_p3if_change,
    retain_p3if_change,
)
from folio.p3if_inquiry_audit import P3IFInquiryAuditMissingError, audit_p3if_inquiry
from folio.p3if_library import (
    MAX_P3IF_QUERY,
    MAX_P3IF_TRANSITION_OFFSET,
    P3IFComparisonScopeError,
    P3IFFrameworkFilterError,
    P3IFImportMissingError,
    analyze_p3if,
    audit_p3if,
    compare_p3if,
    import_p3if,
    inspect_p3if,
    list_p3if,
    preview_p3if,
    transition_p3if,
)
from folio.p3if_projection import MAX_P3IF_BYTES
from folio.report_models import Freshness, PolicyResult
from folio.storage import Store

_HOST: Final = "127.0.0.1"
_CONNECTIONS: Final = 8
_SOCKET_SECONDS: Final = 5.0
_BODY_SECONDS: Final = 10.0
_INQUIRY_REPLAY_SECONDS: Final = 10.0
_MAX_TARGET: Final = 4096
_MAX_PORT: Final = 65_535
_HTTP_PORT: Final = 80
_MAX_ASSET_BYTES: Final = 1024 * 1024
_MAX_JSON_BYTES: Final = 8 * 1024 * 1024
_JSON: Final = "application/json; charset=utf-8"
_JSON_REQUEST_TYPES: Final = frozenset({"application/json", _JSON})
_BINARY: Final = "application/octet-stream"
_AUTHOR_HEADER: Final = "X-Folio-Token"
_AUTHOR_STATE: Final = "/api/authoring"
_AUTHOR_CHOICES: Final = "/api/authoring/choices"
_ASSESSMENT_CONTEXT: Final = "/api/authoring/assessment-context"
_AUTHOR_DOCUMENTS: Final = "/api/authoring/documents"
_CSS: Final = "text/css; charset=utf-8"
_JS: Final = "text/javascript; charset=utf-8"
_POLICY: Final = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)
_SECURITY_HEADERS: Final = (
    ("Cache-Control", "no-store"),
    ("Connection", "close"),
    ("Content-Security-Policy", _POLICY),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
)
_STATIC: Final = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/assets/dashboard.css": ("dashboard.css", _CSS),
    "/assets/dashboard.js": ("dashboard.js", _JS),
    "/assets/authoring.css": ("authoring.css", _CSS),
    "/assets/authoring.js": ("authoring.js", _JS),
    "/assets/anchor_authoring.css": ("anchor_authoring.css", _CSS),
    "/assets/anchor_authoring.js": ("anchor_authoring.js", _JS),
    "/assets/inquiry_authoring.css": ("inquiry_authoring.css", _CSS),
    "/assets/inquiry_authoring.js": ("inquiry_authoring.js", _JS),
    "/assets/assessment_authoring.css": ("assessment_authoring.css", _CSS),
    "/assets/assessment_authoring.js": ("assessment_authoring.js", _JS),
    "/assets/p3if.css": ("p3if.css", _CSS),
    "/assets/p3if.js": ("p3if.js", _JS),
    "/assets/p3if_transition.js": ("p3if_transition.js", _JS),
    "/assets/inspector.js": ("inspector.js", _JS),
    "/assets/spatial.css": ("spatial.css", _CSS),
    "/assets/spatial.js": ("spatial.js", _JS),
}
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
_DECIMAL: Final = re.compile(r"[0-9]{1,8}")
_TOKEN: Final = re.compile(r"[A-Za-z0-9_-]{43}")
_BAD_ESCAPE: Final = re.compile(r"%(?![a-fA-F0-9]{2})")
_VISIBLE_TARGET: Final = re.compile(r"[\x21-\x7e]+")
_DISCONNECTS: Final = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)

type _Parameters = dict[str, str]
type _Collection = Callable[[Store, _Parameters], Record]
type _Item = Callable[[Store, Hash, _Parameters], Record]
type _Mutation = Callable[[Store, bytes], Record]
type _BodyReader = Callable[[int], bytes]
type _ServerRequest = socket | tuple[bytes, socket]


class LiveInquiry(Record):
    """Verified inquiry analytics without transferring full source and anchor bodies."""

    kind: Literal["live_inquiry"] = "live_inquiry"
    inquiry: InquiryObject
    analytics: OperatorAnalytics
    issues: tuple[str, ...]
    policies: tuple[PolicyResult, ...]
    revision_status: Freshness


class LiveAuthoringState(Record):
    """Same-origin authoring capability and admitted request sizes."""

    kind: Literal["live_authoring_state"] = "live_authoring_state"
    writable: bool
    token: str | None
    max_document_bytes: int
    max_json_bytes: int
    max_p3if_bytes: int = MAX_P3IF_BYTES


@dataclass(frozen=True, slots=True)
class _Response:
    status: HTTPStatus
    media_type: str
    body: bytes


@final
class _RequestError(Exception):
    """Carry a public error independent of request text and stored records."""

    def __init__(self, status: HTTPStatus, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)


def _error(error: _RequestError) -> _Response:
    payload = {"error": {"code": error.code, "message": error.message}}
    return _Response(error.status, _JSON, json.dumps(payload).encode("utf-8"))


def _bad_query() -> _RequestError:
    return _RequestError(HTTPStatus.BAD_REQUEST, "invalid_query", "Invalid query parameters.")


def _unavailable() -> _RequestError:
    return _RequestError(
        HTTPStatus.UNPROCESSABLE_CONTENT,
        "workspace_unavailable",
        "Workspace data is unavailable within its verification and resource limits.",
    )


def _busy() -> _RequestError:
    return _RequestError(
        HTTPStatus.SERVICE_UNAVAILABLE, "busy", "The dashboard is busy. Please try again."
    )


def _bad_framing() -> _RequestError:
    return _RequestError(
        HTTPStatus.BAD_REQUEST, "invalid_request", "Unsupported request framing or encoding."
    )


def _body_timeout() -> _RequestError:
    return _RequestError(HTTPStatus.REQUEST_TIMEOUT, "body_timeout", "The request body timed out.")


def _internal() -> _RequestError:
    return _RequestError(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        "internal_error",
        "The dashboard could not complete this request.",
    )


def _reject_constant(_name: str) -> NoReturn:
    message = "Non-finite JSON numbers are not admitted"
    raise ValueError(message)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        message = "Duplicate JSON object keys are not admitted"
        raise ValueError(message)
    return result


def admit_json_body(data: bytes) -> bytes:
    """Admit strict UTF-8 JSON text with unique keys before any schema validation.

    Encoding and syntax are request faults (``400``); schema and workspace failures stay
    with the authoring service. The original bytes are returned unchanged.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise _RequestError(
            HTTPStatus.BAD_REQUEST, "invalid_encoding", "Authoring JSON must be UTF-8 text."
        ) from error
    if text.startswith("\ufeff"):
        raise _RequestError(
            HTTPStatus.BAD_REQUEST, "invalid_encoding", "Authoring JSON must not start with a BOM."
        )
    try:
        _ = cast(
            "object",
            json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant),
        )
    except (ValueError, RecursionError) as error:
        raise _RequestError(
            HTTPStatus.BAD_REQUEST, "invalid_json", "The request body is not valid JSON."
        ) from error
    return data


def _parameters(query: str) -> _Parameters:
    if _BAD_ESCAPE.search(query):
        raise _bad_query()
    try:
        pairs = parse_qsl(
            query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=5
        )
    except ValueError as error:
        raise _bad_query() from error
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _bad_query()
    return result


def _allow(parameters: _Parameters, *names: str) -> None:
    if parameters.keys() - set(names):
        raise _bad_query()


def _number(parameters: _Parameters, key: str, default: int, lower: int, upper: int) -> int:
    value = parameters.get(key)
    if value is None:
        return default
    if _DECIMAL.fullmatch(value) is None or not lower <= int(value) <= upper:
        raise _bad_query()
    return int(value)


def _offset(parameters: _Parameters, maximum: int = INSPECTION_LIMITS.workspace_records) -> int:
    return _number(parameters, "offset", 0, 0, maximum)


def _workspace(store: Store, parameters: _Parameters) -> Record:
    _allow(parameters, "document_offset", "timeline_offset")
    maximum = INSPECTION_LIMITS.workspace_records
    return inspect_workspace(
        store,
        document_offset=_number(parameters, "document_offset", 0, 0, maximum),
        timeline_offset=_number(parameters, "timeline_offset", 0, 0, maximum),
    )


def _inquiries(store: Store, parameters: _Parameters) -> Record:
    _allow(parameters, "limit", "offset", "q")
    query = parameters.get("q")
    if query is not None and not 1 <= len(query) <= MAX_INQUIRY_LIST_QUERY:
        raise _bad_query()
    return list_inquiries(
        store,
        limit=_number(parameters, "limit", DEFAULT_INQUIRY_LIST_LIMIT, 1, MAX_INQUIRY_LIST_LIMIT),
        offset=_offset(parameters),
        query=query,
    )


def _inquiry(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters)
    inspection = inspect_inquiry(store, identity, deadline=monotonic() + _INQUIRY_REPLAY_SECONDS)
    return LiveInquiry(
        inquiry=inspection.inquiry,
        analytics=build_operator_analytics(inspection),
        issues=inspection.issues,
        policies=inspection.report.policies,
        revision_status=live_inquiry_revision_state(
            identity, inspection.inquiry, {item.id: item.record for item in inspection.records}
        ),
    )


def _search(store: Store, parameters: _Parameters) -> Record:
    _allow(parameters, "q", "limit", "offset", "document_offset", "source_start")
    query = parameters.get("q", "")
    if not 1 <= len(query) <= MAX_LIVE_QUERY:
        raise _bad_query()
    return workspace_search(
        store,
        query,
        limit=_number(parameters, "limit", 30, 1, MAX_LIVE_HITS),
        offset=_offset(parameters, MAX_LIVE_OFFSET),
        document_offset=_number(parameters, "document_offset", 0, 0, MAX_LIVE_DOCUMENT_OFFSET),
        source_start=_number(parameters, "source_start", 0, 0, MAX_LIVE_SOURCE_OFFSET),
    )


def _provenance(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "start", "end", "link_offset")
    links = _number(parameters, "link_offset", 0, 0, MAX_LIVE_LINK_OFFSET)
    bounds = parameters.keys() & {"start", "end"}
    if not bounds:
        return workspace_provenance(store, identity, link_offset=links)
    if bounds != {"start", "end"}:
        raise _bad_query()
    maximum = MAX_LIVE_SOURCE_OFFSET
    start = _number(parameters, "start", 0, 0, maximum)
    end = _number(parameters, "end", 1, 1, maximum)
    if not 1 <= end - start <= MAX_LIVE_EXCERPT:
        raise _bad_query()
    return workspace_provenance(store, identity, start=start, end=end, link_offset=links)


def _choices(store: Store, parameters: _Parameters) -> Record:
    _allow(parameters, "kind", "offset", "document_id")
    match parameters.get("kind"):
        case ("document" | "anchor" | "frame") as kind:
            pass
        case _:
            raise _bad_query()
    document_id = parameters.get("document_id")
    if document_id is not None and (kind != "anchor" or not _SHA256.fullmatch(document_id)):
        raise _bad_query()
    return list_authoring_choices(
        store,
        kind,
        offset=_offset(parameters),
        document_id=document_id,
    )


def _document_mutation(parameters: _Parameters) -> _Mutation:
    _allow(parameters, "format")
    match parameters.get("format"):
        case ("txt" | "md" | "docx" | "pdf") as source_format:
            return partial(create_live_document, source_format=source_format)
        case _:
            raise _bad_query()


def _assessment_context(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "anchor_id", "frame_id", "offset")
    anchor = parameters.get("anchor_id")
    frame = parameters.get("frame_id")
    if (anchor is None) != (frame is None) or any(
        value is not None and not _SHA256.fullmatch(value) for value in (anchor, frame)
    ):
        raise _bad_query()
    if anchor is None and "offset" in parameters:
        raise _bad_query()
    return assessment_context(
        store,
        identity,
        anchor_id=anchor,
        frame_id=frame,
        offset=_offset(parameters),
    )


def _p3if_catalog(store: Store, parameters: _Parameters) -> Record:
    _allow(parameters, "offset", "framework_id")
    try:
        return list_p3if(
            store,
            offset=_offset(parameters),
            framework_id=parameters.get("framework_id"),
        )
    except P3IFFrameworkFilterError as error:
        raise _bad_query() from error


def _p3if_detail(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "axis", "offset", "q")
    match parameters.get("axis", "property"):
        case ("property" | "process" | "perspective" | "relationship") as axis:
            pass
        case _:
            raise _bad_query()
    query = parameters.get("q", "")
    if len(query) > MAX_P3IF_QUERY:
        raise _bad_query()
    return inspect_p3if(
        store,
        identity,
        axis=axis,
        offset=_offset(parameters, INSPECTION_LIMITS.workspace_records * 2),
        query=query,
    )


def _p3if_analysis(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters)
    return analyze_p3if(store, identity)


def _p3if_against(parameters: _Parameters) -> Hash:
    after = parameters.get("against", "")
    if not _SHA256.fullmatch(after):
        raise _bad_query()
    return after


def _p3if_compare(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "against")
    return compare_p3if(store, identity, _p3if_against(parameters))


def _p3if_audit(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "against")
    return audit_p3if(store, identity, _p3if_against(parameters))


def _p3if_inquiry_audit(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters)
    return audit_p3if_inquiry(store, identity)


def _p3if_transition(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "against", "offset")
    offset = _offset(parameters, MAX_P3IF_TRANSITION_OFFSET)
    return transition_p3if(store, identity, _p3if_against(parameters), offset=offset)


def _p3if_change(store: Store, identity: Hash, parameters: _Parameters) -> Record:
    _allow(parameters, "against", "kind", "event_id")
    try:
        request = P3IFChangeEvidenceRequest.model_validate(
            {
                "before_import_id": identity,
                "after_import_id": _p3if_against(parameters),
                "kind": parameters.get("kind"),
                "event_id": parameters.get("event_id"),
            }
        )
    except ValidationError as error:
        raise _bad_query() from error
    return preview_p3if_change(
        store, request.before_import_id, request.after_import_id, request.kind, request.event_id
    )


_COLLECTIONS: Final[dict[str, _Collection]] = {
    "/api/workspace": _workspace,
    "/api/inquiries": _inquiries,
    "/api/search": _search,
    _AUTHOR_CHOICES: _choices,
    "/api/p3if": _p3if_catalog,
}
_ITEMS: Final[dict[str, _Item]] = {
    "/api/inquiries": _inquiry,
    "/api/provenance": _provenance,
    _ASSESSMENT_CONTEXT: _assessment_context,
    "/api/p3if": _p3if_detail,
    "/api/p3if-analysis": _p3if_analysis,
    "/api/p3if-compare": _p3if_compare,
    "/api/p3if-audit": _p3if_audit,
    "/api/p3if-inquiry-audit": _p3if_inquiry_audit,
    "/api/p3if-transition": _p3if_transition,
    "/api/p3if-change": _p3if_change,
}
_JSON_MUTATIONS: Final[dict[str, _Mutation]] = {
    "/api/authoring/anchors": create_live_anchor,
    "/api/authoring/p3if-change": retain_p3if_change,
    "/api/authoring/inquiries": create_live_inquiry,
    "/api/authoring/inquiry-passage-revisions": revise_live_inquiry_passage,
    "/api/authoring/assessments": create_live_assessment,
    "/api/authoring/assessment-revisions": revise_live_assessment,
    "/api/authoring/reviews": review_live_assessment,
}
_P3IF_MUTATIONS: Final[dict[str, _Mutation]] = {
    "/api/authoring/p3if-preview": preview_p3if,
    "/api/authoring/p3if": import_p3if,
}
_AUTHOR_MUTATIONS: Final = frozenset({_AUTHOR_DOCUMENTS, *_JSON_MUTATIONS, *_P3IF_MUTATIONS})


def _load_assets() -> dict[str, _Response]:
    assets = files("folio").joinpath("live_assets")
    result: dict[str, _Response] = {}
    for path, (name, media_type) in _STATIC.items():
        with assets.joinpath(name).open("rb") as source:
            body = source.read(_MAX_ASSET_BYTES + 1)
        if not body or len(body) > _MAX_ASSET_BYTES:
            message = "A packaged live dashboard asset exceeds its byte budget or is empty"
            raise FolioError(message)
        result[path] = _Response(HTTPStatus.OK, media_type, body)
    return result


def _stop_read(connection: socket) -> None:
    with suppress(OSError):
        connection.shutdown(SHUT_RD)


def _read_deadline(connection: socket, seconds: float) -> Timer:
    timer = Timer(seconds, _stop_read, (connection,))
    timer.daemon = True
    timer.start()
    return timer


def _serialize(record: Record) -> _Response:
    body = record.model_dump_json().encode("utf-8")
    if len(body) > _MAX_JSON_BYTES:
        raise _RequestError(
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            "response_budget",
            "This result exceeds the dashboard response budget.",
        )
    return _Response(HTTPStatus.OK, _JSON, body)


def _overload(connection: socket) -> None:
    response = _error(_busy())
    lines = (
        "HTTP/1.0 503 Service Unavailable",
        f"Content-Type: {response.media_type}",
        f"Content-Length: {len(response.body)}",
        "Retry-After: 1",
        *(f"{name}: {value}" for name, value in _SECURITY_HEADERS),
        "",
        "",
    )
    with suppress(OSError):
        connection.settimeout(0.0)
        connection.sendall("\r\n".join(lines).encode("ascii") + response.body)


@final
class LiveServer(ThreadingHTTPServer):
    """Serve a single workspace on IPv4 loopback with fixed request concurrency."""

    daemon_threads: bool = False
    # The kernel accept queue must outlast a delayed accept loop: a burst beyond the connection
    # permits is then answered with an explicit 503, never reset by a full listen queue.
    request_queue_size: int = 4 * _CONNECTIONS

    def __init__(self, store: Store, port: int, *, write: bool = False) -> None:
        """Read packaged assets before binding and accept only a loopback port."""
        self._store = store
        self._assets = _load_assets()
        self._connections = BoundedSemaphore(_CONNECTIONS)
        self._workspace_work = BoundedSemaphore(1)
        self._write_token = token_urlsafe(32) if write else None
        super().__init__((_HOST, port), _Handler)

    @property
    def host_header(self) -> str:
        """Return the exact host value accepted by this instance."""
        return _HOST if self.server_port == _HTTP_PORT else f"{_HOST}:{self.server_port}"

    @property
    def url(self) -> str:
        """Return the dashboard URL using the bound port."""
        return f"http://{self.host_header}/"

    @override
    def get_request(self) -> tuple[socket, tuple[str, int]]:
        """Bound socket inactivity separately from the absolute header deadline."""
        connection, address = cast("tuple[socket, tuple[str, int]]", super().get_request())
        connection.settimeout(_SOCKET_SECONDS)
        return connection, address

    @override
    def process_request(self, request: _ServerRequest, client_address: object) -> None:
        """Acquire the connection permit before creating a thread."""
        if not self._connections.acquire(blocking=False):
            _overload(cast("socket", request))
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except (RuntimeError, OSError):
            self._connections.release()
            raise

    @override
    def process_request_thread(self, request: _ServerRequest, client_address: object) -> None:
        """Return the connection permit when the thread closes its request."""
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._connections.release()

    @override
    def handle_error(self, request: _ServerRequest, client_address: object) -> None:
        """Avoid writing request content, workspace paths or excerpts to logs."""

    def response(self, target: str) -> _Response:
        """Resolve an allow-listed target and do fresh, bounded workspace reads."""
        path, _, query = target.partition("?")
        parameters = _parameters(query)
        if path in self._assets:
            _allow(parameters)
            return self._assets[path]
        if path == "/favicon.ico":
            _allow(parameters)
            return _Response(HTTPStatus.NO_CONTENT, "image/x-icon", b"")
        if path == _AUTHOR_STATE:
            _allow(parameters)
            return _serialize(
                LiveAuthoringState(
                    writable=self._write_token is not None,
                    token=self._write_token,
                    max_document_bytes=MAX_AUTHORING_DOCUMENT_BYTES,
                    max_json_bytes=MAX_AUTHORING_JSON_BYTES,
                )
            )
        route = path.rpartition("/")[0]
        replay = path == "/api/search" or route in _ITEMS
        with self._serial_workspace_work() if replay else nullcontext():
            return self._api(path, route, parameters)

    @contextmanager
    def _serial_workspace_work(self) -> Generator[None]:
        if not self._workspace_work.acquire(blocking=False):
            raise _busy()
        try:
            yield
        finally:
            self._workspace_work.release()

    def require_authoring(self, supplied: list[str] | None) -> None:
        """Admit a single exact token for this server and its selected workspace."""
        token = self._write_token
        if token is None:
            raise _RequestError(
                HTTPStatus.FORBIDDEN, "read_only", "Authoring is disabled for this server."
            )
        if (
            supplied is None
            or len(supplied) != 1
            or _TOKEN.fullmatch(supplied[0]) is None
            or not compare_digest(supplied[0], token)
        ):
            raise _RequestError(
                HTTPStatus.FORBIDDEN, "authoring_refused", "Authoring authorization was refused."
            )

    def write_response(self, mutation: _Mutation, read_body: _BodyReader, length: int) -> _Response:
        """Hold one shared write/replay slot before reading any admitted body."""
        with self._serial_workspace_work():
            return _serialize(mutation(self._store, read_body(length)))

    def _api(self, path: str, route: str, parameters: _Parameters) -> _Response:
        collection = _COLLECTIONS.get(path)
        if collection is not None:
            return _serialize(collection(self._store, parameters))
        item = _ITEMS.get(route)
        if item is not None:
            identity = path.rpartition("/")[-1]
            if _SHA256.fullmatch(identity) is None:
                raise _RequestError(
                    HTTPStatus.BAD_REQUEST, "invalid_identity", "Use a full SHA-256 record ID."
                )
            return _serialize(item(self._store, identity, parameters))
        raise _RequestError(HTTPStatus.NOT_FOUND, "not_found", "No dashboard route matches.")


@final
class _Handler(BaseHTTPRequestHandler):
    server_version: str = "FOLIO"
    sys_version: str = ""
    _deadline: Timer | None = None

    @property
    def _live(self) -> LiveServer:
        return cast("LiveServer", self.server)

    @override
    def setup(self) -> None:
        super().setup()
        connection = cast("socket", self.connection)
        self._deadline = _read_deadline(connection, _SOCKET_SECONDS)

    @override
    def finish(self) -> None:
        if self._deadline is not None:
            self._deadline.cancel()
        super().finish()

    @override
    def handle(self) -> None:
        """A client that disconnects early is ordinary loopback traffic, not a fault."""
        with suppress(*_DISCONNECTS):
            super().handle()

    @override
    def log_message(self, format: str, *args: object) -> None:
        """Queries and exact record IDs do not belong in request logs."""

    @override
    def send_error(
        self,
        code: int,
        message: str | None = None,
        explain: str | None = None,
    ) -> None:
        """Redact parser errors before they enter any browser-facing response."""
        status = HTTPStatus(code)
        self._reply(_error(_RequestError(status, "invalid_request", "Invalid HTTP request.")))

    @override
    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        if self._deadline is not None:
            self._deadline.cancel()
        self.close_connection = True
        if self.request_version not in {"HTTP/1.0", "HTTP/1.1"}:
            self.send_error(HTTPStatus.HTTP_VERSION_NOT_SUPPORTED)
            return False
        try:
            self._admit()
        except _RequestError as error:
            self._reply(_error(error))
            return False
        return True

    def _admit(self) -> None:
        hosts = self.headers.get_all("Host")
        origins = self.headers.get_all("Origin")
        sites = self.headers.get_all("Sec-Fetch-Site")
        if (
            hosts != [self._live.host_header]
            or (origins is not None and origins != [self._live.url[:-1]])
            or (sites is not None and sites not in (["same-origin"], ["none"]))
        ):
            raise _RequestError(
                HTTPStatus.FORBIDDEN, "origin_refused", "Use this server's exact loopback URL."
            )
        if (
            "Transfer-Encoding" in self.headers
            or "Content-Encoding" in self.headers
            or "Expect" in self.headers
        ):
            raise _bad_framing()
        target = self.requestline.split()[1]
        if (
            target != self.path
            or not target.startswith("/")
            or len(target) > _MAX_TARGET
            or "#" in target
            or "\\" in target
            or _VISIBLE_TARGET.fullmatch(target) is None
        ):
            raise _RequestError(
                HTTPStatus.BAD_REQUEST, "invalid_request", "Invalid HTTP request target."
            )
        path = target.partition("?")[0]
        if self.command == "GET":
            self._admit_get(path, sites)
        elif self.command == "POST" and path in _AUTHOR_MUTATIONS:
            if origins != [self._live.url[:-1]] or sites != ["same-origin"]:
                raise _RequestError(
                    HTTPStatus.FORBIDDEN, "origin_refused", "Use a same-origin authoring request."
                )
            self._live.require_authoring(self.headers.get_all(_AUTHOR_HEADER))
        else:
            raise _RequestError(
                HTTPStatus.METHOD_NOT_ALLOWED,
                "method_not_allowed",
                "Method unavailable for this route.",
            )

    def _admit_get(self, path: str, sites: list[str] | None) -> None:
        lengths = self.headers.get_all("Content-Length")
        if self.headers.defects or (lengths is not None and lengths != ["0"]):
            raise _bad_framing()
        protected = path == _AUTHOR_CHOICES or path.rpartition("/")[0] == _ASSESSMENT_CONTEXT
        if (path == _AUTHOR_STATE or protected) and sites != ["same-origin"]:
            raise _RequestError(
                HTTPStatus.FORBIDDEN, "origin_refused", "Use a same-origin authoring request."
            )
        if protected:
            self._live.require_authoring(self.headers.get_all(_AUTHOR_HEADER))

    def do_GET(self) -> None:
        """Dispatch the already admitted GET without leaking domain failures."""
        try:
            result = self._live.response(self.path)
        except _RequestError as error:
            result = _error(error)
        except (LiveRecordMissingError, P3IFImportMissingError, P3IFInquiryAuditMissingError):
            result = _error(
                _RequestError(
                    HTTPStatus.NOT_FOUND, "record_missing", "No retained record has that identity."
                )
            )
        except P3IFChangeMissingError:
            result = _error(
                _RequestError(
                    HTTPStatus.NOT_FOUND,
                    "p3if_change_missing",
                    "No matching change exists in the two retained snapshots.",
                )
            )
        except P3IFComparisonScopeError:
            result = _error(
                _RequestError(
                    HTTPStatus.UNPROCESSABLE_CONTENT,
                    "p3if_comparison_scope",
                    "P3IF comparison requires the same declared framework ID.",
                )
            )
        except (FolioError, OSError, ValidationError):
            result = _error(_unavailable())
        except Exception:  # noqa: BLE001 - never drop a reply or expose a traceback
            result = _error(_internal())
        self._reply(result)

    def _body_length(self, limit: int, *, empty: bool = False) -> int:
        lengths = self.headers.get_all("Content-Length")
        if lengths is None:
            raise _RequestError(
                HTTPStatus.LENGTH_REQUIRED, "length_required", "Content-Length is required."
            )
        if len(lengths) != 1 or not _DECIMAL.fullmatch(lengths[0]):
            raise _bad_framing()
        length = int(lengths[0])
        if length > limit:
            raise _RequestError(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                "body_budget",
                "The request body exceeds the authoring size limit.",
            )
        if not empty and length == 0:
            raise _bad_framing()
        return length

    def _body(self, length: int) -> bytes:
        stop_at = monotonic() + _BODY_SECONDS
        timer = _read_deadline(cast("socket", self.connection), _BODY_SECONDS)
        try:
            data = self.rfile.read(length)
        except TimeoutError as error:
            raise _body_timeout() from error
        except OSError as error:
            raise _bad_framing() from error
        finally:
            timer.cancel()
        if monotonic() >= stop_at:
            raise _body_timeout()
        if len(data) != length:
            raise _bad_framing()
        return data

    def _json_body(self, length: int) -> bytes:
        return admit_json_body(self._body(length))

    def _post(self) -> _Response:
        path, _, query = self.path.partition("?")
        parameters = _parameters(query)
        document = path == _AUTHOR_DOCUMENTS
        binary = document or path in _P3IF_MUTATIONS
        media_types = frozenset({_BINARY}) if binary else _JSON_REQUEST_TYPES
        types = self.headers.get_all("Content-Type")
        if types is None or len(types) != 1 or types[0].strip().lower() not in media_types:
            raise _RequestError(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                "unsupported_media_type",
                "Unsupported authoring request content type.",
            )
        if self.headers.defects:
            raise _bad_framing()
        reader: _BodyReader = self._body
        if document:
            mutation = _document_mutation(parameters)
            limit = MAX_AUTHORING_DOCUMENT_BYTES
        elif path in _P3IF_MUTATIONS:
            _allow(parameters)
            mutation = _P3IF_MUTATIONS[path]
            limit = MAX_P3IF_BYTES
        else:
            _allow(parameters)
            mutation = _JSON_MUTATIONS[path]
            limit = MAX_AUTHORING_JSON_BYTES
            reader = self._json_body
        return self._live.write_response(mutation, reader, self._body_length(limit, empty=document))

    def do_POST(self) -> None:
        """Read and publish only an admitted local authoring request."""
        try:
            result = self._post()
        except _RequestError as error:
            result = _error(error)
        except LiveAssessmentConflictError:
            result = _error(
                _RequestError(
                    HTTPStatus.CONFLICT,
                    "assessment_conflict",
                    "The assessment head changed. Reopen its history before continuing.",
                )
            )
        except LiveInquiryConflictError:
            result = _error(
                _RequestError(
                    HTTPStatus.CONFLICT,
                    "inquiry_conflict",
                    "The inquiry head changed. Open its latest version before continuing.",
                )
            )
        except (FolioError, OSError, ValidationError):
            result = _error(
                _RequestError(
                    HTTPStatus.UNPROCESSABLE_CONTENT,
                    "authoring_unavailable",
                    "Authoring could not be completed. Check the source, selection and workspace.",
                )
            )
        except Exception:  # noqa: BLE001 - never drop a reply or expose a traceback
            result = _error(_internal())
        self._reply(result)

    def _reply(self, response: _Response) -> None:
        try:
            self._send(response)
        except _DISCONNECTS:
            self.close_connection = True

    def _send(self, response: _Response) -> None:
        self.send_response(response.status)
        self.send_header("Content-Type", response.media_type)
        if response.status != HTTPStatus.NO_CONTENT:
            self.send_header("Content-Length", str(len(response.body)))
        if response.status == HTTPStatus.METHOD_NOT_ALLOWED:
            path = self.path.partition("?")[0]
            self.send_header("Allow", "POST" if path in _AUTHOR_MUTATIONS else "GET")
        if response.status == HTTPStatus.SERVICE_UNAVAILABLE:
            self.send_header("Retry-After", "1")
        for name, value in _SECURITY_HEADERS:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            _ = self.wfile.write(response.body)


def create_live_server(store: Store, *, port: int = 0, write: bool = False) -> LiveServer:
    """Bind the loopback dashboard with optional, explicitly enabled authoring."""
    if type(port) is not int or not 0 <= port <= _MAX_PORT:
        message = "The dashboard port must be an integer from 0 to 65535"
        raise FolioError(message)
    return LiveServer(store, port, write=write)
