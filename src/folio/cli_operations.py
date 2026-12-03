"""Accountable frame derivations, relation proposals and independent reviews."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.contracts import Hash, Record
from folio.operation_models import (
    DerivationSpec,
    FrameOperationReview,
    OperationReviewSpec,
    RelationSpec,
)
from folio.operations import derive_frames, inspect_operation, propose_relation, review_operation

frame_app: Final = typer.Typer(
    no_args_is_help=True, help="Author and review exact frame operations."
)


class OperationReviewReceipt(Record):
    """The identity and full independently retained review decision."""

    review_id: Hash
    review: FrameOperationReview


@frame_app.command("derive")
def derive_command(
    spec: Annotated[Path, typer.Option(help="Path to a DerivationSpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Retain explicit merge, split or transform definitions and position mappings."""
    request = DerivationSpec.model_validate_json(spec.read_bytes())
    emit(derive_frames(open_workspace(workspace), request))


@frame_app.command("relate")
def relate_command(
    spec: Annotated[Path, typer.Option(help="Path to a RelationSpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Retain a scoped relation proposal without promoting it into a frame."""
    request = RelationSpec.model_validate_json(spec.read_bytes())
    emit(propose_relation(open_workspace(workspace), request))


@frame_app.command("review")
def review_command(
    operation_id: str,
    spec: Annotated[Path, typer.Option(help="Path to an OperationReviewSpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Append an attributable decision; independent prior reviews remain retained."""
    request = OperationReviewSpec.model_validate_json(spec.read_bytes())
    identity, review = review_operation(open_workspace(workspace), operation_id, request)
    emit(OperationReviewReceipt(review_id=identity, review=review))


@frame_app.command("inspect")
def inspect_command(
    operation_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Read all independent review evidence and any explicit disagreement."""
    emit(inspect_operation(open_workspace(workspace), operation_id))
