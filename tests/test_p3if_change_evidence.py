"""Verify P3IF event citations against exact noncanonical JSON and native records."""

import json
from hashlib import sha256
from pathlib import Path
from time import monotonic

import pytest
from pydantic import JsonValue, TypeAdapter
from typer.testing import CliRunner

from folio import p3if_change_evidence
from folio.cli import app
from folio.contracts import FolioError
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.live_assessment import (
    LiveAssessmentCitation,
    LiveAssessmentClaim,
    LiveAssessmentObservation,
    LiveAssessmentReview,
    LiveAssessmentSpec,
    create_live_assessment,
    review_live_assessment,
)
from folio.live_authoring import create_live_document
from folio.live_evidence import MAX_LIVE_EXCERPT, workspace_provenance
from folio.ontology import Frame
from folio.p3if_change_evidence import (
    P3IFChangeCitationPage,
    P3IFChangeDraft,
    P3IFChangeEvidencePage,
    P3IFChangeEvidenceRequest,
    P3IFChangeMissingError,
    P3IFSourceCitation,
    preview_p3if_change,
    preview_p3if_change_citations,
    preview_p3if_change_page,
    preview_p3if_source_citation,
    replay_p3if_change_request,
    retain_p3if_change,
)
from folio.p3if_inquiry_audit import P3IFInquiryAuditMissingError, audit_p3if_inquiry
from folio.p3if_library import P3IFComparisonScopeError, import_p3if
from folio.records import verify_workspace
from folio.source import make_anchor, resolve_anchor
from folio.source_verification import SourceVerificationDeadlineError
from folio.storage import Store

_EVENT = "relation-é"
_PROPERTY = "property-é"
_STEADY: dict[str, JsonValue] = {"id": "steady", "property_id": _PROPERTY, "process_id": "check"}


def _source(
    relationships: list[dict[str, JsonValue]],
    *,
    framework: str = "test.archive",
    name: str = "Archive 🔍",
    compact: bool = False,
) -> bytes:
    data = {
        "format": "p3if.interchange",
        "version": 1,
        "framework": {
            "id": framework,
            "name": name,
            "metadata": {"relationships": [{"id": _EVENT, "decoy": "} \\ ["}]},
        },
        "properties": [{"id": _PROPERTY, "name": "Fidelity", "domain": "archive"}],
        "processes": [
            {"id": "check", "name": "Check", "domain": "archive"},
            {"id": "repeat", "name": "Repeat", "domain": "archive"},
        ],
        "perspectives": [{"id": "view", "name": "Custodian", "domain": "archive"}],
        "relationships": relationships,
    }
    if compact:
        return ("\t" + json.dumps(data, ensure_ascii=True, separators=(",", ":"))).encode("utf-8")
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").replace("\n", "\r\n").encode()


def _request(before: str, after: str, event_id: str = _EVENT) -> bytes:
    return (
        P3IFChangeEvidenceRequest(
            before_import_id=before,
            after_import_id=after,
            kind="relationship",
            event_id=event_id,
        )
        .model_dump_json()
        .encode()
    )


def _relation(
    process: str, *, note: str = "literal { brackets ] and \\ escapes"
) -> dict[str, JsonValue]:
    return {
        "id": _EVENT,
        "property_id": _PROPERTY,
        "process_id": process,
        "perspective_id": "view",
        "metadata": {"note": note},
    }


