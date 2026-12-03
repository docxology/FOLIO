"""Author, review, and inspect accountable inquiry actions as JSON."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.action_inspection import inspect_action
from folio.action_models import (
    ActionOutcomeSpec,
    ActionReviewSpec,
    ActionSpec,
    InquiryAction,
    InquiryActionOutcome,
    InquiryActionReview,
)
from folio.actions import propose_action, record_action_outcome, review_action
from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.contracts import Hash, Record

action_app: Final = typer.Typer(
    no_args_is_help=True, help="Propose inquiry actions and retain review and outcome history."
)


class ActionReceipt(Record):
    """An append-only action publication with its exact content identity."""

    action_id: Hash
    action: InquiryAction


class ActionReviewReceipt(Record):
    """One separately retained attributable review decision."""

    review_id: Hash
    review: InquiryActionReview


class ActionOutcomeReceipt(Record):
    """A recorded outcome and its historical review snapshot."""

    outcome_id: Hash
    outcome: InquiryActionOutcome


@action_app.command("propose")
def propose_command(
    spec: Annotated[Path, typer.Option(help="Path to an ActionSpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Record a human-authored proposal without executing its proposed observation."""
    request = ActionSpec.model_validate_json(spec.read_bytes())
    identity, action = propose_action(open_workspace(workspace), request)
    emit(ActionReceipt(action_id=identity, action=action))


@action_app.command("review")
def review_command(
    action_id: str,
    spec: Annotated[Path, typer.Option(help="Path to an ActionReviewSpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Retain an independent decision without erasing earlier disagreement."""
    request = ActionReviewSpec.model_validate_json(spec.read_bytes())
    identity, review = review_action(open_workspace(workspace), action_id, request)
    emit(ActionReviewReceipt(review_id=identity, review=review))


@action_app.command("record-outcome")
def record_outcome_command(
    action_id: str,
    spec: Annotated[Path, typer.Option(help="Path to an ActionOutcomeSpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Record observed evidence with a computed consulted-review snapshot."""
    request = ActionOutcomeSpec.model_validate_json(spec.read_bytes())
    identity, outcome = record_action_outcome(open_workspace(workspace), action_id, request)
    emit(ActionOutcomeReceipt(outcome_id=identity, outcome=outcome))


@action_app.command("inspect")
def inspect_command(
    action_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Read the full proposal, all decisions, outcomes, and input diagnostics."""
    emit(inspect_action(open_workspace(workspace), action_id))
