"""Read bounded, field-labelled provenance without certifying source integrity."""

from typing import Annotated, Final

import typer

from folio.bounded_records import load_bounded_records
from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.provenance import trace_provenance
from folio.storage import digest_filename
from folio.trace_models import TraceLimits

provenance_app: Final = typer.Typer(
    no_args_is_help=True, help="Inspect bounded immutable references and their declared roles."
)


@provenance_app.command("trace")
def trace_command(
    identity: str,
    workspace: WorkspaceOption = LIBRARY,
    depth: Annotated[int, typer.Option(min=0, max=16)] = 16,
    nodes: Annotated[int, typer.Option(min=1, max=1000)] = 1000,
    edges: Annotated[int, typer.Option(min=0, max=4096)] = 4096,
) -> None:
    """Trace exact field references, review history and unchecked blob terminals."""
    limits = TraceLimits(max_depth=depth, max_record_nodes=nodes, max_edges=edges)
    root = digest_filename(identity)
    records = load_bounded_records(open_workspace(workspace), limits.max_workspace_records)
    emit(trace_provenance(records, root, limits))