def test_modified_event_binds_exact_unicode_source_and_composes_native_inquiry(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    left = _source([_STEADY, _relation("check")])
    right = _source([_relation("repeat"), _STEADY], compact=True)
    before = import_p3if(store, left)
    after = import_p3if(store, right)
    initial = dict(store.iter_record_bytes())

    evidence = preview_p3if_change(store, before.import_id, after.import_id, "relationship", _EVENT)
    assert dict(store.iter_record_bytes()) == initial
    assert evidence.change == "modified"
    assert evidence.rewired
    assert evidence.fields == ("process_id",)
    assert evidence.before.source_sha256 == before.source_sha256
    assert evidence.after.text_sha256 == after.source_sha256
    assert evidence.before.semantic_sha256 == before.semantic_sha256

    left_span, right_span = evidence.before.span, evidence.after.span
    assert left_span is not None
    assert right_span is not None
    assert left_span.pointer == "/relationships/1"
    assert right_span.pointer == "/relationships/0"
    assert left_span.start < left_span.start_byte
    assert right_span.start == right_span.start_byte
    for raw, span in ((left, left_span), (right, right_span)):
        assert raw.decode()[span.start : span.end] == span.exact
        assert raw[span.start_byte : span.end_byte] == span.exact.encode("utf-8")
        assert sha256(span.exact.encode("utf-8")).hexdigest() == span.quote_sha256
    assert "\r\n" in left_span.exact
    assert r"\u00e9" in right_span.exact
    assert json.loads(left_span.exact) == _relation("check")
    assert json.loads(right_span.exact) == _relation("repeat")

    draft = retain_p3if_change(store, _request(before.import_id, after.import_id))
    assert draft.evidence == evidence
    assert draft.document_ids == (before.document_id, after.document_id)
    assert len(draft.anchors) == 2
    assert {frame.axis for frame in draft.frames} == {"property", "process", "perspective"}
    for anchor in draft.anchors:
        assert resolve_anchor(store, anchor.anchor_id) == anchor.exact
    assert retain_p3if_change(store, _request(before.import_id, after.import_id)) == draft
    assert set(dict(store.iter_record_bytes())) - set(initial) == {
        item.anchor_id for item in draft.anchors
    }

    frame_ids = tuple(frame.frame_id for frame in draft.frames)
    scope = store.get_record(frame_ids[0], Frame).scope
    _, inquiry = create_inquiry(
        store,
        InquirySpec(
            key="check-rewired-relationship",
            name="Investigate the relationship revision",
            question="How did the declared process endpoint change?",
            definition="Compare the two exact source declarations.",
            version=1,
            scope=scope,
            document_ids=draft.document_ids,
            anchor_ids=tuple(anchor.anchor_id for anchor in draft.anchors),
            frame_ids=frame_ids,
            rationale="The verified source declarations establish the documented revision.",
        ),
    )
    assert len(inquiry.anchor_ids) == 2
    assert not verify_workspace(store)


def test_change_evidence_cli_preserves_read_only_replay_and_retains_exact_anchors(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_relation("check"), _STEADY]))
    after = import_p3if(store, _source([_STEADY, _relation("repeat")], compact=True))
    arguments = [
        "p3if",
        "change-evidence",
        before.import_id,
        after.import_id,
        "relationship",
        _EVENT,
        "--workspace",
        str(tmp_path),
    ]
    runner = CliRunner()
    initial = dict(store.iter_record_bytes())
    preview = runner.invoke(app, arguments)
    assert preview.exit_code == 0, preview.output
    evidence = preview_p3if_change(store, before.import_id, after.import_id, "relationship", _EVENT)
    assert json.loads(preview.stdout) == evidence.model_dump(mode="json")
    assert dict(store.iter_record_bytes()) == initial

    retained = runner.invoke(app, [*arguments, "--retain"])
    assert retained.exit_code == 0, retained.output
    draft = P3IFChangeDraft.model_validate_json(retained.stdout)
    assert draft.evidence == evidence
    assert set(dict(store.iter_record_bytes())) - set(initial) == {
        anchor.anchor_id for anchor in draft.anchors
    }
    for anchor in draft.anchors:
        assert resolve_anchor(store, anchor.anchor_id) == anchor.exact
    assert runner.invoke(app, [*arguments, "--retain"]).stdout == retained.stdout


