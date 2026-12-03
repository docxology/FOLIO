"""Exercise local HTTP routing, exact content, refresh and admission on real sockets."""

from collections.abc import Generator
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path
from socket import create_connection
from threading import Event, Thread
from time import monotonic
from urllib.parse import urlencode

import pytest

from folio import live_server
from folio.contracts import FolioError, Record
from folio.inquiry_catalog import InquiryCatalog
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_corpus import WorkspaceCorpus, inspect_workspace
from folio.live_evidence import (
    MAX_LIVE_OFFSET,
    LiveProvenance,
    LiveSearchPage,
    workspace_provenance,
)
from folio.live_server import LiveInquiry, LiveServer, create_live_server
from folio.p3if_inquiry_audit import P3IFInquiryAudit
from folio.source import ingest
from folio.source_models import Document
from folio.source_parsers import UTF8_PARSER
from folio.source_verification import SourceVerificationDeadlineError
from folio.storage import Store
from tests.hang_bounds import HANG_SECONDS
from tests.viewer_fixtures import viewer_fixture


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    headers: dict[str, str]
    data: bytes


@contextmanager
def _serving(store: Store) -> Generator[LiveServer]:
    with create_live_server(store) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=HANG_SECONDS)
            assert not thread.is_alive()


def _request(
    server: LiveServer,
    target: str,
    *,
    method: str = "GET",
    headers: tuple[tuple[str, str], ...] = (),
    host: str | None = None,
) -> Reply:
    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=HANG_SECONDS)) as client:
        client.putrequest(method, target, skip_host=True)
        client.putheader("Host", server.host_header if host is None else host)
        for name, value in headers:
            client.putheader(name, value)
        client.endheaders()
        with client.getresponse() as response:
            return Reply(response.status, dict(response.getheaders()), response.read())


def test_dashboard_serves_packaged_assets_and_live_workspace_reads(tmp_path: Path) -> None:
    text = "First 🚀\r\n</script><script>plain data</script>"
    store, inquiry_id = viewer_fixture(tmp_path, text)
    with _serving(store) as server:
        assert server.server_address == ("127.0.0.1", server.server_port)
        assert server.server_port > 0
        dashboard = _request(server, "/")
        assert dashboard.status == HTTPStatus.OK
        assert dashboard.headers["Content-Type"].startswith("text/html")
        assert b"/assets/dashboard.js" in dashboard.data
        assert b"plain data" not in dashboard.data
        csp = dashboard.headers["Content-Security-Policy"]
        assert "connect-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "unsafe-inline" not in csp
        assert "unsafe-eval" not in csp
        assert dashboard.headers["Referrer-Policy"] == "no-referrer"
        for target in (
            "dashboard.css",
            "dashboard.js",
            "inspector.js",
            "spatial.css",
            "spatial.js",
        ):
            asset = _request(server, f"/assets/{target}")
            assert asset.status == HTTPStatus.OK
            assert asset.data
            assert asset.headers["X-Content-Type-Options"] == "nosniff"

        census = _request(server, "/api/workspace?document_offset=0&timeline_offset=0")
        initial = WorkspaceCorpus.model_validate_json(census.data)
        assert census.headers["Cache-Control"] == "no-store"
        assert census.headers["Cross-Origin-Resource-Policy"] == "same-origin"
        assert initial.document_count == 1
        assert initial.inquiry_count == 1
        catalog = InquiryCatalog.model_validate_json(
            _request(server, "/api/inquiries?limit=1&q=Offline").data
        )
        assert catalog.entries[0].inquiry_id == inquiry_id
        inquiry_reply = _request(server, f"/api/inquiries/{inquiry_id}")
        inquiry = LiveInquiry.model_validate_json(inquiry_reply.data)
        assert inquiry.analytics.inquiry_id == inquiry_id
        assert len(inquiry.analytics.cells) == 2
        assert b"plain data" not in inquiry_reply.data
        source = tmp_path / "second.txt"
        _ = source.write_text("Newly retained text", encoding="utf-8")
        _ = ingest(source, store)
        after_append = tuple(store.iter_record_bytes())
        updated = WorkspaceCorpus.model_validate_json(_request(server, "/api/workspace").data)
        assert updated.document_count == 2
        assert updated.workspace_sha256 != initial.workspace_sha256
    assert tuple(store.iter_record_bytes()) == after_append


