"""Loopback admission, request-body framing and failure replies on real sockets."""

import json
import socket
import struct
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path
from threading import Event, Thread
from typing import cast

import pytest

from folio import live_server
from folio.contracts import Record
from folio.live_corpus import inspect_workspace
from folio.live_server import LiveAuthoringState, LiveServer, admit_json_body, create_live_server
from folio.storage import Store
from tests.hang_bounds import HANG_SECONDS

_DOCUMENT = "/api/authoring/documents?format=txt"
_ANCHORS = "/api/authoring/anchors"
_FETCH = ("Sec-Fetch-Site", "same-origin")
_RAW = ("Content-Type", "application/octet-stream")
_JSON = ("Content-Type", "application/json")
_AUTH = "X-Folio-Token"
_ISOLATION_HEADERS = {
    "Content-Security-Policy": live_server._POLICY,  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
}

type Headers = tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def code(self) -> str:
        payload = cast("dict[str, dict[str, str]]", json.loads(self.body))
        return payload["error"]["code"]


@contextmanager
def _serving(store: Store, *, write: bool = True) -> Generator[LiveServer]:
    with create_live_server(store, write=write) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=HANG_SECONDS)
            assert not thread.is_alive()


def _request(  # noqa: PLR0913
    server: LiveServer,
    method: str,
    target: str,
    *,
    headers: Headers = (),
    body: bytes | None = None,
    host: str | None = None,
) -> Reply:
    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=HANG_SECONDS)) as client:
        client.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
        client.putheader("Host", server.host_header if host is None else host)
        for name, value in headers:
            client.putheader(name, value)
        if body is not None and not any(name.lower() == "content-length" for name, _ in headers):
            client.putheader("Content-Length", str(len(body)))
        client.endheaders(body)
        with client.getresponse() as response:
            return Reply(response.status, dict(response.getheaders()), response.read())


def _token(server: LiveServer) -> str:
    reply = _request(server, "GET", "/api/authoring", headers=(_FETCH,))
    assert reply.status == HTTPStatus.OK
    token = LiveAuthoringState.model_validate_json(reply.body).token
    assert token is not None
    return token


def _writer(server: LiveServer, token: str) -> Headers:
    return (_FETCH, ("Origin", server.url[:-1]), (_AUTH, token))


def _assert_isolated(reply: Reply) -> None:
    for name, value in _ISOLATION_HEADERS.items():
        assert reply.headers.get(name) == value, name
    assert "Access-Control-Allow-Origin" not in reply.headers


