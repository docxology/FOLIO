"""Drive the A04-shaped P3IF change through citation, inquiry, assessment, review and revision."""

import json
import shutil
import subprocess
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

import pytest
from pydantic import JsonValue, TypeAdapter

from folio.live_assessment import LiveAssessmentReceipt
from folio.live_assessment_context import LiveAssessmentContext
from folio.live_authoring import LiveInquiryReceipt
from folio.live_server import LiveAuthoringState, LiveServer, create_live_server
from folio.ontology import Frame
from folio.p3if_change_evidence import P3IFChangeDraft, P3IFChangeEvidence
from folio.p3if_inquiry_audit import P3IFInquiryAudit
from folio.p3if_library import import_p3if
from folio.p3if_models import P3IFCatalog, P3IFEntry, P3IFTransition
from folio.storage import Store
from tests.hang_bounds import HANG_SECONDS

_ASSET_LIMIT = 1024 * 1024  # live_server serves at most 1 MiB per asset
_ASSETS = Path(__file__).resolve().parents[1] / "src" / "folio" / "live_assets"
_FETCH = (("Sec-Fetch-Site", "same-origin"),)
_JSON = ("Content-Type", "application/json")
_RAW = ("Content-Type", "application/octet-stream")
_FRAMEWORK = "test.navigation-study"
_REMOVED = "43bbdf6b-property-removed"
_ADDED = f"{_FRAMEWORK}/property~reporting-revision"
_REWIRED = "9facc6b7-relationship-rewired"


def _snapshot(*, after: bool) -> bytes:
    """Return an A04-shaped pair: one property replaced and one relationship rewired."""
    filler: list[dict[str, JsonValue]] = [
        {"id": f"filler-{index:02d}", "property_id": "keep", "process_id": "check"}
        for index in range(3)
    ]
    rewired: dict[str, JsonValue] = {
        "id": _REWIRED,
        "property_id": _ADDED if after else _REMOVED,
        "process_id": "report" if after else "check",
        "perspective_id": "steward",
    }
    properties: list[dict[str, JsonValue]] = [
        {"id": "keep", "name": "Traceability", "domain": "study"},
        {"id": _ADDED if after else _REMOVED, "name": "Reporting revision", "domain": "study"},
    ]
    if after:
        properties.reverse()
    data = {
        "format": "p3if.interchange",
        "version": 1,
        "framework": {"id": _FRAMEWORK, "name": "Navigation study"},
        "properties": properties,
        "processes": [
            {"id": "check", "name": "Check", "domain": "study"},
            {"id": "report", "name": "Report", "domain": "study"},
        ],
        "perspectives": [{"id": "steward", "name": "Steward", "domain": "study"}],
        "relationships": [rewired, *filler] if after else [*filler, rewired],
    }
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


@contextmanager
def _serving(store: Store) -> Generator[LiveServer]:
    with create_live_server(store, write=True) as server:
        assert server.server_address[0] == "127.0.0.1"
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=HANG_SECONDS)
            assert not thread.is_alive()


def _call(
    server: LiveServer,
    method: str,
    target: str,
    headers: tuple[tuple[str, str], ...] = _FETCH,
    body: bytes | None = None,
) -> tuple[int, bytes]:
    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=HANG_SECONDS)) as client:
        client.putrequest(method, target, skip_host=True)
        client.putheader("Host", server.host_header)
        for name, value in headers:
            client.putheader(name, value)
        if body is not None:
            client.putheader("Content-Length", str(len(body)))
        client.endheaders(body)
        with client.getresponse() as response:
            return response.status, response.read()


def _ok(reply: tuple[int, bytes]) -> bytes:
    status, body = reply
    assert status == HTTPStatus.OK, body[:400]
    return body