def test_source_citation_replays_unchanged_declarations_and_absence(tmp_path: Path) -> None:
    store = Store(tmp_path)
    left = _source([_relation("check"), _STEADY])
    right = _source([_STEADY, _relation("check")], compact=True)
    before = import_p3if(store, left)
    after = import_p3if(store, right)
    assert before.semantic_sha256 == after.semantic_sha256
    initial = dict(store.iter_record_bytes())
    arguments = ["p3if", "source-citation", after.import_id, "relationship"]
    found = CliRunner().invoke(app, [*arguments, "steady", "--workspace", str(tmp_path)])
    assert found.exit_code == 0, found.output
    citations = (
        preview_p3if_source_citation(store, before.import_id, "relationship", "steady"),
        P3IFSourceCitation.model_validate_json(found.stdout),
    )
    for index, (citation, raw) in enumerate(zip(citations, (left, right), strict=True)):
        assert citation.source_sha256 == sha256(raw).hexdigest()
        assert citation.kind == "relationship"
        assert citation.declaration_id == "steady"
        assert citation.span is not None
        span = citation.span
        assert span.pointer == f"/relationships/{1 - index}"
        quote = raw[span.start_byte : span.end_byte]
        assert raw.decode()[span.start : span.end].encode() == quote
        assert json.loads(quote) == _STEADY
        assert sha256(quote).hexdigest() == span.quote_sha256

    missing = CliRunner().invoke(app, [*arguments, "absent", "--workspace", str(tmp_path)])
    assert missing.exit_code == 0, missing.output
    assert P3IFSourceCitation.model_validate_json(missing.stdout).span is None
    assert dict(store.iter_record_bytes()) == initial

    (tmp_path / "sources" / after.source_sha256).unlink()
    unavailable = CliRunner().invoke(app, [*arguments, "steady", "--workspace", str(tmp_path)])
    assert unavailable.exit_code != 0


def test_change_evidence_pages_match_individual_replay_and_leave_workspace_unchanged(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_relation("check"), _STEADY]))
    after = import_p3if(
        store,
        _source(
            [_relation("repeat"), {**_STEADY, "id": "added"}],
            name="Updated archive 🔍",
            compact=True,
        ),
    )
    initial = dict(store.iter_record_bytes())
    arguments = [
        "p3if",
        "change-evidence-page",
        before.import_id,
        after.import_id,
        "--workspace",
        str(tmp_path),
        "--limit",
        "2",
    ]
    runner = CliRunner()
    first = runner.invoke(app, arguments)
    second = runner.invoke(app, [*arguments, "--offset", "2"])
    assert first.exit_code == second.exit_code == 0, first.output + second.output

    page_one = P3IFChangeEvidencePage.model_validate_json(first.stdout)
    page_two = P3IFChangeEvidencePage.model_validate_json(second.stdout)
    assert page_one.offset == 0
    assert page_one.next_offset == page_two.offset == 2
    assert page_one.total == page_two.total == 4
    assert page_one.before_import_id == before.import_id
    assert page_one.after_import_id == after.import_id
    assert page_two.next_offset is None
    items = page_one.items + page_two.items
    assert [(event.kind, event.change) for event in items] == [
        ("framework", "modified"),
        ("relationship", "added"),
        ("relationship", "modified"),
        ("relationship", "removed"),
    ]
    assert items[1].before.span is None
    assert items[3].after.span is None
    for event in items:
        assert event == preview_p3if_change(
            store, before.import_id, after.import_id, event.kind, event.event_id
        )
    assert dict(store.iter_record_bytes()) == initial


def test_single_change_refuses_a_receipt_after_the_replay_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_relation("check")]))
    after = import_p3if(store, _source([_relation("repeat")]))
    request = P3IFChangeEvidenceRequest.model_validate_json(
        _request(before.import_id, after.import_id)
    )
    deadline = monotonic() + 60
    checks = iter((deadline - 1, deadline))
    monkeypatch.setattr(p3if_change_evidence, "monotonic", lambda: next(checks))
    with pytest.raises(SourceVerificationDeadlineError, match="replay time budget"):
        _ = replay_p3if_change_request(store, request, deadline=deadline)


