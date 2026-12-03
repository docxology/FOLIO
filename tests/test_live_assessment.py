import fcntl
from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.assessment import Assessment, Evidence, Run
from folio.assessment_refs import assessment_inputs
from folio.bundle_files import directory_handle
from folio.contracts import FolioError, Hash, Record
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.live_assessment import (
    LiveAssessmentCitation,
    LiveAssessmentClaim,
    LiveAssessmentConflictError,
    LiveAssessmentObservation,
    LiveAssessmentReview,
    LiveAssessmentRevision,
    LiveAssessmentSpec,
    create_live_assessment,
    review_live_assessment,
    revise_live_assessment,
)
from folio.live_authoring import create_live_document
from folio.records import load_records, put_record, verify_workspace
from folio.source import make_anchor, resolve_anchor
from folio.source_models import Anchor
from folio.storage import Store
from tests.domain_fixtures import inquiry_fixture

_QUOTE = "📄 e\u0301\r\n"


def _workspace(path: Path) -> tuple[Store, LiveAssessmentSpec, Hash]:
    store, initial = inquiry_fixture(path)
    document = create_live_document(store, (_QUOTE + "following").encode(), "txt")
    citation, _ = make_anchor(store, document.document_id, 0, len(_QUOTE))
    inquiry_id, _ = create_inquiry(
        store,
        initial.model_copy(
            update={
                "document_ids": (*initial.document_ids, document.document_id),
                "anchor_ids": (*initial.anchor_ids, citation),
            }
        ),
    )
    return (
        store,
        LiveAssessmentSpec(
            inquiry_id=inquiry_id,
            anchor_id=initial.anchor_ids[0],
            frame_id=initial.frame_ids[0],
            assessor="Research operator",
            rationale="The selected source preserves the exact citation.",
            applicability="applicable",
            observations=(
                LiveAssessmentObservation(
                    position_key="a",
                    state="observed",
                    stance="endorses",
                    engagement="substantive",
                    citations=(LiveAssessmentCitation(anchor_id=citation, relation="support"),),
                ),
                LiveAssessmentObservation(
                    position_key="b", state="abstained", expressed_uncertainty="Outside scope"
                ),
            ),
            claim=LiveAssessmentClaim(speaker="Source author", claim_type="definitional"),
        ),
        document.document.text_sha256,
    )


def _decision(spec: LiveAssessmentSpec, identity: Hash) -> LiveAssessmentReview:
    return LiveAssessmentReview(
        inquiry_id=spec.inquiry_id,
        assessment_id=identity,
        reviewer="Review operator",
        status="changes_requested",
        note="Check the second position with additional evidence.",
    )


def test_review_keeps_exact_citations_and_original_immutable(tmp_path: Path) -> None:
    store, spec, _ = _workspace(tmp_path)
    body = spec.model_dump_json().encode()
    first = create_live_assessment(store, body)
    original_records = tuple(store.iter_record_bytes())
    assert create_live_assessment(store, body) == first
    assert tuple(store.iter_record_bytes()) == original_records
    assert first.assessment.review.status == "unreviewed"
    assert first.assessment.observations[1].state == "abstained"
    run = store.get_record(first.assessment.run_id, Run)
    assert run.assessor == spec.assessor
    assert set(run.input_ids) == assessment_inputs(first.assessment)
    assert any(
        item.key == "inquiry_id" and item.value == spec.inquiry_id for item in run.parameters
    )
    evidence = store.get_record(first.assessment.observations[0].evidence_ids[0], Evidence)
    assert evidence.anchor_id == spec.observations[0].citations[0].anchor_id
    assert evidence.verification == "verified"
    assert evidence.anchor_id is not None
    assert resolve_anchor(store, evidence.anchor_id) == _QUOTE

    decision = _decision(spec, first.assessment_id)
    decision_body = decision.model_dump_json().encode()
    with directory_handle(store.workspace / "records") as directory:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(FolioError, match="already being published"):
            _ = review_live_assessment(store, decision_body)
        with pytest.raises(FolioError, match="already being published"):
            _ = put_record(first.assessment, store)
    reviewed = review_live_assessment(store, decision_body)
    final_records = tuple(store.iter_record_bytes())
    assert review_live_assessment(store, decision_body) == reviewed
    assert len(final_records) == len(original_records) + 1
    assert reviewed.assessment_id != first.assessment_id
    assert reviewed.assessment.revision_of == first.assessment_id
    assert reviewed.assessment.review.status == "changes_requested"
    assert reviewed.assessment.review.reviewer == decision.reviewer
    assert reviewed.assessment.review.reviewed_at is not None
    assert reviewed.assessment.model_dump(exclude={"review", "revision_of"}) == (
        first.assessment.model_dump(exclude={"review", "revision_of"})
    )
    assert store.get_record(first.assessment_id, Assessment) == first.assessment
    with pytest.raises(FolioError, match="no longer the current"):
        _ = review_live_assessment(
            store, decision.model_copy(update={"status": "approved"}).model_dump_json().encode()
        )
    assert tuple(store.iter_record_bytes()) == final_records
    assert verify_workspace(store) == ()