def _side_role(anchor_document: str, start: int, end: int, evidence: P3IFChangeEvidence) -> str:
    """Mirror the browser rule: match a retained anchor against each side's exact span."""
    matches = [
        side.span is not None
        and side.document_id == anchor_document
        and (side.span.start, side.span.end) == (start, end)
        for side in (evidence.before, evidence.after)
    ]
    return {(True, True): "both", (True, False): "before", (False, True): "after"}.get(
        (matches[0], matches[1]), "unmatched"
    )


@dataclass(frozen=True, slots=True)
class _Session:
    server: LiveServer
    store: Store
    author: tuple[tuple[str, str], ...]

    def get(self, target: str, *, write: bool = False) -> bytes:
        return _ok(_call(self.server, "GET", target, self.author if write else _FETCH))

    def post(self, path: str, value: object) -> bytes:
        body = json.dumps(value).encode()
        return _ok(_call(self.server, "POST", path, (*self.author, _JSON), body))


def _admit(server: LiveServer, store: Store) -> _Session:
    """Refuse tokenless and cross-origin writes, then return the same-origin author."""
    state = LiveAuthoringState.model_validate_json(_ok(_call(server, "GET", "/api/authoring")))
    assert state.writable
    assert state.token is not None
    path = "/api/authoring/p3if"
    refused = _call(server, "POST", path, (*_FETCH, _RAW), _snapshot(after=False))
    assert refused[0] == HTTPStatus.FORBIDDEN
    foreign = (("Sec-Fetch-Site", "cross-site"), ("Origin", "http://example.invalid"))
    assert _call(server, "POST", path, (*foreign, _RAW), b"{}")[0] == HTTPStatus.FORBIDDEN
    assert tuple(store.iter_record_bytes()) == ()
    author = (*_FETCH, ("Origin", server.url[:-1]), ("X-Folio-Token", state.token))
    return _Session(server, store, author)


def test_peer_catalog_uses_the_wire_contract_for_exact_framework_ids(tmp_path: Path) -> None:
    store = Store(tmp_path)
    identity = "\x1c"  # The wire's Unicode whitespace class differs from Python str.strip.
    replacement = json.dumps(identity).encode()
    before, after = (
        import_p3if(
            store, _snapshot(after=side).replace(json.dumps(_FRAMEWORK).encode(), replacement)
        )
        for side in (False, True)
    )
    with _serving(store) as server:
        query = urlencode({"framework_id": identity})
        catalog = P3IFCatalog.model_validate_json(_ok(_call(server, "GET", f"/api/p3if?{query}")))
        assert {item.import_id for item in catalog.entries} == {before.import_id, after.import_id}
        status, _ = _call(server, "GET", "/api/p3if?framework_id=%20%09")
        assert status == HTTPStatus.BAD_REQUEST


def _discover(session: _Session) -> tuple[str, str]:
    """Import both snapshots and check ordered stages on categorical ID-rank axes."""
    before, after = (
        P3IFEntry.model_validate_json(
            _ok(
                _call(
                    session.server,
                    "POST",
                    "/api/authoring/p3if",
                    (*session.author, _RAW),
                    _snapshot(after=side),
                )
            )
        ).import_id
        for side in (False, True)
    )
    page = P3IFTransition.model_validate_json(
        session.get(f"/api/p3if-transition/{before}?against={after}&offset=0")
    )
    axes = page.transition.axes
    assert list(axes.properties) == sorted(axes.properties)
    assert {_ADDED, _REMOVED, "keep"} <= set(axes.properties)
    events = {(event.kind, event.id): event for event in page.transition.events}
    removed = events["property", _REMOVED]
    added = events["property", _ADDED]
    assert (removed.change, removed.after) == ("removed", None)
    assert (added.change, added.before) == ("added", None)
    moved = events["relationship", _REWIRED]
    assert (moved.change, moved.rewired) == ("modified", True)
    assert moved.before == (_REMOVED, "check", "steward")
    assert moved.after == (_ADDED, "report", "steward")
    return before, after


