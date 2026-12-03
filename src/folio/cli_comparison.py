"""Structural comparison of saved exact frame-qualified configurations."""

from typing import Final

import typer

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.configuration_diff import compare_configurations

configuration_app: Final = typer.Typer(no_args_is_help=True, help="Compare saved configurations.")


@configuration_app.command("compare")
def compare_command(
    left: str,
    right: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Compare both validity reports, exact selections, conditions and constraints."""
    emit(compare_configurations(open_workspace(workspace), left, right))
