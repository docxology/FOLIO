"""Verify loopback authoring admission and immutable receipts on real sockets."""

import json
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path
from threading import Event, Thread

import pytest

from folio import live_server
from folio.cli_receipts import AnchorReceipt
from folio.contracts import Record, record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.live_assessment import LiveAssessmentReceipt
from folio.live_assessment_context import LiveAssessmentContext
from folio.live_authoring import (
    AuthoringChoices,
    LiveDocumentReceipt,
    LiveInquiryPassageRevision,
    LiveInquiryReceipt,
)
from folio.live_server import LiveAuthoringState, LiveInquiry, LiveServer, create_live_server
from folio.p3if_change_evidence import P3IFChangeDraft, P3IFChangeEvidence
from folio.p3if_library import import_p3if
from folio.p3if_models import P3IFDetail, P3IFEntry, P3IFPreview, P3IFTransition
from folio.source import ingest, make_anchor
from folio.storage import Store
from tests.domain_fixtures import frame, inquiry_fixture
from tests.hang_bounds import HANG_SECONDS
from tests.test_p3if_library import interchange_bytes

_CAPABILITY = "/api/authoring"
_DOCUMENT = "/api/authoring/documents?format=txt"
_CHOICES = "/api/authoring/choices"
_FETCH = (("Sec-Fetch-Site", "same-origin"),)
_RAW = ("Content-Type", "application/octet-stream")
_JSON = ("Content-Type", "application/json")
_AUTH = "X-Folio-Token"


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes


@contextmanager
def _serving(store: Store, *, write: bool = False) -> Generator[LiveServer]:
    with create_live_server(store, write=write) as server:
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
    method: str,
    target: str,
    *,
    headers: tuple[tuple[str, str], ...] = (),
    body: bytes | None = None,
) -> Reply:
    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=HANG_SECONDS)) as client:
        client.putrequest(method, target, skip_host=True)
        client.putheader("Host", server.host_header)
        for name, value in headers:
            client.putheader(name, value)
        if body is not None and not any(name.lower() == "content-length" for name, _ in headers):
            client.putheader("Content-Length", str(len(body)))
        client.endheaders(body)
        with client.getresponse() as response:
            return Reply(response.status, dict(response.getheaders()), response.read())


def _state(server: LiveServer) -> LiveAuthoringState:
    response = _request(server, "GET", _CAPABILITY, headers=_FETCH)
    assert response.status == HTTPStatus.OK
    assert response.headers["Cache-Control"] == "no-store"
    assert "Access-Control-Allow-Origin" not in response.headers
    return LiveAuthoringState.model_validate_json(response.body)


def _writer(server: LiveServer, state: LiveAuthoringState) -> tuple[tuple[str, str], ...]:
    assert state.token is not None
    return (*_FETCH, ("Origin", server.url[:-1]), (_AUTH, state.token))