def _cite(session: _Session, before: str, after: str) -> tuple[P3IFChangeDraft, dict[str, str]]:
    """Replay both sides, retain exact anchors, and map each anchor to its snapshot role."""
    suffix = f"/{before}?against={after}"
    evidence = P3IFChangeEvidence.model_validate_json(
        session.get(f"/api/p3if-change{suffix}&kind=relationship&event_id={_REWIRED}")
    )
    assert evidence.before.span is not None
    assert evidence.after.span is not None
    assert evidence.before.span.pointer == "/relationships/3"
    assert evidence.after.span.pointer == "/relationships/0"
    absent = P3IFChangeEvidence.model_validate_json(
        session.get(f"/api/p3if-change{suffix}&kind=property&event_id={_REMOVED}")
    )
    assert absent.before.span is not None
    assert absent.after.span is None
    request = {
        "before_import_id": before,
        "after_import_id": after,
        "kind": "relationship",
        "event_id": _REWIRED,
    }
    draft = P3IFChangeDraft.model_validate_json(session.post("/api/authoring/p3if-change", request))
    assert draft.evidence == evidence
    roles = {
        _side_role(anchor.document_id, anchor.start, anchor.end, evidence): anchor.anchor_id
        for anchor in draft.anchors
    }
    assert sorted(roles) == ["after", "before"]
    return draft, roles


def _inquire(session: _Session, draft: P3IFChangeDraft) -> str:
    """Publish an inquiry whose rationale carries the browser's exact binding line."""
    change = draft.evidence
    frame_id = draft.frames[0].frame_id
    binding = (
        f"P3IF {change.change} {change.kind} {json.dumps(change.event_id)} "
        f"· before import {change.before.import_id} · after import {change.after.import_id}."
    )
    spec = {
        "key": "a04-rewired-relationship",
        "version": 1,
        "revision_of": None,
        "name": f"P3IF modified · relationship {_REWIRED}",
        "question": "What changed for this relationship across the snapshots?",
        "definition": "Compare the declaration across two verified P3IF snapshots.",
        "scope": session.store.get_record(frame_id, Frame).scope.model_dump(mode="json"),
        "document_ids": list(draft.document_ids),
        "anchor_ids": [anchor.anchor_id for anchor in draft.anchors],
        "frame_ids": [frame_id],
        "rationale": f"Both snapshot sources establish the comparison scope.\n{binding}",
    }
    return LiveInquiryReceipt.model_validate_json(
        session.post("/api/authoring/inquiries", spec)
    ).inquiry_id


def _review(
    session: _Session, inquiry_id: str, assessment_id: str, status: str
) -> LiveAssessmentReceipt:
    decision = {
        "inquiry_id": inquiry_id,
        "assessment_id": assessment_id,
        "reviewer": "Fixture reviewer",
        "status": status,
        "note": f"Fixture decision: {status}.",
    }
    return LiveAssessmentReceipt.model_validate_json(
        session.post("/api/authoring/reviews", decision)
    )