def test_change_citations_cli_exports_complete_proofs_without_text(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_STEADY]))
    raw = _source([_STEADY, _relation("check", note="quote" * MAX_LIVE_EXCERPT)])
    after = import_p3if(store, raw)
    initial = dict(store.iter_record_bytes())
    result = CliRunner().invoke(
        app,
        [
            "p3if",
            "change-citations",
            before.import_id,
            after.import_id,
            "--workspace",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    payload = TypeAdapter(dict[str, JsonValue]).validate_json(result.stdout)
    page = P3IFChangeCitationPage.model_validate_json(result.stdout)
    assert (page.before_source_sha256, page.after_source_sha256) == (
        before.source_sha256,
        after.source_sha256,
    )
    assert set(payload) == {
        "schema_version",
        "before_source_sha256",
        "after_source_sha256",
        "items",
        "total",
        "offset",
        "next_offset",
    }
    (event,) = page.items
    assert (event.kind, event.event_id, event.change) == ("relationship", _EVENT, "added")
    assert event.before is None
    assert event.after is not None
    assert len(raw[event.after.start_byte : event.after.end_byte]) > MAX_LIVE_EXCERPT
    assert (
        event.after.quote_sha256
        == sha256(raw[event.after.start_byte : event.after.end_byte]).hexdigest()
    )
    assert event.after.start != event.after.start_byte
    items = payload["items"]
    assert isinstance(items, list)
    assert len(items) == 1
    item = items[0]
    assert isinstance(item, dict)
    span = item["after"]
    assert isinstance(span, dict)
    assert set(span) == {
        "schema_version",
        "pointer",
        "start",
        "end",
        "start_byte",
        "end_byte",
        "quote_sha256",
    }
    assert dict(store.iter_record_bytes()) == initial


def test_empty_citation_page_binds_distinct_verified_sources(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_STEADY]))
    after = import_p3if(store, _source([_STEADY], compact=True))
    page = preview_p3if_change_citations(store, before.import_id, after.import_id)
    assert page.items == ()
    assert page.total == 0
    assert page.next_offset is None
    assert page.before_source_sha256 == before.source_sha256 != after.source_sha256
    assert page.after_source_sha256 == after.source_sha256
    _ = (store.workspace / "sources" / after.source_sha256).write_bytes(b"corrupt")
    with pytest.raises(FolioError, match="SHA-256"):
        _ = preview_p3if_change_citations(store, before.import_id, after.import_id)


def test_change_evidence_page_boundary_and_verified_empty_pair(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_STEADY]))
    after = import_p3if(store, _source([_STEADY], compact=True))
    unchanged = preview_p3if_change_page(store, before.import_id, after.import_id)
    assert unchanged.items == ()
    assert unchanged.total == 0
    assert unchanged.next_offset is None
    with pytest.raises(FolioError, match="evidence page size"):
        _ = preview_p3if_change_page(store, before.import_id, after.import_id, limit=17)
    with pytest.raises(FolioError, match="evidence offset"):
        _ = preview_p3if_change_page(store, before.import_id, after.import_id, offset=-1)
    source = store.workspace / "sources" / after.source_sha256
    _ = source.write_bytes(b"corrupt")
    with pytest.raises(FolioError, match="SHA-256"):
        _ = preview_p3if_change_page(store, before.import_id, after.import_id, offset=100)


