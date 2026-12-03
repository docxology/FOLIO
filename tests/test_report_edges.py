"""Dependency branches, evidence scope, and denominator boundary regressions."""

from folio.assessment import Claim, Evidence, Observation
from folio.assessment_refs import validate_references
from folio.contracts import record_id
from folio.reporting import build_report
from tests.assessment_fixtures import context_records, indexed, make_context


def test_undetermined_observations_do_not_inflate_coverage() -> None:
    # Given
    context = make_context()
    other_anchor = context.anchor.model_copy(update={"start": 5, "end": 10, "prefix": "claim"})
    other_run = context.run.model_copy(
        update={
            "input_ids": (record_id(other_anchor), record_id(context.frame)),
        }
    )
    undetermined = context.assessment.model_copy(
        update={
            "anchor_id": record_id(other_anchor),
            "run_id": record_id(other_run),
            "applicability": "undetermined",
        }
    )
    known_absent = context.assessment.model_copy(
        update={
            "observations": (Observation(position_key="a", state="not_observed"),),
        }
    )
    records = indexed(
        context.document,
        context.anchor,
        context.frame,
        context.run,
        known_absent,
        other_anchor,
        other_run,
        undetermined,
    )
    # When
    summary = next(item for item in build_report(records).summaries if item.position_key == "a")
    # Then
    assert (summary.assessed_anchors, summary.position_coverage) == (1, 0.0)


def test_document_competing_leaves_make_leaf_assessment_ambiguous() -> None:
    # Given
    context = make_context()
    first = context.document.model_copy(
        update={
            "source_sha256": "b" * 64,
            "revision_of": record_id(context.document),
        }
    )
    second = context.document.model_copy(
        update={
            "source_sha256": "c" * 64,
            "revision_of": record_id(context.document),
        }
    )
    anchor = context.anchor.model_copy(update={"document_id": record_id(first)})
    run = context.run.model_copy(
        update={"input_ids": (record_id(anchor), record_id(context.frame))}
    )
    assessment = context.assessment.model_copy(
        update={
            "anchor_id": record_id(anchor),
            "run_id": record_id(run),
        }
    )
    records = indexed(context.document, first, second, anchor, context.frame, run, assessment)
    # When
    report = build_report(records)
    # Then
    assert (report.current_assessments, report.ambiguous_assessments) == (0, 1)


def test_evidence_anchor_must_match_explicit_document() -> None:
    # Given
    context = make_context()
    other = context.document.model_copy(update={"source_sha256": "c" * 64})
    claim = Claim(anchor_id=record_id(context.anchor), claim_type="empirical", speaker="author")
    evidence = Evidence(
        claim_id=record_id(claim),
        document_id=record_id(other),
        anchor_id=record_id(context.anchor),
        locator="passage",
    )
    records = dict(context_records(context)) | dict(indexed(other, claim, evidence))
    # When
    failures = validate_references(evidence, records)
    # Then
    assert "evidence anchor belongs to a different document" in failures


def test_evidence_for_other_claim_cannot_support_this_assessment() -> None:
    # Given
    context = make_context()
    claim = Claim(anchor_id=record_id(context.anchor), claim_type="empirical", speaker="author")
    other = claim.model_copy(update={"speaker": "quoted speaker"})
    evidence = Evidence(claim_id=record_id(other), locator="source")
    run = context.run.model_copy(
        update={
            "input_ids": (*context.run.input_ids, record_id(claim), record_id(evidence)),
        }
    )
    assessment = context.assessment.model_copy(
        update={
            "claim_id": record_id(claim),
            "run_id": record_id(run),
            "observations": (
                Observation(
                    position_key="a", state="observed", evidence_ids=(record_id(evidence),)
                ),
            ),
        }
    )
    records = dict(context_records(context)) | dict(
        indexed(claim, other, evidence, run, assessment)
    )
    # When
    failures = validate_references(assessment, records)
    # Then
    assert "assessment evidence refers to a different claim" in failures
