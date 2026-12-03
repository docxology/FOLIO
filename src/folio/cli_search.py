"""Machine-readable read-only literal-search commands."""

from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.search import search_literal

search_app: Final = typer.Typer(no_args_is_help=True, help="Search exact local source text.")


@search_app.command("literal")
def literal_command(
    query: str,
    workspace: WorkspaceOption = LIBRARY,
    document: Annotated[list[str] | None, typer.Option("--document")] = None,
    limit: Annotated[int, typer.Option(min=1, max=1000)] = 50,
) -> None:
    """Find case-sensitive overlapping Unicode matches with exact structural citations."""
    emit(search_literal(open_workspace(workspace), query, tuple(document or ()), limit=limit))
