"""Action trust boundaries retain attribution, finite input, and missing approval."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.action_models import ActionOutcomeSpec, ActionReviewSpec, ActionSpec, InquiryAction
from tests.action_fixtures import action_fixture, outcome_spec, review_spec
from tests.domain_fixtures import AUTHORED_AT


@pytest.mark.parametrize("field", ["key", "author", "rationale", "proposed_observation"])
def test_action_rejects_whitespace_when_parsed(tmp_path: Path, field: str) -> None:
    # Given: an otherwise valid proposal has an empty substantive field.
    _, spec, _ = action_fixture(tmp_path)
    # When / Then: the input boundary rejects whitespace without silently normalizing it.
    with pytest.raises(ValidationError):
        _ = ActionSpec.model_validate(spec.model_dump() | {field: " \t"})


def test_action_rejects_duplicate_qualified_alternatives_when_parsed(tmp_path: Path) -> None:
    # Given: two predictions refer to the same exact frame-qualified option.
    _, spec, _ = action_fixture(tmp_path)
    # When / Then: repeated alternatives cannot manufacture a distinction.
    with pytest.raises(ValidationError):
        _ = ActionSpec.model_validate(
            spec.model_dump() | {"alternatives": (spec.alternatives[0], spec.alternatives[0])}
        )


def test_action_requires_aware_authorship_when_parsed(tmp_path: Path) -> None:
    # Given: a timestamp has no timezone.
    _, spec, _ = action_fixture(tmp_path)
    # When / Then: ambiguous local time cannot enter retained action provenance.
    with pytest.raises(ValidationError):
        _ = ActionSpec.model_validate(
            spec.model_dump() | {"authored_at": AUTHORED_AT.replace(tzinfo=None)}
        )


@pytest.mark.parametrize("field", ["assumptions", "limitations", "falsification_conditions"])
def test_action_rejects_empty_notes_when_parsed(tmp_path: Path, field: str) -> None:
    # Given: a supplied condition or note is empty.
    _, spec, _ = action_fixture(tmp_path)
    # When / Then: empty conditions cannot satisfy accountable proposal requirements.
    with pytest.raises(ValidationError):
        _ = ActionSpec.model_validate(spec.model_dump() | {field: (" ",)})


def test_review_and_outcome_reject_naive_timestamps_when_parsed(tmp_path: Path) -> None:
    # Given: review and outcome specifications use otherwise valid provenance.
    _, spec, evidence_id = action_fixture(tmp_path)
    action = InquiryAction.model_validate(spec.model_dump())
    outcome = outcome_spec(action, evidence_id)
    # When / Then: both decision and outcome timestamps require a timezone.
    with pytest.raises(ValidationError):
        _ = ActionReviewSpec.model_validate(
            review_spec().model_dump() | {"reviewed_at": AUTHORED_AT.replace(tzinfo=None)}
        )
    with pytest.raises(ValidationError):
        _ = ActionOutcomeSpec.model_validate(
            outcome.model_dump() | {"recorded_at": AUTHORED_AT.replace(tzinfo=None)}
        )