def test_assessment_and_review_refuse_ineligible_citations_without_writes(tmp_path: Path) -> None:
    store, spec, cited_text = _workspace(tmp_path)
    anchor = store.get_record(spec.observations[0].citations[0].anchor_id, Anchor)
    outside, _ = make_anchor(store, anchor.document_id, anchor.end, anchor.end + 1)
    valid = spec.observations[0]
    original = tuple(store.iter_record_bytes())
    for citations, error, match in (
        ((), ValidationError, "at least one exact citation"),
        ((LiveAssessmentCitation(anchor_id=outside, relation="support"),), FolioError, "selected"),
    ):
        bad = spec.model_copy(
            update={"observations": (valid.model_copy(update={"citations": citations}),)}
        )
        with pytest.raises(error, match=match):
            _ = create_live_assessment(store, bad.model_dump_json().encode())
        assert tuple(store.iter_record_bytes()) == original

    first = create_live_assessment(store, spec.model_dump_json().encode())
    before_review = tuple(store.iter_record_bytes())
    _ = (store.workspace / "texts" / cited_text).write_bytes(b"altered text")
    with pytest.raises(FolioError, match="SHA-256"):
        _ = review_live_assessment(
            store, _decision(spec, first.assessment_id).model_dump_json().encode()
        )
    assert tuple(store.iter_record_bytes()) == before_review


