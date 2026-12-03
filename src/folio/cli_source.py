"""Deterministic source extraction, structural citations and parser replay."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.source import ingest_structured, read_source_structure, validate_source
from folio.storage import Store

source_app: Final = typer.Typer(no_args_is_help=True, help="Retain and inspect exact sources.")


@source_app.command("ingest")
def ingest_command(
    path: Path,
    workspace: WorkspaceOption = LIBRARY,
    revision_of: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Retain UTF-8, DOCX or PDF bytes, exact extracted text and a citation map."""
    emit(ingest_structured(path, Store(workspace), revision_of=revision_of))


@source_app.command("outline")
def outline_command(
    document_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Replay structural locators and explicitly unavailable source regions."""
    emit(read_source_structure(open_workspace(workspace), document_id))


@source_app.command("validate")
def validate_command(
    document_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Verify retained bytes against their exact recorded parser backend."""
    emit(validate_source(open_workspace(workspace), document_id))