def test_one_sided_change_and_long_quote_are_explicit(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_STEADY]))
    raw = _source([_STEADY, _relation("check", note="a" * (MAX_LIVE_EXCERPT + 200))])
    after = import_p3if(store, raw)
    add = retain_p3if_change(store, _request(before.import_id, after.import_id))
    assert add.evidence.change == "added"
    assert add.evidence.before.span is None
    assert add.document_ids == (before.document_id, after.document_id)
    (anchor,) = add.anchors
    span = add.evidence.after.span
    assert span is not None
    assert anchor.preview_truncated
    assert len(anchor.exact) == MAX_LIVE_EXCERPT
    exact = resolve_anchor(store, anchor.anchor_id)
    assert exact == raw.decode()[anchor.start : anchor.end]
    assert exact.encode("utf-8") == raw[span.start_byte : span.end_byte]
    assert span.quote_sha256 == sha256(exact.encode("utf-8")).hexdigest()
    assert span.quote_sha256 != sha256(span.exact.encode("utf-8")).hexdigest()
    receipt = workspace_provenance(store, anchor.anchor_id)
    assert receipt.source_status == "verified"
    assert receipt.excerpt is not None
    assert receipt.excerpt.next_start == anchor.start + MAX_LIVE_EXCERPT
    removal = retain_p3if_change(store, _request(after.import_id, before.import_id))
    assert removal.evidence.change == "removed"
    assert removal.evidence.after.span is None
    assert removal.anchors == add.anchors


def test_wrong_scope_unchanged_and_corrupt_changes_never_publish(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_STEADY, _relation("check")]))
    after = import_p3if(store, _source([_STEADY, _relation("repeat")]))
    same = import_p3if(store, _source([_STEADY, _relation("check")], compact=True))
    foreign = import_p3if(store, _source([_STEADY, _relation("repeat")], framework="other"))
    renamed = import_p3if(store, _source([_STEADY, _relation("check")], name="Renamed archive"))
    snapshot = dict(store.iter_record_bytes())

    framework = preview_p3if_change(
        store, before.import_id, renamed.import_id, "framework", before.framework_id
    )
    assert framework.before.span is not None
    assert framework.before.span.pointer == "/framework"
    assert framework.fields == ("name",)
    with pytest.raises(P3IFChangeMissingError, match="No such declared"):
        _ = retain_p3if_change(store, _request(before.import_id, same.import_id))
    with pytest.raises(P3IFChangeMissingError, match="No such declared"):
        _ = retain_p3if_change(store, _request(before.import_id, after.import_id, "steady"))
    with pytest.raises(P3IFComparisonScopeError, match="framework IDs"):
        _ = retain_p3if_change(store, _request(before.import_id, foreign.import_id))
    source = store.workspace / "sources" / after.source_sha256
    _ = source.write_bytes(b"corrupt")
    with pytest.raises(FolioError, match="SHA-256"):
        _ = retain_p3if_change(store, _request(before.import_id, after.import_id))
    assert dict(store.iter_record_bytes()) == snapshot


def _audit_spec(store: Store, draft: P3IFChangeDraft) -> InquirySpec:
    change = draft.evidence
    frame_id = draft.frames[0].frame_id
    return InquirySpec(
        key="audit-relationship-change",
        name="Audit the relationship change",
        question="Which exact records establish the change?",
        definition="Inspect the two declarations and their exact recorded citations.",
        version=1,
        scope=store.get_record(frame_id, Frame).scope,
        document_ids=draft.document_ids,
        anchor_ids=tuple(item.anchor_id for item in draft.anchors),
        frame_ids=(frame_id,),
        rationale=(
            "The selected documents preserve the original declarations.\r\n"
            f"P3IF {change.change} {change.kind} {json.dumps(change.event_id, ensure_ascii=False)} "
            f"· before import {change.before.import_id} · after import {change.after.import_id}."
        ),
    )