def _assess_review_revise(session: _Session, inquiry_id: str, anchor_id: str, frame_id: str) -> str:
    """Assess, request changes, revise, and approve; return the approved head."""
    pair = (
        f"/api/authoring/assessment-context/{inquiry_id}?anchor_id={anchor_id}&frame_id={frame_id}"
    )
    context = LiveAssessmentContext.model_validate_json(session.get(pair, write=True))
    assert context.current == ()
    spec = {
        "inquiry_id": inquiry_id,
        "anchor_id": anchor_id,
        "frame_id": frame_id,
        "assessor": "Fixture assessor",
        "rationale": "The comparison declaration rewires the relationship endpoints.",
        "applicability": "applicable",
        "claim": {"speaker": "Snapshot maintainer", "claim_type": "definitional"},
        "observations": [
            {
                "position_key": context.positions[0].key,
                "state": "observed",
                "citations": [{"anchor_id": anchor_id, "relation": "support"}],
            }
        ],
    }
    first = LiveAssessmentReceipt.model_validate_json(
        session.post("/api/authoring/assessments", spec)
    )
    assert first.assessment.review.status == "unreviewed"
    requested = _review(session, inquiry_id, first.assessment_id, "changes_requested")
    assert requested.assessment.revision_of == first.assessment_id
    assert requested.assessment.review.status == "changes_requested"
    revision = {
        **spec,
        "assessment_id": requested.assessment_id,
        "rationale": "Both stages are cited; the endpoints changed between them.",
    }
    revised = LiveAssessmentReceipt.model_validate_json(
        session.post("/api/authoring/assessment-revisions", revision)
    )
    assert revised.assessment.revision_of == requested.assessment_id
    assert revised.assessment.review.status == "unreviewed"
    approved = _review(session, inquiry_id, revised.assessment_id, "approved")
    assert approved.assessment.revision_of == revised.assessment_id
    assert approved.assessment.review.status == "approved"

    context = LiveAssessmentContext.model_validate_json(session.get(pair, write=True))
    assert [entry.assessment_id for entry in context.current] == [approved.assessment_id]
    history = {entry.assessment_id: entry for entry in context.historical}
    assert set(history) == {first.assessment_id, requested.assessment_id, revised.assessment_id}
    assert history[revised.assessment_id].assessment.revision_of == requested.assessment_id
    assert context.total == 4
    return approved.assessment_id


