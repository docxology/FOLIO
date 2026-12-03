"""Reports retain historical proof without claiming current denominators."""

from datetime import UTC, datetime

from folio.assessment import Assessment, Claim, Evidence, Observation, Policy, Run, Target
from folio.contracts import record_id
from folio.reporting import build_report
from tests.assessment_fixtures import context_records, indexed, make_context


def test_missing_position_is_unknown_instead_of_zero() -> None:
    # Given
    context = make_context()
    # When
    report = build_report(context_records(context))
    # Then
    missing = next(item for item in report.summaries if item.position_key == "b")
    assert (missing.not_assessed, missing.assessed_anchors, missing.position_coverage) == (
        1,
        0,
        None,
    )
    assert all(cell.quote == "claim" for cell in report.cells)


def test_document_revision_excludes_historical_assessment() -> None:
    # Given
    context = make_context()
    revised = context.document.model_copy(
        update={
            "source_sha256": "b" * 64,
            "revision_of": record_id(context.document),
        }
    )
    records = dict(context_records(context)) | dict(indexed(revised))
    # When
    report = build_report(records)
    # Then
    assert (report.current_assessments, report.historical_assessments) == (0, 1)
    assert all(item.assessed_anchors == 0 for item in report.summaries)


def test_frame_revision_excludes_historical_assessment() -> None:
    # Given
    context = make_context()
    revised = context.frame.model_copy(
        update={"version": 2, "revision_of": record_id(context.frame)}
    )
    # When
    report = build_report(dict(context_records(context)) | dict(indexed(revised)))
    # Then
    assert report.historical_assessments == 1
    assert report.cells[0].freshness == "stale"


def test_assessment_revision_preserves_old_cells() -> None:
    # Given
    context = make_context()
    revised = context.assessment.model_copy(
        update={
            "rationale": "reviewed interpretation",
            "revision_of": record_id(context.assessment),
        }
    )
    # When
    report = build_report(dict(context_records(context)) | dict(indexed(revised)))
    # Then
    assert (report.current_assessments, report.historical_assessments) == (1, 1)
    observed = next(item for item in report.summaries if item.position_key == "a")
    assert (observed.observed, observed.assessed_anchors, observed.historical_cells) == (1, 1, 1)


def test_competing_assessment_leaves_are_ambiguous() -> None:
    # Given
    context = make_context()
    first = context.assessment.model_copy(
        update={
            "rationale": "first revision",
            "revision_of": record_id(context.assessment),
        }
    )
    second = context.assessment.model_copy(
        update={
            "rationale": "second revision",
            "revision_of": record_id(context.assessment),
        }
    )
    # When
    report = build_report(dict(context_records(context)) | dict(indexed(first, second)))
    # Then
    assert (report.current_assessments, report.ambiguous_assessments) == (0, 2)
    assert all(item.assessed_anchors == 0 for item in report.summaries)


def test_parallel_conflicting_assessments_cannot_choose_truth() -> None:
    # Given
    context = make_context()
    rival = context.assessment.model_copy(
        update={
            "observations": (Observation(position_key="a", state="observed", stance="rejects"),)
        }
    )
    # When
    report = build_report(dict(context_records(context)) | dict(indexed(rival)))
    # Then
    assert (report.current_assessments, report.ambiguous_assessments) == (0, 2)


def test_parallel_equivalent_assessments_deduplicate_anchors() -> None:
    # Given
    context = make_context()
    run = context.run.model_copy(update={"created_at": datetime(2026, 1, 2, tzinfo=UTC)})
    repeated = context.assessment.model_copy(update={"run_id": record_id(run)})
    # When
    report = build_report(dict(context_records(context)) | dict(indexed(run, repeated)))
    # Then
    assert report.current_assessments == 2
    assert next(item for item in report.summaries if item.position_key == "a").assessed_anchors == 1


def test_transitive_evidence_document_revision_marks_assessment_stale() -> None:
    # Given
    context = make_context()
    claim = Claim(anchor_id=record_id(context.anchor), claim_type="empirical", speaker="author")
    evidence_document = context.document.model_copy(update={"source_sha256": "c" * 64})
    evidence = Evidence(
        claim_id=record_id(claim),
        document_id=record_id(evidence_document),
        locator="study table 1",
        dependency_clusters=("same_dataset",),
    )
    run = Run.model_validate(
        context.run.model_dump()
        | {
            "input_ids": (*context.run.input_ids, record_id(claim), record_id(evidence)),
        }
    )
    assessment = Assessment.model_validate(
        context.assessment.model_dump()
        | {
            "claim_id": record_id(claim),
            "run_id": record_id(run),
            "observations": (
                Observation(
                    position_key="a", state="observed", evidence_ids=(record_id(evidence),)
                ),
            ),
        }
    )
    revised = evidence_document.model_copy(
        update={
            "source_sha256": "d" * 64,
            "revision_of": record_id(evidence_document),
        }
    )
    records = dict(
        indexed(
            context.document,
            context.anchor,
            context.frame,
            claim,
            evidence_document,
            evidence,
            run,
            assessment,
            revised,
        )
    )
    # When
    report = build_report(records)
    # Then
    assert report.historical_assessments == 1
    assert report.cells[0].evidence[0].dependency_clusters == ("same_dataset",)


def test_overlapping_attention_share_is_unavailable() -> None:
    # Given
    context = make_context()
    policy = Policy(
        name="editorial",
        version=1,
        frame_id=record_id(context.frame),
        metric="attention_share",
        targets=(Target(position_key="a", value=1.0),),
        authority="editor",
        rationale="focus",
    )
    # When
    report = build_report(dict(context_records(context)) | dict(indexed(policy)))
    # Then
    assert report.policies[0].available is False
    assert report.policies[0].targets[0].actual is None


def test_unknown_exclusion_never_silently_ignored() -> None:
    # Given
    context = make_context()
    policy = Policy(
        name="editorial",
        version=1,
        frame_id=record_id(context.frame),
        exclusions=("low_quality",),
        targets=(Target(position_key="a", value=0.5),),
        authority="editor",
        rationale="focus",
    )
    # When
    result = build_report(dict(context_records(context)) | dict(indexed(policy))).policies[0]
    # Then
    assert (result.available, result.applied_exclusions, result.targets[0].actual) == (
        False,
        (),
        None,
    )


def test_partition_share_has_explicit_editorial_deviation() -> None:
    # Given
    context = make_context(exclusive=True)
    assessment = context.assessment.model_copy(
        update={
            "observations": (
                *context.assessment.observations,
                Observation(position_key="b", state="not_observed"),
            )
        }
    )
    policy = Policy(
        name="editorial",
        version=1,
        frame_id=record_id(context.frame),
        metric="attention_share",
        targets=(Target(position_key="a", value=0.5), Target(position_key="b", value=0.5)),
        authority="editor",
        rationale="equal attention",
    )
    records = indexed(
        context.document, context.anchor, context.frame, context.run, assessment, policy
    )
    # When
    result = build_report(records).policies[0]
    # Then
    assert result.available is True
    assert result.interpretation == "editorial_intention"
    assert [(item.actual, item.deviation) for item in result.targets] == [(1.0, 0.5), (0.0, -0.5)]
