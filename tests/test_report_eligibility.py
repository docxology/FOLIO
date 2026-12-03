"""Raw citations with failed exact-source integrity never become current metrics."""

from pathlib import Path

import pytest

from folio.assessment import Assessment, Observation, Policy, Review, Run, Target
from folio.contracts import record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject
from folio.inquiry_report import inspect_inquiry
from folio.report_eligibility import EligibilityState, RecordEligibility
from folio.reporting import build_report
from folio.source_models import Anchor, Document
from tests.assessment_fixtures import context_records, indexed, make_context
from tests.domain_fixtures import AUTHORED_AT, inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment


def test_inquiry_when_retained_quote_mismatches_excludes_current_metrics(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    anchor = store.get_record(spec.anchor_ids[0], Anchor)
    forged = anchor.model_copy(update={"exact": "WRONG"})
    anchor_id = store.put_record(forged)
    run = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(anchor_id, spec.frame_ids[0]),
    )
    run_id = store.put_record(run)
    assessment = Assessment(
        anchor_id=anchor_id,
        frame_id=spec.frame_ids[0],
        run_id=run_id,
        rubric_version="1",
        applicability="applicable",
        observations=(Observation(position_key="a", state="observed"),),
    )
    _ = store.put_record(assessment)
    _ = store.put_record(
        Policy(
            name="editorial",
            version=1,
            frame_id=spec.frame_ids[0],
            targets=(Target(position_key="a", value=1.0),),
            authority="reader",
            rationale="focus",
        )
    )
    inquiry = InquiryObject.model_validate(spec.model_dump() | {"anchor_ids": (anchor_id,)})
    inquiry_id = store.put_record(inquiry)
    # When
    result = inspect_inquiry(store, inquiry_id)
    # Then
    assert result.anchors[0].available is False
    assert result.report.current_assessments == 0
    first = result.report.summaries[0]
    assert (
        first.observed,
        first.current_anchors,
        first.assessed_anchors,
        first.position_coverage,
    ) == (0, 0, 0, None)
    assert result.report.policies[0].targets[0].actual is None
    assert result.cells[0].status == "mismatch"
    assert result.cells[0].assessments[0].quote == "WRONG"
    assert result.cells[0].assessments[0].citation_eligibility == "mismatch"
    assert next(
        entry for entry in result.records if entry.id == record_id(assessment)
    ).eligibility == RecordEligibility(
        state="mismatch", reasons=result.cells[0].assessments[0].citation_reasons
    )


@pytest.mark.parametrize("state", ["unavailable", "mismatch"])
def test_report_when_citation_ineligible_preserves_raw_cell_without_metrics(
    state: EligibilityState,
) -> None:
    # Given
    context = make_context()
    eligibility = {
        record_id(context.assessment): RecordEligibility(state=state, reasons=("citation failed",))
    }
    # When
    report = build_report(context_records(context), eligibility=eligibility)
    # Then
    assert report.cells[0].state == "observed"
    assert report.cells[0].freshness == "current"
    assert report.cells[0].citation_eligibility == state
    assert report.current_assessments == 0
    assert all(
        (item.observed, item.current_anchors, item.position_coverage) == (0, 0, None)
        for item in report.summaries
    )


def test_report_when_eligibility_map_omits_assessment_fails_closed() -> None:
    # Given
    context = make_context()
    # When
    report = build_report(context_records(context), eligibility={})
    # Then
    assert report.cells[0].citation_eligibility == "unavailable"
    assert report.current_assessments == 0
    assert report.summaries[0].position_coverage is None


def test_ineligible_review_does_not_exclude_an_eligible_parallel_assessment() -> None:
    context = make_context()
    rejected = context.assessment.model_copy(
        update={
            "review": Review(status="rejected", reviewer="reader", reviewed_at=AUTHORED_AT),
        }
    )
    policy = Policy(
        name="editorial",
        version=1,
        frame_id=record_id(context.frame),
        exclusions=("review:rejected",),
        targets=(Target(position_key="a", value=1.0),),
        authority="reader",
        rationale="consider retained non-rejected assessments",
    )
    eligibility = {
        record_id(context.assessment): RecordEligibility(state="verified"),
        record_id(rejected): RecordEligibility(state="unavailable", reasons=("missing source",)),
    }
    records = dict(context_records(context)) | dict(indexed(rejected, policy))
    report = build_report(records, eligibility=eligibility)
    (result,) = report.policies
    assert result.available
    assert result.excluded_anchors == ()
    assert result.targets[0].actual == 1.0


def test_inquiry_when_source_missing_excludes_retained_judgment_as_unavailable(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _ = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    identity, _ = create_inquiry(store, spec)
    anchor = store.get_record(spec.anchor_ids[0], Anchor)
    document = store.get_record(anchor.document_id, Document)
    _ = (store.workspace / "sources" / document.source_sha256).rename(tmp_path / "original-source")
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert result.cells[0].status == "unavailable"
    assert result.cells[0].assessments[0].citation_eligibility == "unavailable"
    assert result.report.current_assessments == 0
    assert all(item.assessed_anchors == 0 for item in result.report.summaries)
