"""Machine-readable action commands exercise existing-workspace services."""

from pathlib import Path
from typing import Final

from typer.testing import CliRunner

from folio.action_inspection_models import ActionInspection
from folio.cli_actions import ActionOutcomeReceipt, ActionReceipt, ActionReviewReceipt, action_app
from tests.action_fixtures import action_fixture, outcome_spec, review_spec

RUNNER: Final = CliRunner()


def test_cli_action_lifecycle_retains_json_history_when_specs_are_supplied(tmp_path: Path) -> None:
    # Given: a real inquiry workspace and three attributable JSON request files.
    store, spec, evidence_id = action_fixture(tmp_path)
    spec_path = tmp_path / "action.json"
    _ = spec_path.write_text(spec.model_dump_json(), encoding="utf-8")
    # When: the public action commands publish and inspect one explicit lifecycle.
    proposed = RUNNER.invoke(
        action_app, ["propose", "--spec", str(spec_path), "--workspace", str(store.workspace)]
    )
    assert proposed.exit_code == 0, proposed.output
    action = ActionReceipt.model_validate_json(proposed.output)
    review_path = tmp_path / "review.json"
    _ = review_path.write_text(review_spec().model_dump_json(), encoding="utf-8")
    reviewed = RUNNER.invoke(
        action_app,
        [
            "review",
            action.action_id,
            "--spec",
            str(review_path),
            "--workspace",
            str(store.workspace),
        ],
    )
    assert reviewed.exit_code == 0, reviewed.output
    review = ActionReviewReceipt.model_validate_json(reviewed.output)
    outcome_path = tmp_path / "outcome.json"
    outcome = outcome_spec(action.action, evidence_id).model_copy(
        update={"review_ids": (review.review_id,)}
    )
    _ = outcome_path.write_text(outcome.model_dump_json(), encoding="utf-8")
    recorded = RUNNER.invoke(
        action_app,
        [
            "record-outcome",
            action.action_id,
            "--spec",
            str(outcome_path),
            "--workspace",
            str(store.workspace),
        ],
    )
    assert recorded.exit_code == 0, recorded.output
    receipt = ActionOutcomeReceipt.model_validate_json(recorded.output)
    inspected = RUNNER.invoke(
        action_app, ["inspect", action.action_id, "--workspace", str(store.workspace)]
    )
    # Then: every public response is typed JSON and inspection preserves exact history.
    assert inspected.exit_code == 0, inspected.output
    result = ActionInspection.model_validate_json(inspected.output)
    assert result.status == receipt.outcome.review_status_at_recording == "accepted"
    assert result.outcome_ids == (receipt.outcome_id,)


def test_cli_action_inspect_preserves_missing_workspace_when_invoked(tmp_path: Path) -> None:
    # Given: an absent workspace directory.
    missing = tmp_path / "missing"
    # When: the action command attempts read-only inspection.
    result = RUNNER.invoke(action_app, ["inspect", "f" * 64, "--workspace", str(missing)])
    # Then: missing state fails without implicitly creating a library.
    assert result.exit_code != 0
    assert not missing.exists()
