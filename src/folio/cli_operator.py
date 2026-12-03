"""Offline dashboard export command."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, emit, open_workspace
from folio.operator_dashboard import build_operator_dashboard

_OUTPUT: Final = Path("operator.html")


def dashboard_command(
    inquiry_id: str,
    workspace: Annotated[Path, typer.Option()] = LIBRARY,
    output: Annotated[Path, typer.Option()] = _OUTPUT,
) -> None:
    """Create a portable operator dashboard at a new output path."""
    emit(build_operator_dashboard(open_workspace(workspace), inquiry_id, output))
