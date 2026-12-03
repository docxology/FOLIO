"""Shared CLI registration, JSON output and explicit existing-workspace access."""

from pathlib import Path
from typing import Annotated, Final

import typer
from pydantic import BaseModel

from folio.storage import Store

app: Final = typer.Typer(
    no_args_is_help=True, help="FOLIO: citable sources and accountable inquiry."
)
LIBRARY: Final = Path(".folio/library")
DEMO: Final = Path(".folio/demo")
SCHEMAS: Final = Path("schemas")
WORKSPACE_HELP: Final = "Local content-addressed workspace."
# A plain assignment, not a PEP 695 alias: Typer must see the Annotated metadata.
WorkspaceOption = Annotated[Path, typer.Option(help=WORKSPACE_HELP)]


def emit(value: BaseModel) -> None:
    """Write machine-readable JSON without terminal decoration."""
    typer.echo(value.model_dump_json(indent=2))


def open_workspace(path: Path) -> Store:
    """Open a workspace without creating directories or repairing missing areas."""
    return Store(path, create=False)
