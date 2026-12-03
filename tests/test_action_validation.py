"""Pure reference validation rejects forged action graphs before publication."""

from datetime import timedelta
from pathlib import Path

import pytest

from folio.action_models import InquiryAction, InquiryActionOutcome, InquiryActionReview
from folio.action_validation import validate_action_references
from folio.contracts import record_id
from folio.records import load_records
from tests.action_fixtures import action_fixture, outcome_spec, review_spec


@pytest.mark.parametrize("field", ["inquiry_id", "context_ids"])
def test_action_rejects_missing_references_when_validated(tmp_path: Path, field: str) -> None:
    # Given: one required action reference cannot resolve.
    store, spec, _ = action_fixture(tmp_path)
    replacement = {"inquiry_id": "f" * 64, "context_ids": ("f" * 64,)}
    action = InquiryAction.model_validate(spec.model_dump() | {field: replacement[field]})
    # When: pure validation sees the actual saved records.
    errors = validate_action_references(action, load_records(store))
    # Then: an unavailable reference remains explicit.
    assert errors


def test_action_rejects_wrong_inquiry_kind_when_validated(tmp_path: Path) -> None:
    # Given: an existing context record is passed as the inquiry.
    store, spec, _ = action_fixture(tmp_path)
    action = InquiryAction.model_validate(spec.model_dump() | {"inquiry_id": spec.context_ids[0]})
    # When: the pure validator resolves the reference kind.
    errors = validate_action_references(action, load_records(store))
    # Then: existence alone cannot establish inquiry membership.
    assert errors


def test_review_rejects_predating_action_when_validated(tmp_path: Path) -> None:
    # Given: a review was purportedly authored before its action existed.
    store, spec, _ = action_fixture(tmp_path)
    action = InquiryAction.model_validate(spec.model_dump())
    review = InquiryActionReview.model_validate(
        review_spec().model_dump()
        | {"action_id": record_id(action), "reviewed_at": action.authored_at - timedelta(days=1)}
    )
    records = dict(load_records(store)) | {record_id(action): action}
    # When: the pure validator resolves the reviewed action.
    errors = validate_action_references(review, records)
    # Then: chronology is rejected before any write.
    assert errors


def test_outcome_rejects_forged_snapshot_when_validated(tmp_path: Path) -> None:
    # Given: no review was consulted but the outcome claims acceptance.
    store, spec, evidence_id = action_fixture(tmp_path)
    action = InquiryAction.model_validate(spec.model_dump())
    outcome = InquiryActionOutcome.model_validate(
        outcome_spec(action, evidence_id).model_dump()
        | {"action_id": record_id(action), "review_status_at_recording": "accepted"}
    )
    records = dict(load_records(store)) | {record_id(action): action}
    # When: a pure import validates the historical decision snapshot.
    errors = validate_action_references(outcome, records)
    # Then: approval cannot be fabricated through direct import.
    assert errors


def test_outcome_rejects_non_evidence_reference_when_validated(tmp_path: Path) -> None:
    # Given: a source anchor is passed where an Evidence record is required.
    store, spec, evidence_id = action_fixture(tmp_path)
    action = InquiryAction.model_validate(spec.model_dump())
    outcome = InquiryActionOutcome.model_validate(
        outcome_spec(action, evidence_id).model_dump()
        | {
            "evidence_ids": spec.context_ids,
            "action_id": record_id(action),
            "review_status_at_recording": "unreviewed",
        }
    )
    records = dict(load_records(store)) | {record_id(action): action}
    # When: evidence types are resolved.
    errors = validate_action_references(outcome, records)
    # Then: a bare source reference cannot masquerade as recorded evidence.
    assert errors