def test_p3if_inquiry_audit_is_read_only_and_requires_an_exact_inquiry(tmp_path: Path) -> None:
    store, inquiry_id = viewer_fixture(tmp_path, "An ordinary inquiry")
    with _serving(store) as server:
        target = f"/api/p3if-inquiry-audit/{inquiry_id}"
        audit = _request(server, target)
        assert audit.status == HTTPStatus.OK
        assert audit.headers["Cache-Control"] == "no-store"
        receipt = P3IFInquiryAudit.model_validate_json(audit.data)
        assert receipt.inquiry_id == inquiry_id
        assert receipt.status == "unbound"
        assert not receipt.bindings
        assert _request(server, target + "?unexpected=1").status == HTTPStatus.BAD_REQUEST
        assert _request(server, target, method="POST").status == HTTPStatus.METHOD_NOT_ALLOWED
        assert (
            _request(server, "/api/p3if-inquiry-audit/" + "0" * 64).status == HTTPStatus.NOT_FOUND
        )


def test_exact_unicode_search_and_provenance_use_json_routes(tmp_path: Path) -> None:
    text = "A 🚀 plus local details."
    store, _ = viewer_fixture(tmp_path, text)
    before = tuple(store.iter_record_bytes())
    document = inspect_workspace(store).documents[0]
    with _serving(store) as server:
        search = _request(server, "/api/search?" + urlencode({"q": "🚀", "limit": 2}))
        assert search.status == HTTPStatus.OK
        assert search.headers["Content-Type"] == "application/json; charset=utf-8"
        hits = LiveSearchPage.model_validate_json(search.data).hits
        assert len(hits) == 1
        assert hits[0].document_id == document.document_id
        assert (hits[0].exact, hits[0].start, hits[0].end) == ("🚀", 2, 3)
        provenance = _request(
            server, f"/api/provenance/{document.document_id}?start=2&end=3&link_offset=0"
        )
        assert provenance.status == HTTPStatus.OK
        proof = LiveProvenance.model_validate_json(provenance.data)
        assert proof.record_id == document.document_id
        assert proof.source_status == "verified"
        assert proof.excerpt is not None
        assert (proof.excerpt.exact, proof.excerpt.start, proof.excerpt.end) == ("🚀", 2, 3)
        assert any(link.direction == "incoming" for link in proof.links)
        missing = _request(server, "/api/provenance/" + "0" * 64)
        assert missing.status == HTTPStatus.NOT_FOUND
        assert b"record_missing" in missing.data
    assert tuple(store.iter_record_bytes()) == before


