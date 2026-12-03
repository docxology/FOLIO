"""Local P3IF import, analysis, comparison, export, and composition planning."""

import sys
from pathlib import Path
from typing import Annotated, Final

import typer
from pydantic import TypeAdapter

from folio.bundle_files import directory_handle, read_regular
from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.p3if_change_evidence import (
    MAX_P3IF_CHANGE_EVIDENCE_PAGE,
    P3IFChangeEvidenceRequest,
    P3IFChangeKind,
    preview_p3if_change_citations,
    preview_p3if_change_page,
    preview_p3if_source_citation,
    replay_p3if_change_request,
    retain_p3if_change,
)
from folio.p3if_inquiry_audit import audit_p3if_inquiry
from folio.p3if_library import (
    MAX_P3IF_TRANSITION_OFFSET,
    analyze_p3if,
    audit_p3if,
    compare_p3if,
    export_p3if,
    import_p3if,
    inspect_p3if,
    list_p3if,
    relationship_configuration,
    transition_p3if,
)
from folio.p3if_models import P3IFView
from folio.p3if_projection import MAX_P3IF_BYTES, project_p3if
from folio.storage import Store

p3if_app: Final = typer.Typer(
    no_args_is_help=True, help="Import and orchestrate exact public P3IF interchange files."
)
_VIEW: Final = TypeAdapter(P3IFView)
_CHANGE_KIND: Final = TypeAdapter(P3IFChangeKind)


def _data(path: Path) -> bytes:
    with directory_handle(path.parent) as directory:
        content, _ = read_regular(directory, path.name, MAX_P3IF_BYTES)
    return content


@p3if_app.command("preview")
def preview_command(path: Path) -> None:
    """Validate a local interchange and show the proposed FOLIO frames."""
    emit(project_p3if(_data(path)).summary)


@p3if_app.command("import")
def import_command(path: Path, workspace: WorkspaceOption = LIBRARY) -> None:
    """Retain source bytes, graph identity, and derived frames without network access."""
    data = _data(path)
    emit(import_p3if(Store(workspace), data))


@p3if_app.command("list")
def list_command(
    workspace: WorkspaceOption = LIBRARY,
    offset: Annotated[int, typer.Option(min=0)] = 0,
    framework_id: Annotated[
        str | None, typer.Option(help="Filter by exact P3IF framework ID.")
    ] = None,
) -> None:
    """List retained import versions with exact source and semantic IDs."""
    emit(list_p3if(open_workspace(workspace), offset=offset, framework_id=framework_id))


@p3if_app.command("inspect")
def inspect_command(
    identity: str,
    workspace: WorkspaceOption = LIBRARY,
    axis: Annotated[str, typer.Option(help="property, process, perspective, or relationship")] = (
        "property"
    ),
    offset: Annotated[int, typer.Option(min=0)] = 0,
    query: Annotated[str, typer.Option("--query", "-q")] = "",
) -> None:
    """Replay a retained framework and inspect a filtered graph window."""
    emit(
        inspect_p3if(
            open_workspace(workspace),
            identity,
            axis=_VIEW.validate_python(axis),
            offset=offset,
            query=query,
        )
    )


@p3if_app.command("analyze")
def analyze_command(identity: str, workspace: WorkspaceOption = LIBRARY) -> None:
    """Run the public sparse analysis over a verified retained import."""
    emit(analyze_p3if(open_workspace(workspace), identity))


@p3if_app.command("compare")
def compare_command(before: str, after: str, workspace: WorkspaceOption = LIBRARY) -> None:
    """Show the public stable-ID delta of two imports of the same framework."""
    emit(compare_p3if(open_workspace(workspace), before, after))


@p3if_app.command("audit")
def audit_command(before: str, after: str, workspace: WorkspaceOption = LIBRARY) -> None:
    """Run the public reproducibility audit on two verified retained imports."""
    emit(audit_p3if(open_workspace(workspace), before, after))