def test_inquiry_audit_keeps_current_exact_review_separate_from_citation_integrity(
    tmp_path: Path,
) -> None:
    event_id = 'id with "quotes", backslash \\, and 🔍\u2028'
    store = Store(tmp_path)
    before = import_p3if(store, _source([{**_relation("check"), "id": event_id}]))
    after = import_p3if(store, _source([{**_relation("repeat"), "id": event_id}], compact=True))
    draft = retain_p3if_change(store, _request(before.import_id, after.import_id, event_id))
    document = create_live_document(store, b"Additional context.", "txt")
    context_id, _ = make_anchor(store, document.document_id, 0, 18)
    spec = _audit_spec(store, draft)
    selected = spec.model_copy(
        update={
            "document_ids": (*spec.document_ids, document.document_id),
            "anchor_ids": (*spec.anchor_ids, context_id),
        }
    )
    inquiry_id, _ = create_inquiry(store, selected)
    other_id, _ = create_inquiry(store, selected.model_copy(update={"key": "other-inquiry"}))
    before_anchor, after_anchor = draft.anchors
    frame_id = selected.frame_ids[0]
    frame = store.get_record(frame_id, Frame)
    assessment = LiveAssessmentSpec(
        inquiry_id=inquiry_id,
        anchor_id=before_anchor.anchor_id,
        frame_id=frame_id,
        assessor="Source analyst",
        rationale="Compare the original relation with the later exact declaration.",
        applicability="applicable",
        observations=(
            LiveAssessmentObservation(
                position_key=frame.positions[0].key,
                state="observed",
                citations=(
                    LiveAssessmentCitation(anchor_id=after_anchor.anchor_id, relation="support"),
                    LiveAssessmentCitation(anchor_id=context_id, relation="contextual"),
                ),
            ),
        ),
        claim=LiveAssessmentClaim(speaker="Source editor", claim_type="definitional"),
    )
    prior = create_live_assessment(store, assessment.model_dump_json().encode())
    _ = create_live_assessment(
        store, assessment.model_copy(update={"inquiry_id": other_id}).model_dump_json().encode()
    )
    decision = LiveAssessmentReview(
        inquiry_id=inquiry_id,
        assessment_id=prior.assessment_id,
        reviewer="Review operator",
        status="approved",
        note="The identified before and after sources support the interpretation.",
    )
    reviewed = review_live_assessment(store, decision.model_dump_json().encode())

    original = dict(store.iter_record_bytes())
    report = audit_p3if_inquiry(store, inquiry_id)
    assert report.status == "verified"
    assert report.review_status == "approved"
    (binding,) = report.bindings
    assert binding.event_id == event_id
    assert binding.evidence == draft.evidence
    assert binding.before is not None
    assert binding.before.anchor_id == before_anchor.anchor_id
    assert binding.after is not None
    assert binding.after.anchor_id == after_anchor.anchor_id
    (head,) = report.assessments
    assert head.assessment_id == reviewed.assessment_id
    assert head.citation_integrity == "verified"
    assert {item.anchor_id for item in head.evidence} == {after_anchor.anchor_id, context_id}

    context_text = store.workspace / "texts" / document.document.text_sha256
    _ = context_text.write_bytes(b"Changed context.")
    damaged = audit_p3if_inquiry(store, inquiry_id)
    assert damaged.status == "verified"
    assert damaged.review_status == "approved"
    (head,) = damaged.assessments
    assert head.citation_integrity == "mismatch"
    assert {item.anchor_id: item.citation_integrity for item in head.evidence} == {
        after_anchor.anchor_id: "verified",
        context_id: "mismatch",
    }
    assert dict(store.iter_record_bytes()) == original
    assert context_text.read_bytes() == b"Changed context."


