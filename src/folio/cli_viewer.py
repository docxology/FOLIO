"""CLI adapter for the finite read-only inquiry HTML export."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, emit, open_workspace
from folio.viewer import build_offline_viewer

_OUTPUT: Final = Path("report.html")


def render_command(
    inquiry_id: str,
    workspace: Annotated[Path, typer.Option()] = LIBRARY,
    output: Annotated[Path, typer.Option()] = _OUTPUT,
) -> None:
    """Create one offline inquiry viewer at a new output path."""
    emit(build_offline_viewer(open_workspace(workspace), inquiry_id, output))