@p3if_app.command("audit-inquiry")
def audit_inquiry_command(inquiry_id: str, workspace: WorkspaceOption = LIBRARY) -> None:
    """Verify a retained inquiry's comparison references and citation chain."""
    emit(audit_p3if_inquiry(open_workspace(workspace), inquiry_id))


@p3if_app.command("transition")
def transition_command(
    before: str,
    after: str,
    workspace: WorkspaceOption = LIBRARY,
    offset: Annotated[
        int | None,
        typer.Option(min=0, max=MAX_P3IF_TRANSITION_OFFSET, help="Start a bounded event page."),
    ] = None,
) -> None:
    """Show ordered snapshot changes and their exact declared coordinates."""
    emit(transition_p3if(open_workspace(workspace), before, after, offset=offset))


# Expose the four event coordinates and two independent options directly in CLI help.
@p3if_app.command("change-evidence")
def change_evidence_command(  # noqa: PLR0913, PLR0917
    before: str,
    after: str,
    kind: Annotated[str, typer.Argument(help="The kind reported by p3if transition.")],
    event_id: str,
    workspace: WorkspaceOption = LIBRARY,
    retain: Annotated[bool, typer.Option(help="Retain native anchors for present spans.")] = False,
) -> None:
    """Replay an exact comparison event and optionally retain its citations."""
    request = P3IFChangeEvidenceRequest(
        before_import_id=before,
        after_import_id=after,
        kind=_CHANGE_KIND.validate_python(kind),
        event_id=event_id,
    )
    store = open_workspace(workspace)
    if retain:
        emit(retain_p3if_change(store, request.model_dump_json().encode()))
    else:
        emit(replay_p3if_change_request(store, request))


@p3if_app.command("change-evidence-page")
def change_evidence_page_command(
    before: str,
    after: str,
    workspace: WorkspaceOption = LIBRARY,
    offset: Annotated[int, typer.Option(min=0, max=MAX_P3IF_TRANSITION_OFFSET)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=MAX_P3IF_CHANGE_EVIDENCE_PAGE)] = (
        MAX_P3IF_CHANGE_EVIDENCE_PAGE
    ),
) -> None:
    """Read a page of exact change evidence without retaining anchors."""
    emit(
        preview_p3if_change_page(
            open_workspace(workspace), before, after, offset=offset, limit=limit
        )
    )


@p3if_app.command("change-citations")
def change_citations_command(
    before: str,
    after: str,
    workspace: WorkspaceOption = LIBRARY,
    offset: Annotated[int, typer.Option(min=0, max=MAX_P3IF_TRANSITION_OFFSET)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=MAX_P3IF_CHANGE_EVIDENCE_PAGE)] = (
        MAX_P3IF_CHANGE_EVIDENCE_PAGE
    ),
) -> None:
    """Export source hashes and exact citation proofs without quotation text."""
    emit(
        preview_p3if_change_citations(
            open_workspace(workspace), before, after, offset=offset, limit=limit
        )
    )


@p3if_app.command("source-citation")
def source_citation_command(
    identity: str,
    kind: Annotated[
        str, typer.Argument(help="framework, property, process, perspective, or relationship")
    ],
    declaration_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Locate a stable declaration in a verified original snapshot, including unchanged records."""
    emit(
        preview_p3if_source_citation(
            open_workspace(workspace), identity, _CHANGE_KIND.validate_python(kind), declaration_id
        )
    )


@p3if_app.command("export")
def export_command(
    identity: str,
    workspace: WorkspaceOption = LIBRARY,
    canonical: Annotated[bool, typer.Option(help="Write the public canonical form.")] = False,
) -> None:
    """Write verified interchange bytes to stdout for local reuse in P3IF."""
    _ = sys.stdout.buffer.write(
        export_p3if(open_workspace(workspace), identity, canonical=canonical)
    )


@p3if_app.command("compose")
def compose_command(
    identity: str, relationship_id: str, workspace: WorkspaceOption = LIBRARY
) -> None:
    """Emit a native FOLIO configuration draft for one declared P3IF relationship."""
    emit(relationship_configuration(open_workspace(workspace), identity, relationship_id))