def test_a04_change_drives_citation_inquiry_review_and_revision(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    with _serving(store) as server:
        session = _admit(server, store)
        before, after = _discover(session)
        draft, roles = _cite(session, before, after)
        inquiry_id = _inquire(session, draft)
        head = _assess_review_revise(session, inquiry_id, roles["after"], draft.frames[0].frame_id)

        # Decision: the read-only audit keeps both roles and reports the approved head.
        records = tuple(store.iter_record_bytes())
        audit = P3IFInquiryAudit.model_validate_json(
            session.get(f"/api/p3if-inquiry-audit/{inquiry_id}")
        )
        assert audit.status == "verified"
        assert audit.review_status == "approved"
        (bound,) = audit.bindings
        assert bound.before is not None
        assert bound.after is not None
        assert bound.before.anchor_id == roles["before"]
        assert bound.after.anchor_id == roles["after"]
        assert [item.assessment_id for item in audit.assessments] == [head]
        assert tuple(store.iter_record_bytes()) == records


def test_workbench_assets_name_roles_views_and_ordinal_stages() -> None:
    transition = (_ASSETS / "p3if_transition.js").read_text(encoding="utf-8")
    inspector = (_ASSETS / "inspector.js").read_text(encoding="utf-8")
    page = (_ASSETS / "index.html").read_text(encoding="utf-8")
    assessment = (_ASSETS / "assessment_authoring.js").read_text(encoding="utf-8")
    for text in (
        "Before (baseline)",
        "After (comparison)",
        "Before & After (shared source)",
        "Properties \N{MULTIPLICATION SIGN} Processes",
        "Properties \N{MULTIPLICATION SIGN} Perspectives",
        "Processes \N{MULTIPLICATION SIGN} Perspectives",
        '"aria-pressed"',
        "prefers-reduced-motion",
        "Previous mark",
        "Next mark",
        "categorical",
        "no calendar",
        "anchorRole(anchor, draft.evidence)",
    ):
        assert text in transition, text
    assert "anchor.document_id === draft.evidence.before.document_id" not in transition
    assert "Comparison snapshot roles" in inspector
    assert "Currently viewing" in inspector
    assert 'id="detail-roles"' in page
    assert page.index('id="detail-roles"') < page.index('id="detail-body"')
    for text in ("Unreviewed", "Changes requested", "Approved", "Revision of"):
        assert text in assessment, text
    for asset in _ASSETS.iterdir():
        assert asset.stat().st_size <= _ASSET_LIMIT, asset.name


def test_snapshot_view_status_text_uses_snapshot_view_wording() -> None:
    workbench = (_ASSETS / "p3if.js").read_text(encoding="utf-8")
    transition = (_ASSETS / "p3if_transition.js").read_text(encoding="utf-8")
    for text in (
        "Loading snapshot views\N{HORIZONTAL ELLIPSIS}",
        "The snapshot views did not match the selected snapshot identities.",
        "The snapshot view controls could not load.",
        "Retry snapshot views",
    ):
        assert text in workbench, text
    for asset in (workbench, transition):
        assert "3D and Time" not in asset
        assert "3D + Time" not in asset
    assert 'focusable ${plotted.length === 1 ? "mark" : "marks"}' in transition
    assert "focusable marks`" not in transition


_NODE_CHECK = r"""
const fs = require("node:fs");
const vm = require("node:vm");
const context = {window: {}, Intl, Math, Number, Object, String, Array, Map, Boolean, JSON};
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const api = context.window.FolioP3IFTransition;
const side = (document_id, start, end) => ({document_id, import_id: "i".repeat(64),
  span: start === null ? null : {start, end, pointer: "/relationships/0"}});
const evidence = {before: side("a", 10, 20), after: side("b", 5, 9)};
const shared = {before: side("a", 10, 20), after: side("a", 10, 20)};
const absent = {before: side("a", 10, 20), after: side("b", null, null)};
const events = [
  {before: ["p", "s", null], after: ["p", null, null]},
  {before: null, after: ["p", "s", "v"]},
  {before: [null, null, "v"], after: null},
  {before: ["p", null, null], after: ["p", "s", null]},
];
process.stdout.write(JSON.stringify({
  before: api.anchorRole({document_id: "a", start: 10, end: 20}, evidence),
  after: api.anchorRole({document_id: "b", start: 5, end: 9}, evidence),
  sameDocumentWrongSpan: api.anchorRole({document_id: "a", start: 5, end: 9}, evidence),
  both: api.anchorRole({document_id: "a", start: 10, end: 20}, shared),
  absentPeer: api.anchorRole({document_id: "b", start: 5, end: 9}, absent),
  beforePlane: api.planeCounts(events, 0, [0, 1]),
  afterPlane: api.planeCounts(events, 1, [1, 2]),
  roles: api.ROLES,
  views: api.VIEWS.map((view) => view.key),
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_transition_role_and_plane_helpers_follow_exact_spans() -> None:
    node = shutil.which("node")
    assert node is not None
    script = _ASSETS / "p3if_transition.js"
    result = subprocess.run(  # noqa: S603 - fixed local interpreter and repository asset
        [node, "-e", _NODE_CHECK, str(script)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    report = TypeAdapter(dict[str, JsonValue]).validate_json(result.stdout)
    assert report["before"] == "before"
    assert report["after"] == "after"
    assert report["sameDocumentWrongSpan"] is None
    assert report["both"] == "both"
    assert report["absentPeer"] is None
    assert report["beforePlane"] == {"plotted": 2, "baseLine": 1, "unplaced": 1, "absent": 1}
    assert report["afterPlane"] == {"plotted": 2, "baseLine": 1, "unplaced": 1, "absent": 1}
    assert report["roles"] == {
        "before": "Before (baseline)",
        "after": "After (comparison)",
        "both": "Before & After (shared source)",
    }
    assert report["views"] == [
        "3d",
        "properties-processes",
        "properties-perspectives",
        "processes-perspectives",
        "table",
    ]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_transition_follows_motion_preferences_and_keeps_reselected_evidence_usable() -> None:
    node = shutil.which("node")
    assert node is not None
    harness = Path(__file__).parent / "fixtures" / "p3if-transition-motion.cjs"
    _ = subprocess.run(  # noqa: S603 - fixed local interpreter and repository assets
        [node, str(harness), str(_ASSETS / "p3if_transition.js")],
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=True,
    )