def test_legacy_large_source_search_hit_opens_at_its_exact_offset(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    start = INSPECTION_LIMITS.text_codepoints + 1
    data = b"a" * start + "🚀".encode()
    identity = store.put_record(
        Document(
            source_sha256=store.put_blob(data, area="sources"),
            text_sha256=store.put_blob(data, area="texts"),
            parser=UTF8_PARSER,
        )
    )
    with _serving(store) as server:
        response = _request(server, "/api/search?" + urlencode({"q": "🚀"}))
        assert response.status == HTTPStatus.OK
        (hit,) = LiveSearchPage.model_validate_json(response.data).hits
        assert (hit.document_id, hit.start, hit.end, hit.exact) == (
            identity,
            start,
            start + 1,
            "🚀",
        )
        proof = _request(server, f"/api/provenance/{identity}?start={hit.start}&end={hit.end}")
        assert proof.status == HTTPStatus.OK
    api = LiveProvenance.model_validate_json(proof.data)
    direct = workspace_provenance(store, identity, start=hit.start, end=hit.end)
    assert api == direct
    assert api.excerpt is not None
    assert (api.excerpt.start, api.excerpt.end, api.excerpt.exact) == (start, start + 1, "🚀")


def test_search_resumes_overlapping_matches_in_the_same_document_after_hit_limit(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "workspace")
    source = tmp_path / "repeated.txt"
    _ = source.write_text("🚀 " + "a" * (MAX_LIVE_OFFSET + 4), encoding="utf-8")
    identity, _ = ingest(source, store)
    with _serving(store) as server:
        start = _request(server, f"/api/search?q=aa&limit=1&offset={MAX_LIVE_OFFSET}")
        assert start.status == HTTPStatus.OK
        first = LiveSearchPage.model_validate_json(start.data)
        (hit,) = first.hits
        assert first.stop_reason == "hit_window"
        assert first.next_offset is None
        assert first.next_document_offset is None
        cursor = first.next_match
        assert cursor is not None
        assert cursor.document_offset == 0
        assert cursor.source_start == hit.start + 1 == MAX_LIVE_OFFSET + 3

        base = (
            f"/api/search?q=aa&limit=1&document_offset={cursor.document_offset}"
            f"&source_start={cursor.source_start}"
        )
        second_reply = _request(server, base)
        assert second_reply.status == HTTPStatus.OK
        second = LiveSearchPage.model_validate_json(second_reply.data)
        assert second.next_offset == 1
        third_reply = _request(server, f"{base}&offset={second.next_offset}")
        assert third_reply.status == HTTPStatus.OK
        last = LiveSearchPage.model_validate_json(third_reply.data)

    assert all(page.workspace_sha256 == first.workspace_sha256 for page in (second, last))
    assert [(match.document_id, match.start) for match in (*second.hits, *last.hits)] == [
        (identity, cursor.source_start),
        (identity, cursor.source_start + 1),
    ]
    assert last.source_start == cursor.source_start
    assert last.stop_reason == "end"
    assert last.next_match is last.next_offset is None
    assert not last.scope_complete


@pytest.mark.parametrize(
    ("target", "status"),
    [
        ("/assets/../source.txt", HTTPStatus.NOT_FOUND),
        ("/assets/%2e%2e/source.txt", HTTPStatus.NOT_FOUND),
        ("/api/search?q=one&q=two", HTTPStatus.BAD_REQUEST),
        ("/api/search?q=%FF", HTTPStatus.BAD_REQUEST),
        ("/api/search?q=%zz", HTTPStatus.BAD_REQUEST),
        ("/api/search?q=word&limit=51", HTTPStatus.BAD_REQUEST),
        ("/api/search?q=word&document_offset=-1", HTTPStatus.BAD_REQUEST),
        ("/api/search?q=word&source_start=-1", HTTPStatus.BAD_REQUEST),
        ("/api/inquiries?offset=1&extra=1", HTTPStatus.BAD_REQUEST),
        ("/api/workspace?document_offset=10001", HTTPStatus.BAD_REQUEST),
        ("/api/inquiries/not-a-hash", HTTPStatus.BAD_REQUEST),
        ("/api/provenance/" + "1" * 64 + "?start=0", HTTPStatus.BAD_REQUEST),
        ("/api/provenance/" + "1" * 64 + "?start=0&end=4097", HTTPStatus.BAD_REQUEST),
        ("//api/workspace", HTTPStatus.BAD_REQUEST),
        ("/" + "a" * 4097, HTTPStatus.BAD_REQUEST),
    ],
)
def test_request_parameters_and_paths_fail_closed(
    tmp_path: Path, target: str, status: HTTPStatus
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        reply = _request(server, target)
        assert reply.status == status
        assert reply.headers["Content-Type"] == "application/json; charset=utf-8"
        assert str(tmp_path).encode() not in reply.data


def test_browser_origin_methods_and_request_bodies_are_admitted_separately(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        denied = (
            _request(server, "/api/workspace", host=f"localhost:{server.server_port}"),
            _request(server, "/api/workspace", headers=(("Host", server.host_header),)),
            _request(server, "/api/workspace", headers=(("Origin", "https://example.invalid"),)),
            _request(server, "/api/workspace", headers=(("Origin", "null"),)),
            _request(server, "/api/workspace", headers=(("Sec-Fetch-Site", "same-site"),)),
            _request(server, "/", headers=(("Sec-Fetch-Site", "cross-site"),)),
        )
        assert all(reply.status == HTTPStatus.FORBIDDEN for reply in denied)
        assert not any("Access-Control-Allow-Origin" in reply.headers for reply in denied)
        permitted = _request(
            server,
            "/api/workspace",
            headers=(("Origin", server.url[:-1]), ("Sec-Fetch-Site", "same-origin")),
        )
        assert permitted.status == HTTPStatus.OK
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"):
            refused = _request(server, "/api/workspace", method=method)
            assert refused.status == HTTPStatus.METHOD_NOT_ALLOWED
            assert refused.headers["Allow"] == "GET"
        body = _request(server, "/api/workspace", headers=(("Content-Length", "4"),))
        chunked = _request(server, "/api/workspace", headers=(("Transfer-Encoding", "chunked"),))
        assert body.status == chunked.status == HTTPStatus.BAD_REQUEST
    assert tuple(store.iter_record_bytes()) == ()


def test_busy_replay_keeps_metadata_responsive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = Store(tmp_path / "workspace")
    entered, release = Event(), Event()
    first: list[Reply] = []

    def block(
        _store: Store,
        _query: str,
        *,
        limit: int,
        offset: int,
        document_offset: int,
        source_start: int,
    ) -> Record:
        assert (limit, offset, document_offset, source_start) == (30, 0, 0, 0)
        entered.set()
        assert release.wait(HANG_SECONDS)
        return Record()

    monkeypatch.setattr(live_server, "workspace_search", block)
    with _serving(store) as server:
        thread = Thread(target=lambda: first.append(_request(server, "/api/search?q=first")))
        thread.start()
        try:
            assert entered.wait(HANG_SECONDS)
            busy = _request(server, "/api/search?q=second")
            assert busy.status == HTTPStatus.SERVICE_UNAVAILABLE
            assert busy.headers["Retry-After"] == "1"
            assert _request(server, "/api/workspace").status == HTTPStatus.OK
        finally:
            release.set()
            thread.join(timeout=HANG_SECONDS)
        assert not thread.is_alive()
    assert [reply.status for reply in first] == [HTTPStatus.OK]


def test_connection_threads_are_bounded_before_reading(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server, ExitStack() as stack:
        address = ("127.0.0.1", server.server_port)
        for _ in range(8):
            connection = stack.enter_context(create_connection(address, timeout=HANG_SECONDS))
            connection.sendall(b"GET / HTTP/1.1\r\n")
        overloaded = stack.enter_context(create_connection(address, timeout=HANG_SECONDS))
        with overloaded.makefile("rb") as incoming:
            assert incoming.readline() == b"HTTP/1.0 503 Service Unavailable\r\n"


def test_connection_burst_before_accept_is_answered_not_reset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Open the whole burst before the accept loop runs, as when the serving thread is paused.
    monkeypatch.setattr(live_server, "_SOCKET_SECONDS", HANG_SECONDS)
    permits = live_server._CONNECTIONS  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    store = Store(tmp_path / "workspace")
    with create_live_server(store) as server, ExitStack() as stack:
        address = ("127.0.0.1", server.server_port)
        for _ in range(permits):
            connection = stack.enter_context(create_connection(address, timeout=HANG_SECONDS))
            connection.sendall(b"GET / HTTP/1.1\r\n")
        overloaded = stack.enter_context(create_connection(address, timeout=HANG_SECONDS))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            with overloaded.makefile("rb") as incoming:
                assert incoming.readline() == b"HTTP/1.0 503 Service Unavailable\r\n"
        finally:
            server.shutdown()
            thread.join(timeout=HANG_SECONDS)
        assert not thread.is_alive()


def test_browser_asset_burst_fits_the_loopback_connection_budget(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server, ExitStack() as stack:
        address = ("127.0.0.1", server.server_port)
        clients = [
            stack.enter_context(create_connection(address, timeout=HANG_SECONDS)) for _ in range(6)
        ]
        for client in clients:
            client.sendall(b"GET /assets/p3if.js HTTP/1.1\r\n")
        host = f"Host: {server.host_header}\r\n\r\n".encode()
        for client in clients:
            client.sendall(host)
        for client in clients:
            with client.makefile("rb") as response:
                assert response.readline() == b"HTTP/1.0 200 OK\r\n"


def test_live_inquiry_budget_and_invalid_server_port_refuse(tmp_path: Path) -> None:
    store, inquiry_id = viewer_fixture(tmp_path)
    with pytest.raises(SourceVerificationDeadlineError):
        _ = inspect_inquiry(store, inquiry_id, deadline=monotonic() - 1.0)
    with pytest.raises(FolioError, match="dashboard port"):
        _ = create_live_server(store, port=65536)


def test_workspace_read_errors_and_response_budget_never_reuse_prior_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, _ = viewer_fixture(tmp_path)
    with _serving(store) as server:
        assert _request(server, "/api/workspace").status == HTTPStatus.OK
        with monkeypatch.context() as patch:
            patch.setattr(live_server, "_MAX_JSON_BYTES", 16)
            oversized = _request(server, "/api/workspace")
            assert oversized.status == HTTPStatus.REQUEST_ENTITY_TOO_LARGE
            assert b"response_budget" in oversized.data
        corrupt = store.workspace / "records" / ("0" * 64)
        _ = corrupt.write_text("Do not echo this stored body", encoding="utf-8")
        refused = _request(server, "/api/workspace")
        assert refused.status == HTTPStatus.UNPROCESSABLE_CONTENT
        assert b"workspace_unavailable" in refused.data
        assert b"Do not echo" not in refused.data