def test_default_server_is_read_only_and_authoring_requires_its_own_origin(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        state = _state(server)
        assert not state.writable
        assert state.token is None
        status = _request(server, "GET", _CAPABILITY)
        assert status.status == HTTPStatus.FORBIDDEN
        denial = _request(
            server,
            "POST",
            _DOCUMENT,
            headers=(*_FETCH, ("Origin", server.url[:-1]), _RAW),
            body=b"must not publish",
        )
        assert denial.status == HTTPStatus.FORBIDDEN
        assert b"read_only" in denial.body
        choices = _request(server, "GET", _CHOICES + "?kind=document", headers=_FETCH)
        assert choices.status == HTTPStatus.FORBIDDEN
        assert b"read_only" in choices.body
    assert tuple(store.iter_record_bytes()) == ()


def test_enabled_server_keeps_tokens_out_of_urls_and_refuses_cross_origin(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store, write=True) as first, _serving(store, write=True) as second:
        state = _state(first)
        other = _state(second)
        assert state.writable
        assert state.token is not None
        assert other.token is not None
        assert len(state.token) == 43
        assert state.token != other.token

        refused = (
            _request(
                first,
                "GET",
                _CAPABILITY,
                headers=(("Sec-Fetch-Site", "cross-site"),),
            ),
            _request(
                first,
                "POST",
                _DOCUMENT,
                headers=(*_FETCH, (_AUTH, state.token), _RAW),
                body=b"missing Origin",
            ),
            _request(
                first,
                "POST",
                _DOCUMENT,
                headers=(*_FETCH, ("Origin", first.url[:-1]), (_AUTH, other.token), _RAW),
                body=b"another server's token",
            ),
            _request(
                first,
                "POST",
                _DOCUMENT,
                headers=(*_writer(first, state), (_AUTH, state.token), _RAW),
                body=b"ambiguous authorization",
            ),
            _request(
                first,
                "POST",
                _DOCUMENT,
                headers=(*_FETCH, ("Origin", "http://example.invalid"), (_AUTH, state.token), _RAW),
                body=b"foreign origin",
            ),
        )
        assert all(reply.status == HTTPStatus.FORBIDDEN for reply in refused)
        assert all(state.token.encode() not in reply.body for reply in refused)
        with_token_in_url = _request(
            first, "GET", f"{_CAPABILITY}?token={state.token}", headers=_FETCH
        )
        assert with_token_in_url.status == HTTPStatus.BAD_REQUEST
        assert state.token.encode() not in with_token_in_url.body
        denied_choice = _request(first, "GET", _CHOICES + "?kind=document", headers=_FETCH)
        assert denied_choice.status == HTTPStatus.FORBIDDEN
    assert tuple(store.iter_record_bytes()) == ()


def test_document_anchor_and_inquiry_round_trip(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    inquiry_frame = frame()
    frame_id = store.put_record(inquiry_frame)
    raw = "One\r\n🚀 plus notes.".encode()
    with _serving(store, write=True) as server:
        state = _state(server)
        author = _writer(server, state)
        uploaded = _request(server, "POST", _DOCUMENT, headers=(*author, _RAW), body=raw)
        assert uploaded.status == HTTPStatus.OK
        document = LiveDocumentReceipt.model_validate_json(uploaded.body)
        duplicate = _request(server, "POST", _DOCUMENT, headers=(*author, _RAW), body=raw)
        assert duplicate.status == HTTPStatus.OK
        assert duplicate.body == uploaded.body
        assert store.read_blob(document.document.source_sha256, area="sources") == raw
        assert document.document_id == record_id(document.document)

        path = "/api/authoring/anchors"
        selection = {"document_id": document.document_id, "start": 5, "end": 6}
        invalid = json.dumps({**selection, "exact": "X"}).encode()
        before = tuple(store.iter_record_bytes())
        refused = _request(server, "POST", path, headers=(*author, _JSON), body=invalid)
        assert refused.status == HTTPStatus.UNPROCESSABLE_CONTENT
        assert tuple(store.iter_record_bytes()) == before
        exact = json.dumps({**selection, "exact": "🚀"}).encode()
        response = _request(server, "POST", path, headers=(*author, _JSON), body=exact)
        assert response.status == HTTPStatus.OK
        passage = AnchorReceipt.model_validate_json(response.body)
        assert (passage.anchor.exact, passage.anchor.start, passage.anchor.end) == ("🚀", 5, 6)
        assert passage.anchor_id == record_id(passage.anchor)

        choices = _request(
            server,
            "GET",
            f"{_CHOICES}?kind=anchor&document_id={document.document_id}",
            headers=author,
        )
        assert choices.status == HTTPStatus.OK
        assert AuthoringChoices.model_validate_json(choices.body).entries[0].id == passage.anchor_id

        request = InquirySpec(
            key="operator-selection",
            version=1,
            name="Operator selection",
            question="What does this passage contain?",
            definition="Review a retained exact quote.",
            scope=inquiry_frame.scope,
            document_ids=(document.document_id,),
            anchor_ids=(passage.anchor_id,),
            frame_ids=(frame_id,),
            rationale="Preserve the exact passage and analysis frame.",
        )
        response = _request(
            server,
            "POST",
            "/api/authoring/inquiries",
            headers=(*author, _JSON),
            body=request.model_dump_json().encode(),
        )
        assert response.status == HTTPStatus.OK
        inquiry = LiveInquiryReceipt.model_validate_json(response.body)
        assert inquiry.inquiry_id == record_id(inquiry.inquiry)
        assert inquiry.inquiry.anchor_ids == (passage.anchor_id,)
    assert len(tuple(store.iter_record_bytes())) == 5


@pytest.mark.parametrize(
    ("headers", "target", "status"),
    [
        ((_RAW,), _DOCUMENT, HTTPStatus.LENGTH_REQUIRED),
        ((_RAW, ("Content-Length", "99999999")), _DOCUMENT, HTTPStatus.REQUEST_ENTITY_TOO_LARGE),
        (
            (_RAW, ("Content-Length", "1"), ("Content-Length", "1")),
            _DOCUMENT,
            HTTPStatus.BAD_REQUEST,
        ),
        (
            (_RAW, ("Content-Length", "1"), ("Content-Encoding", "gzip")),
            _DOCUMENT,
            HTTPStatus.BAD_REQUEST,
        ),
        ((_RAW, ("Transfer-Encoding", "chunked")), _DOCUMENT, HTTPStatus.BAD_REQUEST),
        (
            (_RAW, ("Content-Length", "1"), ("Expect", "100-continue")),
            _DOCUMENT,
            HTTPStatus.BAD_REQUEST,
        ),
        (
            (("Content-Type", "multipart/form-data; boundary=x"), ("Content-Length", "1")),
            _DOCUMENT,
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
        ),
        (
            (_RAW, ("Content-Length", "1")),
            _DOCUMENT + "&filename=/tmp/fake",
            HTTPStatus.BAD_REQUEST,
        ),
        (
            (_RAW, ("Content-Length", "1")),
            "/api/authoring/documents?format=zip",
            HTTPStatus.BAD_REQUEST,
        ),
        (
            (_JSON, ("Content-Length", "131073")),
            "/api/authoring/anchors",
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        ),
    ],
)
def test_upload_admits_framing_format_and_size_before_reading(
    tmp_path: Path,
    headers: tuple[tuple[str, str], ...],
    target: str,
    status: HTTPStatus,
) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store, write=True) as server:
        response = _request(
            server, "POST", target, headers=(*_writer(server, _state(server)), *headers)
        )
        assert response.status == status
    assert tuple(store.iter_record_bytes()) == ()


def test_partial_body_has_absolute_timeout_and_never_publishes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = Store(tmp_path / "workspace")
    monkeypatch.setattr(live_server, "_BODY_SECONDS", 0.1)
    with _serving(store, write=True) as server:
        response = _request(
            server,
            "POST",
            _DOCUMENT,
            headers=(*_writer(server, _state(server)), _RAW, ("Content-Length", "12")),
            body=b"partial",
        )
        assert response.status == HTTPStatus.REQUEST_TIMEOUT
        assert b"body_timeout" in response.body
    assert tuple(store.iter_record_bytes()) == ()


def test_replay_blocks_authoring_before_body_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = Store(tmp_path / "workspace")
    entered, release = Event(), Event()
    result: list[Reply] = []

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
    with _serving(store, write=True) as server:
        author = _writer(server, _state(server))
        worker = Thread(target=lambda: result.append(_request(server, "GET", "/api/search?q=work")))
        worker.start()
        try:
            assert entered.wait(HANG_SECONDS)
            refused = _request(
                server,
                "POST",
                _DOCUMENT,
                headers=(*author, _RAW, ("Content-Length", "12")),
            )
            assert refused.status == HTTPStatus.SERVICE_UNAVAILABLE
            assert refused.headers["Retry-After"] == "1"
        finally:
            release.set()
            worker.join(timeout=HANG_SECONDS)
        assert not worker.is_alive()
    assert [reply.status for reply in result] == [HTTPStatus.OK]
    assert tuple(store.iter_record_bytes()) == ()


def test_assessment_routes_enforce_capability_and_preserve_review_history(tmp_path: Path) -> None:
    store, declaration = inquiry_fixture(tmp_path)
    inquiry_id, _ = create_inquiry(store, declaration)
    anchor_id, frame_id = declaration.anchor_ids[0], declaration.frame_ids[0]
    context_path = f"/api/authoring/assessment-context/{inquiry_id}"
    pair_path = f"{context_path}?anchor_id={anchor_id}&frame_id={frame_id}"
    assessment_path = "/api/authoring/assessments"
    review_path = "/api/authoring/reviews"
    draft = json.dumps(
        {
            "inquiry_id": inquiry_id,
            "anchor_id": anchor_id,
            "frame_id": frame_id,
            "assessor": "Fixture author",
            "rationale": "The selected text contains the first observation.",
            "applicability": "applicable",
            "claim": {"speaker": "Fixture source", "claim_type": "definitional"},
            "observations": [
                {
                    "position_key": "a",
                    "state": "observed",
                    "citations": [{"anchor_id": anchor_id, "relation": "support"}],
                }
            ],
        }
    ).encode()
    before = tuple(store.iter_record_bytes())
    with _serving(store, write=True) as server:
        author = _writer(server, _state(server))
        assert _request(server, "GET", context_path, headers=_FETCH).status == HTTPStatus.FORBIDDEN
        for route in (assessment_path, review_path):
            refused = _request(server, "POST", route, headers=(*_FETCH, _JSON), body=draft)
            assert refused.status == HTTPStatus.FORBIDDEN
        assert tuple(store.iter_record_bytes()) == before
        wrong_query = _request(
            server, "GET", f"{context_path}?anchor_id={anchor_id}", headers=author
        )
        assert wrong_query.status == HTTPStatus.BAD_REQUEST
        reply = _request(server, "GET", pair_path, headers=author)
        assert reply.status == HTTPStatus.OK
        context = LiveAssessmentContext.model_validate_json(reply.body)
        assert context.current == ()
        assert context.passages[0].citation_eligibility == "verified"
        assert {position.key for position in context.positions} == {"a", "b"}

        posted = _request(server, "POST", assessment_path, headers=(*author, _JSON), body=draft)
        assert posted.status == HTTPStatus.OK
        assessment = LiveAssessmentReceipt.model_validate_json(posted.body)
        review = json.dumps(
            {
                "inquiry_id": inquiry_id,
                "assessment_id": assessment.assessment_id,
                "reviewer": "Fixture reviewer",
                "status": "changes_requested",
                "note": "Record a separate source for the other position.",
            }
        ).encode()
        reviewed = _request(server, "POST", review_path, headers=(*author, _JSON), body=review)
        assert reviewed.status == HTTPStatus.OK
        revision = LiveAssessmentReceipt.model_validate_json(reviewed.body)
        assert revision.assessment.revision_of == assessment.assessment_id
        assert revision.assessment.observations == assessment.assessment.observations
        duplicate = _request(server, "POST", review_path, headers=(*author, _JSON), body=review)
        assert duplicate.body == reviewed.body
        stale = _request(
            server,
            "POST",
            review_path,
            headers=(*author, _JSON),
            body=review.replace(b"changes_requested", b"approved"),
        )
        assert stale.status == HTTPStatus.CONFLICT

        reply = _request(server, "GET", pair_path, headers=author)
        assert reply.status == HTTPStatus.OK
        context = LiveAssessmentContext.model_validate_json(reply.body)
        assert [entry.assessment_id for entry in context.current] == [revision.assessment_id]
        assert [entry.assessment_id for entry in context.historical] == [assessment.assessment_id]
        citation = context.current[0].citations[0]
        assert (citation.anchor_id, citation.citation_eligibility) == (anchor_id, "verified")
        assert not context.current[0].reviewable
        assert context.total == 2


def test_inquiry_passage_revision_keeps_predecessor_and_requires_explicit_source(
    tmp_path: Path,
) -> None:
    store, declaration = inquiry_fixture(tmp_path)
    inquiry_id, inquiry = create_inquiry(store, declaration)
    source = tmp_path / "replay.txt"
    _ = source.write_text("Parser replay verifies retained text.", encoding="utf-8")
    document_id, _ = ingest(source, store)
    added_id, _ = make_anchor(store, document_id, 0, 13)
    competing_id, _ = make_anchor(store, document_id, 14, 22)
    path = "/api/authoring/inquiry-passage-revisions"
    payload = LiveInquiryPassageRevision(inquiry_id=inquiry_id, anchor_id=added_id)
    before = tuple(store.iter_record_bytes())

    with _serving(store, write=True) as server:
        headers = (*_writer(server, _state(server)), _JSON)
        refused = _request(
            server, "POST", path, headers=headers, body=payload.model_dump_json().encode()
        )
        assert refused.status == HTTPStatus.UNPROCESSABLE_CONTENT
        assert tuple(store.iter_record_bytes()) == before

        explicit = payload.model_copy(update={"include_document": True})
        body = explicit.model_dump_json().encode()
        response = _request(server, "POST", path, headers=headers, body=body)
        assert response.status == HTTPStatus.OK
        saved = LiveInquiryReceipt.model_validate_json(response.body)
        assert saved.inquiry.version == inquiry.version + 1
        assert saved.inquiry.revision_of == inquiry_id
        assert saved.inquiry.document_ids == (*inquiry.document_ids, document_id)
        assert saved.inquiry.anchor_ids == (*inquiry.anchor_ids, added_id)
        assert saved.inquiry.frame_ids == inquiry.frame_ids
        assert _request(server, "POST", path, headers=headers, body=body).body == response.body

        competing = explicit.model_copy(update={"anchor_id": competing_id})
        denied = _request(
            server, "POST", path, headers=headers, body=competing.model_dump_json().encode()
        )
        assert denied.status == HTTPStatus.CONFLICT
        assert len(tuple(store.iter_record_bytes())) == len(before) + 1

        old = _request(server, "GET", f"/api/inquiries/{inquiry_id}")
        current = _request(server, "GET", f"/api/inquiries/{saved.inquiry_id}")
        original = LiveInquiry.model_validate_json(old.body)
        assert original.inquiry == inquiry
        assert original.revision_status == "stale"
        assert LiveInquiry.model_validate_json(current.body).revision_status == "current"


def test_p3if_preview_and_import_are_same_origin_and_preserve_exact_graph(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    data = interchange_bytes()
    preview_path = "/api/authoring/p3if-preview"
    import_path = "/api/authoring/p3if"
    with _serving(store, write=True) as server:
        refused = _request(server, "POST", import_path, headers=(*_FETCH, _RAW), body=data)
        assert refused.status == HTTPStatus.FORBIDDEN
        auth = (*_writer(server, _state(server)), _RAW)
        preview = _request(server, "POST", preview_path, headers=auth, body=data)
        assert preview.status == HTTPStatus.OK
        assert tuple(store.iter_record_bytes()) == ()
        plan = P3IFPreview.model_validate_json(preview.body)
        saved = _request(server, "POST", import_path, headers=auth, body=data)
        assert saved.status == HTTPStatus.OK
        result = P3IFEntry.model_validate_json(saved.body)
        assert result.frames == plan.frames
        assert result.semantic_sha256 == plan.semantic_sha256
    with _serving(store) as server:
        detail = _request(server, "GET", f"/api/p3if/{result.import_id}?axis=relationship&q=pair")
        assert detail.status == HTTPStatus.OK
        graph = P3IFDetail.model_validate_json(detail.body)
        assert graph.items[0]["strength"] == 0
        assert "confidence" not in graph.items[0]


def test_p3if_transition_citations_use_the_same_origin_write_gate(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    raw = interchange_bytes()
    first = import_p3if(store, raw)
    second = import_p3if(store, raw.replace(b'"perspective_id": "v"', b'"perspective_id": null'))
    records = tuple(store.iter_record_bytes())
    suffix = f"/{first.import_id}?against={second.import_id}"
    change = f"/api/p3if-change{suffix}&kind=relationship&event_id=triad"
    pin = "/api/authoring/p3if-change"
    spec = {
        "before_import_id": first.import_id,
        "after_import_id": second.import_id,
        "kind": "relationship",
        "event_id": "triad",
    }
    body = json.dumps(spec).encode()
    with _serving(store, write=True) as server:
        transition = _request(server, "GET", f"/api/p3if-transition{suffix}&offset=0")
        assert transition.status == HTTPStatus.OK
        page = P3IFTransition.model_validate_json(transition.body)
        assert page.total == 1
        assert page.next_offset is None
        (event,) = page.transition.events
        assert event.before == ("p", "s", "v")
        assert event.after == ("p", "s", None)
        preview = _request(server, "GET", change)
        assert preview.status == HTTPStatus.OK
        evidence = P3IFChangeEvidence.model_validate_json(preview.body)
        assert evidence.before.span is not None
        assert evidence.after.span is not None
        assert evidence.before.span.pointer == "/relationships/1"
        assert evidence.after.span.pointer == "/relationships/1"
        missing = _request(server, "GET", change.replace("event_id=triad", "event_id=pair"))
        assert missing.status == HTTPStatus.NOT_FOUND
        denied = _request(server, "POST", pin, headers=(*_FETCH, _JSON), body=body)
        assert denied.status == HTTPStatus.FORBIDDEN
        assert tuple(store.iter_record_bytes()) == records

        auth = (*_writer(server, _state(server)), _JSON)
        saved = _request(server, "POST", pin, headers=auth, body=body)
        assert saved.status == HTTPStatus.OK
        draft = P3IFChangeDraft.model_validate_json(saved.body)
        assert draft.evidence == evidence
        assert draft.document_ids == (first.document_id, second.document_id)
        assert len(draft.anchors) == 2
        assert len(tuple(store.iter_record_bytes())) == len(records) + 2
        repeated = _request(server, "POST", pin, headers=auth, body=body)
        assert repeated.body == saved.body
        assert len(tuple(store.iter_record_bytes())) == len(records) + 2
