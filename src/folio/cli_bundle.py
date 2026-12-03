"""Portable workspace archives with verified, nonreplacing publication."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.bundle_archive import inspect_bundle
from folio.bundle_export import export_workspace
from folio.bundle_import import import_workspace_bundle
from folio.cli_context import LIBRARY, WorkspaceOption, emit

bundle_app: Final = typer.Typer(no_args_is_help=True, help="Verify and transport whole workspaces.")


@bundle_app.command("export")
def export_command(
    output: Annotated[Path, typer.Option()],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Publish a deterministic archive at a new, unoccupied file path."""
    emit(export_workspace(workspace, output))


@bundle_app.command("inspect")
def inspect_command(path: Path) -> None:
    """Verify archive bytes, canonical records, references and source replay."""
    emit(inspect_bundle(path))


@bundle_app.command("import")
def import_command(path: Path, destination: Annotated[Path, typer.Option()]) -> None:
    """Verify into a sibling staging directory, then publish a fresh workspace."""
    emit(import_workspace_bundle(path, destination))