def test_assessment_retry_reuses_run_after_partial_append(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, spec, _ = _workspace(tmp_path)
    original_put = Store.put_record

    def fail_final_write(instance: Store, record: Record) -> Hash:
        if isinstance(record, Assessment):
            message = "simulated append failure"
            raise OSError(message)
        return original_put(instance, record)

    body = spec.model_dump_json().encode()
    with monkeypatch.context() as isolated:
        isolated.setattr(Store, "put_record", fail_final_write)
        with pytest.raises(OSError, match="simulated append failure"):
            _ = create_live_assessment(store, body)
    before_retry = load_records(store)
    assert not any(isinstance(item, Assessment) for item in before_retry.values())
    (run_id,) = tuple(identity for identity, item in before_retry.items() if isinstance(item, Run))
    retained = create_live_assessment(store, body)
    assert retained.assessment.run_id == run_id
    assert set(load_records(store)) - set(before_retry) == {retained.assessment_id}
    assert verify_workspace(store) == ()


def _next_inquiry(store: Store, identity: Hash, citation: Hash) -> Hash:
    original = store.get_record(identity, InquiryObject)
    spec = InquirySpec.model_validate(original.model_dump(exclude={"kind"})).model_copy(
        update={
            "version": 2,
            "revision_of": identity,
            "anchor_ids": (*original.anchor_ids, citation),
        }
    )
    return create_inquiry(store, spec)[0]


def test_revise_and_rereview_keeps_history_and_new_exact_citation(tmp_path: Path) -> None:
    store, spec, _ = _workspace(tmp_path)
    draft = create_live_assessment(store, spec.model_dump_json().encode())
    requested = review_live_assessment(
        store, _decision(spec, draft.assessment_id).model_dump_json().encode()
    )
    retained = store.get_record(spec.observations[0].citations[0].anchor_id, Anchor)
    citation, _ = make_anchor(store, retained.document_id, retained.end, retained.end + 9)
    inquiry_id = _next_inquiry(store, spec.inquiry_id, citation)
    revision = LiveAssessmentRevision.model_validate(
        {
            **spec.model_dump(),
            "inquiry_id": inquiry_id,
            "assessment_id": requested.assessment_id,
            "rationale": "A second exact quotation supports the previously abstained position.",
            "observations": (
                spec.observations[0],
                LiveAssessmentObservation(
                    position_key="b",
                    state="observed",
                    citations=(LiveAssessmentCitation(anchor_id=citation, relation="support"),),
                ),
            ),
        }
    )
    before = tuple(store.iter_record_bytes())
    with pytest.raises(FolioError, match="selected"):
        _ = revise_live_assessment(
            store,
            revision.model_copy(update={"inquiry_id": spec.inquiry_id}).model_dump_json().encode(),
        )
    assert tuple(store.iter_record_bytes()) == before

    body = revision.model_dump_json().encode()
    revised = revise_live_assessment(store, body)
    assert revised.assessment.revision_of == requested.assessment_id
    assert revised.assessment.review.status == "unreviewed"
    assert revised.assessment.run_id != requested.assessment.run_id
    evidence = store.get_record(revised.assessment.observations[1].evidence_ids[0], Evidence)
    assert evidence.anchor_id == citation
    assert resolve_anchor(store, citation) == "following"
    run = store.get_record(revised.assessment.run_id, Run)
    assert {item.key: item.value for item in run.parameters}["inquiry_id"] == inquiry_id
    assert frozenset(run.input_ids) == assessment_inputs(revised.assessment)
    unchanged = tuple(store.iter_record_bytes())
    assert revise_live_assessment(store, body) == revised
    with pytest.raises(LiveAssessmentConflictError, match="current revisable head"):
        _ = revise_live_assessment(
            store,
            revision.model_copy(update={"rationale": "Different rationale"})
            .model_dump_json()
            .encode(),
        )
    assert tuple(store.iter_record_bytes()) == unchanged

    decision = _decision(revision, revised.assessment_id).model_copy(update={"status": "approved"})
    reviewed = review_live_assessment(store, decision.model_dump_json().encode())
    assert reviewed.assessment.revision_of == revised.assessment_id
    assert reviewed.assessment.review.status == "approved"
    assert reviewed.assessment.observations == revised.assessment.observations
    assert store.get_record(draft.assessment_id, Assessment) == draft.assessment
    assert store.get_record(requested.assessment_id, Assessment) == requested.assessment
    assert revise_live_assessment(store, body) == revised
    assert inspect_inquiry(store, inquiry_id).report.current_assessments == 1
    assert inspect_inquiry(store, inquiry_id).report.historical_assessments == 3
    assert verify_workspace(store) == ()


def test_assessment_revision_rejects_unreviewed_and_wrong_inquiry_or_pair(tmp_path: Path) -> None:
    store, spec, _ = _workspace(tmp_path)
    draft = create_live_assessment(store, spec.model_dump_json().encode())
    request = LiveAssessmentRevision.model_validate(
        {**spec.model_dump(), "assessment_id": draft.assessment_id}
    )
    original = tuple(store.iter_record_bytes())
    with pytest.raises(FolioError, match="changes requested"):
        _ = revise_live_assessment(store, request.model_dump_json().encode())
    assert tuple(store.iter_record_bytes()) == original

    requested = review_live_assessment(
        store, _decision(spec, draft.assessment_id).model_dump_json().encode()
    )
    inquiry = store.get_record(spec.inquiry_id, InquiryObject)
    unrelated = InquirySpec.model_validate(inquiry.model_dump(exclude={"kind"})).model_copy(
        update={"key": "unrelated"}
    )
    unrelated_id, _ = create_inquiry(store, unrelated)
    request = request.model_copy(update={"assessment_id": requested.assessment_id})
    original = tuple(store.iter_record_bytes())
    for updates, message in (
        ({"inquiry_id": unrelated_id}, "inquiry lineage"),
        ({"anchor_id": inquiry.anchor_ids[-1]}, "retain its exact target"),
    ):
        with pytest.raises(FolioError, match=message):
            _ = revise_live_assessment(
                store, request.model_copy(update=updates).model_dump_json().encode()
            )
    assert tuple(store.iter_record_bytes()) == original
