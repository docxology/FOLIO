"""Explicit proposal and review commands for exact-quotation reanchoring."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.contracts import Hash, Record
from folio.reanchor import propose_reanchor, review_reanchor
from folio.reanchor_models import ReanchorProposal, ReanchorReviewSpec

reanchor_app: Final = typer.Typer(
    no_args_is_help=True, help="Propose exact matches and retain explicit independent reviews."
)


class ReanchorProposalReceipt(Record):
    """Identity and actual immutable candidate proposal saved by a command."""

    proposal_id: Hash
    proposal: ReanchorProposal


@reanchor_app.command("propose")
def propose_command(
    anchor_id: str,
    target: Annotated[str, typer.Option("--target")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Save exact candidate spans while preserving the original anchor."""
    identity, proposal = propose_reanchor(open_workspace(workspace), anchor_id, target)
    emit(ReanchorProposalReceipt(proposal_id=identity, proposal=proposal))


@reanchor_app.command("review")
def review_command(
    proposal_id: str,
    spec: Annotated[
        Path, typer.Option("--spec", help="Typed review JSON with explicit selection.")
    ],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Accept a caller-selected candidate or reject without creating an anchor."""
    review = ReanchorReviewSpec.model_validate_json(spec.read_bytes(), strict=True)
    emit(review_reanchor(open_workspace(workspace), proposal_id, review))
