"""Read the administrative inquiry agenda through the existing workspace surface."""

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.inquiry_agenda import build_agenda
from folio.inquiry_report import inspect_inquiry


def agenda_command(
    inquiry_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """List existing reading and review work without executing or ranking actions."""
    emit(build_agenda(inspect_inquiry(open_workspace(workspace), inquiry_id)))
