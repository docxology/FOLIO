"""Assessment contracts reject fabricated missingness and provenance."""

import pytest
from pydantic import ValidationError

from folio.assessment import Evidence, Observation, Parameter, Review, Run
from folio.assessment_refs import validate_references
from folio.contracts import record_id
from tests.assessment_fixtures import context_records, indexed, make_context


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), float("inf")])
def test_confidence_rejects_nonprobabilities(confidence: float) -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = Observation(position_key="a", state="observed", assessor_confidence=confidence)


@pytest.mark.parametrize("state", ["not_assessed", "abstained", "not_applicable"])
def test_missing_states_reject_observed_judgments(state: str) -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = Observation.model_validate({"position_key": "a", "state": state, "stance": "endorses"})


@pytest.mark.parametrize("status", ["approved", "rejected", "changes_requested"])
def test_review_requires_attribution_and_time(status: str) -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = Review.model_validate({"status": status})


def test_run_rejects_naive_timestamp() -> None:
    # Given
    run = make_context().run
    # When / Then
    with pytest.raises(ValidationError):
        _ = Run.model_validate(
            run.model_dump() | {"created_at": run.created_at.replace(tzinfo=None)}
        )


def test_run_parameters_are_immutable_and_identity_bearing() -> None:
    # Given
    run = make_context().run
    changed = Run.model_validate(
        run.model_dump() | {"parameters": (Parameter(key="seed", value=1),)}
    )
    # When / Then
    assert record_id(run) != record_id(changed)
    with pytest.raises(ValidationError):
        changed.parameters[0].value = 2


def test_valid_assessment_references_resolve_exact_inputs() -> None:
    # Given
    context = make_context()
    # When
    failures = validate_references(context.assessment, context_records(context))
    # Then
    assert failures == ()


def test_run_rejects_extra_unassessed_input() -> None:
    # Given
    context = make_context()
    run = Run.model_validate(
        context.run.model_dump()
        | {
            "input_ids": (*context.run.input_ids, record_id(context.document)),
        }
    )
    assessment = context.assessment.model_copy(update={"run_id": record_id(run)})
    records = dict(context_records(context)) | dict(indexed(run, assessment))
    # When
    failures = validate_references(assessment, records)
    # Then
    assert any("exact assessment input" in failure for failure in failures)


def test_wrong_reference_kind_does_not_pass_as_existence() -> None:
    # Given
    context = make_context()
    assessment = context.assessment.model_copy(update={"frame_id": record_id(context.anchor)})
    # When
    failures = validate_references(assessment, context_records(context))
    # Then
    assert any("assessment frame" in failure for failure in failures)


def test_verified_evidence_requires_available_material() -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = Evidence(claim_id="a" * 64, locator="unavailable source", verification="verified")
