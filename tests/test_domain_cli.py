"""Real command surfaces retain inquiry and operation meaning in JSON output."""

from pathlib import Path

import pytest

from folio.cli_inquiry import InquiryReceipt
from folio.cli_operations import OperationReviewReceipt
from folio.composition import Configuration, Option, Selection
from folio.configuration_diff import ConfigurationComparison
from folio.contracts import canonical_bytes, record_id
from folio.inquiry import create_inquiry
from folio.inquiry_report_models import InquiryInspection
from folio.operation_models import (
    DerivationAction,
    FrameOperationReceipt,
    OperationInspection,
    OperationReviewSpec,
    RelationProposal,
    RelationSpec,
)
from folio.operations import derive_frames, review_operation
from folio.storage import Store
from tests.domain_fixtures import AUTHORED_AT, derivation_fixture, frame, inquiry_fixture
from tests.test_cli import run_cli


def test_inquiry_create_when_spec_is_valid_returns_exact_membership(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    path = tmp_path / "inquiry.json"
    _ = path.write_bytes(canonical_bytes(spec))
    # When
    result = run_cli("inquiry", "create", "--spec", str(path), "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    receipt = InquiryReceipt.model_validate_json(result.stdout)
    assert receipt.inquiry.anchor_ids == spec.anchor_ids
    assert receipt.inquiry_id == record_id(receipt.inquiry)


def test_inquiry_inspect_when_membership_is_saved_reports_empty_cells(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    identity, _ = create_inquiry(store, spec)
    # When
    result = run_cli("inquiry", "inspect", identity, "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    inspection = InquiryInspection.model_validate_json(result.stdout)
    assert inspection.documents[0].text == "first second"
    assert {cell.status for cell in inspection.cells} == {"no_assessment"}


def test_inquiry_inspect_when_workspace_missing_creates_nothing(tmp_path: Path) -> None:
    # Given
    missing = tmp_path / "missing"
    # When
    result = run_cli("inquiry", "inspect", "f" * 64, "--workspace", str(missing))
    # Then
    assert result.exit_code == 1
    assert not missing.exists()


@pytest.mark.parametrize("action", ["merge", "split", "transform"])
def test_frame_derive_when_spec_is_valid_retains_exact_outputs(
    tmp_path: Path,
    action: DerivationAction,
) -> None:
    # Given
    store, spec = derivation_fixture(tmp_path, action)
    path = tmp_path / "derivation.json"
    _ = path.write_bytes(canonical_bytes(spec))
    # When
    result = run_cli("frame", "derive", "--spec", str(path), "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    receipt = FrameOperationReceipt.model_validate_json(result.stdout)
    assert receipt.operation.action == action
    assert receipt.output_frames == spec.output_frames
    assert receipt.operation.position_mappings == spec.position_mappings


def test_frame_relate_when_spec_is_valid_preserves_proposal(tmp_path: Path) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    item = frame()
    identity = store.put_record(item)
    spec = RelationSpec(
        input_frame_ids=(identity,),
        relation=RelationProposal(
            kind="blakean_contrary",
            endpoints=tuple(Option(frame_id=identity, position_key=key) for key in ("a", "b")),
            scope="sample",
            rationale="productive tension",
        ),
        proposer="reader",
        rationale="compare alternatives",
        authored_at=AUTHORED_AT,
    )
    path = tmp_path / "relation.json"
    _ = path.write_bytes(canonical_bytes(spec))
    # When
    result = run_cli("frame", "relate", "--spec", str(path), "--workspace", str(store.workspace))
    # Then
    assert result.exit_code == 0, result.exception
    receipt = FrameOperationReceipt.model_validate_json(result.stdout)
    assert receipt.operation.relation == spec.relation
    assert store.get_record(identity, type(item)) == item


def test_frame_review_when_existing_decision_differs_retains_both(tmp_path: Path) -> None:
    # Given
    store, spec = derivation_fixture(tmp_path, "merge")
    operation = derive_frames(store, spec)
    accepted = OperationReviewSpec(
        decision="accepted",
        reviewer="first",
        rationale="reviewed",
        reviewed_at=AUTHORED_AT,
    )
    accepted_id, _ = review_operation(store, operation.operation_id, accepted)
    rejected = OperationReviewSpec(
        decision="rejected",
        reviewer="second",
        rationale="disputed",
        reviewed_at=AUTHORED_AT,
    )
    path = tmp_path / "review.json"
    _ = path.write_bytes(canonical_bytes(rejected))
    # When
    result = run_cli(
        "frame",
        "review",
        operation.operation_id,
        "--spec",
        str(path),
        "--workspace",
        str(store.workspace),
    )
    # Then
    assert result.exit_code == 0, result.exception
    receipt = OperationReviewReceipt.model_validate_json(result.stdout)
    assert receipt.review.decision == "rejected"
    assert receipt.review.operation_id == operation.operation_id
    assert store.get_record(accepted_id, type(receipt.review)).decision == "accepted"


def test_frame_inspect_when_independent_reviews_disagree_shows_conflict(tmp_path: Path) -> None:
    # Given
    store, spec = derivation_fixture(tmp_path, "transform")
    operation = derive_frames(store, spec)
    for decision in ("accepted", "rejected"):
        review = OperationReviewSpec.model_validate(
            {
                "decision": decision,
                "reviewer": decision,
                "rationale": "reviewed",
                "reviewed_at": AUTHORED_AT,
            }
        )
        _ = review_operation(store, operation.operation_id, review)
    # When
    result = run_cli(
        "frame", "inspect", operation.operation_id, "--workspace", str(store.workspace)
    )
    # Then
    assert result.exit_code == 0, result.exception
    inspection = OperationInspection.model_validate_json(result.stdout)
    assert inspection.status == "conflicting"
    assert {review.decision for review in inspection.reviews} == {"accepted", "rejected"}


def test_configuration_compare_when_attempt_is_invalid_retains_validity_and_delta(
    tmp_path: Path,
) -> None:
    # Given
    store = Store(tmp_path / "workspace")
    identity = store.put_record(frame())
    left = Configuration(
        name="original",
        selections=(Selection(frame_id=identity, position_keys=("a",)),),
        rationale="initial choice",
    )
    right = Configuration(
        name="attempt",
        selections=(Selection(frame_id=identity, position_keys=("missing",)),),
        rationale="attempted choice",
    )
    left_id, right_id = store.put_record(left), store.put_record(right)
    # When
    result = run_cli(
        "configuration", "compare", left_id, right_id, "--workspace", str(store.workspace)
    )
    # Then
    assert result.exit_code == 0, result.exception
    comparison = ConfigurationComparison.model_validate_json(result.stdout)
    assert comparison.left_result.valid is True
    assert comparison.right_result.valid is False
    assert comparison.added_options == (Option(frame_id=identity, position_key="missing"),)
