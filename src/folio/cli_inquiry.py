"""Named inquiry creation and finite source-preserving inspection commands."""

from pathlib import Path
from typing import Annotated, Final

import typer

from folio.cli_context import LIBRARY, WorkspaceOption, emit, open_workspace
from folio.contracts import Hash, Record
from folio.inquiry import create_inquiry
from folio.inquiry_catalog import (
    DEFAULT_INQUIRY_LIST_LIMIT,
    MAX_INQUIRY_LIST_LIMIT,
    list_inquiries,
)
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.operator_analytics import build_operator_analytics

inquiry_app: Final = typer.Typer(no_args_is_help=True, help="Create and inspect bounded inquiries.")


class InquiryReceipt(Record):
    """The exact newly retained inquiry and its immutable identity."""

    inquiry_id: Hash
    inquiry: InquiryObject


@inquiry_app.command("create")
def create_command(
    spec: Annotated[Path, typer.Option(help="Path to an explicit InquirySpec JSON file.")],
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Create a bounded inquiry over exact saved source, anchor and frame IDs."""
    request = InquirySpec.model_validate_json(spec.read_bytes())
    identity, inquiry = create_inquiry(open_workspace(workspace), request)
    emit(InquiryReceipt(inquiry_id=identity, inquiry=inquiry))


@inquiry_app.command("inspect")
def inspect_command(
    inquiry_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Read all selected cells and extracted source gaps without creating records."""
    emit(inspect_inquiry(open_workspace(workspace), inquiry_id))


@inquiry_app.command("list")
def list_command(
    workspace: WorkspaceOption = LIBRARY,
    limit: Annotated[int, typer.Option(min=1, max=MAX_INQUIRY_LIST_LIMIT)] = (
        DEFAULT_INQUIRY_LIST_LIMIT
    ),
    offset: Annotated[int, typer.Option(min=0, max=INSPECTION_LIMITS.workspace_records)] = 0,
) -> None:
    """List retained inquiry declarations and revision links without replaying sources."""
    emit(list_inquiries(open_workspace(workspace), limit=limit, offset=offset))


@inquiry_app.command("analytics")
def analytics_command(
    inquiry_id: str,
    workspace: WorkspaceOption = LIBRARY,
) -> None:
    """Read scoped assessment counts, gap burdens and the review queue as JSON."""
    inspection = inspect_inquiry(open_workspace(workspace), inquiry_id)
    emit(build_operator_analytics(inspection))
