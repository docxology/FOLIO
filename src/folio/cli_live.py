"""Run the local FOLIO dashboard."""

from contextlib import suppress
from pathlib import Path
from typing import Annotated

import typer

from folio.cli_context import LIBRARY, open_workspace
from folio.live_server import create_live_server


def serve_command(
    workspace: Annotated[Path, typer.Option()] = LIBRARY,
    port: Annotated[
        int, typer.Option(min=0, max=65535, help="Loopback port. Zero chooses an available port.")
    ] = 0,
    write: Annotated[
        bool, typer.Option("--write", help="Enable local authoring and assessment review.")
    ] = False,
) -> None:
    """Serve live workspace discovery, search and provenance on local loopback."""
    with (
        create_live_server(open_workspace(workspace), port=port, write=write) as server,
        suppress(KeyboardInterrupt),
    ):
        typer.echo(f"FOLIO dashboard at {server.url}")
        server.serve_forever(poll_interval=0.2)