def test_inquiry_audit_discloses_missing_run_alongside_intact_review(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_relation("check")]))
    after = import_p3if(store, _source([_relation("repeat")]))
    draft = retain_p3if_change(store, _request(before.import_id, after.import_id))
    spec = _audit_spec(store, draft)
    inquiry_id, _ = create_inquiry(store, spec)
    frame_id = spec.frame_ids[0]
    frame = store.get_record(frame_id, Frame)
    assessment = LiveAssessmentSpec(
        inquiry_id=inquiry_id,
        anchor_id=spec.anchor_ids[0],
        frame_id=frame_id,
        assessor="Source analyst",
        rationale="The role of the relationship is uncertain.",
        applicability="undetermined",
        observations=(
            LiveAssessmentObservation(position_key=frame.positions[0].key, state="abstained"),
        ),
    )
    first = create_live_assessment(store, assessment.model_dump_json().encode())
    another = create_live_assessment(
        store,
        assessment.model_copy(update={"rationale": "A second independent reading."})
        .model_dump_json()
        .encode(),
    )
    missing_run = store.workspace / "records" / first.assessment.run_id
    missing_run.unlink()
    unresolved = audit_p3if_inquiry(store, inquiry_id)
    assert unresolved.status == "verified"
    assert unresolved.review_status == "unavailable"
    (intact,) = unresolved.assessments
    assert intact.assessment_id == another.assessment_id
    assert intact.citation_integrity == "no_citations"
    (candidate,) = unresolved.unresolved_assessments
    assert candidate.assessment_id == first.assessment_id
    assert candidate.reason == "run_unavailable"

    (store.workspace / "records" / another.assessment.run_id).unlink()
    unresolved_only = audit_p3if_inquiry(store, inquiry_id)
    assert unresolved_only.status == "verified"
    assert unresolved_only.review_status == "unavailable"
    assert not unresolved_only.assessments
    assert len(unresolved_only.unresolved_assessments) == 2


def test_inquiry_audit_reports_scope_gaps_and_untrusted_locators(tmp_path: Path) -> None:
    store = Store(tmp_path)
    before = import_p3if(store, _source([_STEADY]))
    after = import_p3if(store, _source([_STEADY, _relation("check")]))
    draft = retain_p3if_change(store, _request(before.import_id, after.import_id))
    spec = _audit_spec(store, draft)

    def create(key: str, **updates: object) -> str:
        identity, _ = create_inquiry(store, spec.model_copy(update={"key": key, **updates}))
        return identity

    valid = create("exact")
    report = audit_p3if_inquiry(store, valid)
    assert report.status == "verified"
    (binding,) = report.bindings
    assert binding.before is not None
    assert binding.before.anchor_id is None
    assert binding.before.document_selected
    assert binding.before.status == "verified"

    (after_anchor,) = draft.anchors
    widened_id, _ = make_anchor(store, after.document_id, after_anchor.start - 1, after_anchor.end)
    widened = create("widened-anchor", anchor_ids=(widened_id,))
    after_only = create("missing-before-document", document_ids=(after.document_id,))
    assert audit_p3if_inquiry(store, widened).status == "incomplete"
    assert audit_p3if_inquiry(store, after_only).status == "incomplete"
    unbound = create("ordinary-prose", rationale="P3IF added relationship documentation.")
    malformed = create("bad-id", rationale='P3IF added relationship "unterminated')
    malformed_number = create(
        "numeric-id",
        rationale=f"P3IF added relationship {'1' * 4301} · before import {before.import_id}.",
    )
    assert audit_p3if_inquiry(store, unbound).status == "unbound"
    assert audit_p3if_inquiry(store, malformed).status == "invalid"
    assert audit_p3if_inquiry(store, malformed_number).status == "invalid"
    forged = create("forged-op", rationale=spec.rationale.replace("P3IF added", "P3IF removed"))
    assert audit_p3if_inquiry(store, forged).status == "invalid"
    missing = create("missing-import", rationale=spec.rationale.replace(before.import_id, "0" * 64))
    assert audit_p3if_inquiry(store, missing).status == "unavailable"
    with pytest.raises(P3IFInquiryAuditMissingError):
        _ = audit_p3if_inquiry(store, after.import_id)

    source = store.workspace / "sources" / after.source_sha256
    _ = source.write_bytes(b"wrong source")
    assert audit_p3if_inquiry(store, valid).status == "invalid"
    source.unlink()
    assert audit_p3if_inquiry(store, valid).status == "unavailable"