@pytest.mark.parametrize(
    ("origin", "site", "host"),
    [
        ("http://evil.example", "cross-site", None),
        ("null", "cross-site", None),
        ("http://localhost:{port}", "same-site", None),
        ("http://127.0.0.1:1", "same-site", None),
        ("https://127.0.0.1:{port}", "same-origin", None),
        ("http://127.0.0.1:{port}", "cross-site", None),
        ("http://127.0.0.1:{port}", None, None),
        (None, "same-origin", None),
        ("http://127.0.0.1:{port}", "same-origin", "localhost:{port}"),
        ("http://127.0.0.1:{port}", "same-origin", "rebind.example:{port}"),
    ],
)
def test_cross_origin_and_rebinding_posts_are_refused_before_any_write(
    tmp_path: Path, origin: str | None, site: str | None, host: str | None
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        token = _token(server)
        port = server.server_port
        headers: Headers = ((_AUTH, token), _RAW)
        if origin is not None:
            headers = (("Origin", origin.format(port=port)), *headers)
        if site is not None:
            headers = (("Sec-Fetch-Site", site), *headers)
        reply = _request(
            server,
            "POST",
            _DOCUMENT,
            headers=headers,
            body=b"must not publish",
            host=None if host is None else host.format(port=port),
        )
        assert reply.status == HTTPStatus.FORBIDDEN
        assert reply.code == "origin_refused"
        assert token.encode() not in reply.body
        _assert_isolated(reply)
    assert tuple(store.iter_record_bytes()) == ()


def test_cross_origin_reads_cannot_obtain_the_authoring_token(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        token = _token(server)
        for headers in (
            (("Origin", "http://evil.example"), _FETCH),
            (("Sec-Fetch-Site", "cross-site"),),
            (),
        ):
            reply = _request(server, "GET", "/api/authoring", headers=headers)
            assert reply.status == HTTPStatus.FORBIDDEN
            assert token.encode() not in reply.body
        rebound = _request(
            server, "GET", "/api/authoring", headers=(_FETCH,), host="rebind.example"
        )
        assert rebound.status == HTTPStatus.FORBIDDEN
        assert token.encode() not in rebound.body


@pytest.mark.parametrize(
    ("length", "status"),
    [
        ("-1", HTTPStatus.BAD_REQUEST),
        ("+1", HTTPStatus.BAD_REQUEST),
        ("1.0", HTTPStatus.BAD_REQUEST),
        ("0x10", HTTPStatus.BAD_REQUEST),
        ("1 1", HTTPStatus.BAD_REQUEST),
        ("", HTTPStatus.BAD_REQUEST),
        ("\u00b9", HTTPStatus.BAD_REQUEST),
        ("123456789", HTTPStatus.BAD_REQUEST),
        ("0", HTTPStatus.BAD_REQUEST),
        ("131073", HTTPStatus.REQUEST_ENTITY_TOO_LARGE),
        ("99999999", HTTPStatus.REQUEST_ENTITY_TOO_LARGE),
    ],
)
def test_malformed_and_oversized_content_length_fail_as_json_before_reading(
    tmp_path: Path, length: str, status: HTTPStatus
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        writer = _writer(server, _token(server))
        reply = _request(
            server,
            "POST",
            _ANCHORS,
            headers=(*writer, _JSON, ("Content-Length", length)),
        )
        assert reply.status == status
        assert reply.headers["Content-Type"] == "application/json; charset=utf-8"
        assert reply.code in {"invalid_request", "body_budget"}
        _assert_isolated(reply)
    assert tuple(store.iter_record_bytes()) == ()


def test_get_with_a_body_and_wrong_json_charset_are_refused(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        writer = _writer(server, _token(server))
        latin = _request(
            server,
            "POST",
            _ANCHORS,
            headers=(*writer, ("Content-Type", "application/json; charset=latin-1")),
            body=b"{}",
        )
        assert latin.status == HTTPStatus.UNSUPPORTED_MEDIA_TYPE
        assert latin.code == "unsupported_media_type"
        bodied = _request(server, "GET", "/api/workspace", headers=(("Content-Length", "-1"),))
        assert bodied.status == HTTPStatus.BAD_REQUEST
    assert tuple(store.iter_record_bytes()) == ()


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (b"\xff\xfe{}", "invalid_encoding"),
        (b'{"document_id": "\xc3\x28"}', "invalid_encoding"),
        (b"\xef\xbb\xbf{}", "invalid_encoding"),
        (b"{", "invalid_json"),
        (b"{} {}", "invalid_json"),
        (b'{"start": 1, "start": 2}', "invalid_json"),
        (b'{"start": NaN}', "invalid_json"),
        (b'{"start": -Infinity}', "invalid_json"),
        (b"[" * 100_000, "invalid_json"),
    ],
)
def test_non_utf8_and_malformed_json_bodies_are_request_errors(
    tmp_path: Path, body: bytes, code: str
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        writer = _writer(server, _token(server))
        reply = _request(server, "POST", _ANCHORS, headers=(*writer, _JSON), body=body)
        assert reply.status == HTTPStatus.BAD_REQUEST
        assert reply.code == code
        _assert_isolated(reply)
    assert tuple(store.iter_record_bytes()) == ()


def test_well_formed_json_with_an_invalid_schema_remains_unprocessable(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        writer = _writer(server, _token(server))
        reply = _request(server, "POST", _ANCHORS, headers=(*writer, _JSON), body=b"{}")
        assert reply.status == HTTPStatus.UNPROCESSABLE_CONTENT
        assert reply.code == "authoring_unavailable"
    assert tuple(store.iter_record_bytes()) == ()


def test_json_admission_returns_the_exact_original_bytes() -> None:
    body = '{"exact": "</script>\u2028🚀", "start": 0}'.encode()
    assert admit_json_body(body) is body


def test_unexpected_faults_reply_with_a_generic_json_500(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = "/private/workspace/path"

    def fail(_store: Store, _parameters: dict[str, str]) -> Record:
        raise RuntimeError(private)

    def fail_write(_store: Store, _body: bytes) -> Record:
        raise KeyError(private)

    monkeypatch.setitem(live_server._COLLECTIONS, "/api/workspace", fail)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    monkeypatch.setitem(live_server._JSON_MUTATIONS, _ANCHORS, fail_write)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        read = _request(server, "GET", "/api/workspace")
        write = _request(
            server, "POST", _ANCHORS, headers=(*_writer(server, _token(server)), _JSON), body=b"{}"
        )
        for reply in (read, write):
            assert reply.status == HTTPStatus.INTERNAL_SERVER_ERROR
            assert reply.code == "internal_error"
            assert private.encode() not in reply.body
            assert b"Traceback" not in reply.body
            _assert_isolated(reply)
        assert _request(server, "GET", "/favicon.ico").status == HTTPStatus.NO_CONTENT


def test_security_headers_cover_html_assets_json_and_errors(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store, write=False) as server:
        replies = {
            "html": _request(server, "GET", "/"),
            "javascript": _request(server, "GET", "/assets/p3if_transition.js"),
            "css": _request(server, "GET", "/assets/p3if.css"),
            "json": _request(server, "GET", "/api/workspace"),
            "missing": _request(server, "GET", "/api/missing"),
            "method": _request(server, "DELETE", "/api/workspace"),
        }
    assert replies["html"].headers["Content-Type"] == "text/html; charset=utf-8"
    assert replies["javascript"].headers["Content-Type"] == "text/javascript; charset=utf-8"
    assert replies["json"].headers["Content-Type"] == "application/json; charset=utf-8"
    assert replies["missing"].status == HTTPStatus.NOT_FOUND
    assert replies["method"].status == HTTPStatus.METHOD_NOT_ALLOWED
    for reply in replies.values():
        _assert_isolated(reply)
    policy = replies["html"].headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "unsafe-inline" not in policy


def test_client_disconnect_before_reply_is_not_a_server_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = Event()
    release = Event()
    faults: list[object] = []

    def slow(store: Store, _parameters: dict[str, str]) -> Record:
        started.set()
        assert release.wait(HANG_SECONDS)
        return inspect_workspace(store)

    def record_fault(_self: LiveServer, _request: object, address: object) -> None:
        faults.append(address)

    monkeypatch.setitem(live_server._COLLECTIONS, "/api/workspace", slow)  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    monkeypatch.setattr(LiveServer, "handle_error", record_fault)
    store = Store(tmp_path / "workspace")
    with _serving(store, write=False) as server:
        client = socket.create_connection(("127.0.0.1", server.server_port), timeout=HANG_SECONDS)
        request = f"GET /api/workspace HTTP/1.1\r\nHost: {server.host_header}\r\n\r\n"
        client.sendall(request.encode("ascii"))
        assert started.wait(HANG_SECONDS)
        # An abortive close makes the server's reply meet a reset or broken pipe.
        client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        client.close()
        release.set()
        follow_up = _request(server, "GET", "/favicon.ico")
        assert follow_up.status == HTTPStatus.NO_CONTENT
    assert faults == []
