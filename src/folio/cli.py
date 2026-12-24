"""Machine-readable command-line access to the FOLIO library."""

import json
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import typer
from pydantic import ValidationError

from folio.adapters import import_assessment
from folio.bounded_records import RECORD_READ_LIMITS
from folio.cli_actions import action_app
from folio.cli_agenda import agenda_command
from folio.cli_bundle import bundle_app
from folio.cli_comparison import configuration_app
from folio.cli_context import DEMO as _DEMO
from folio.cli_context import LIBRARY as _LIBRARY
from folio.cli_context import SCHEMAS as _SCHEMAS
from folio.cli_context import WorkspaceOption, app, emit, open_workspace
from folio.cli_inquiry import inquiry_app
from folio.cli_live import serve_command
from folio.cli_operations import frame_app
from folio.cli_operator import dashboard_command
from folio.cli_p3if import p3if_app
from folio.cli_provenance import provenance_app
from folio.cli_reanchor import reanchor_app
from folio.cli_receipts import (
    AnchorReceipt,
    ImportReceipt,
    IngestReceipt,
    ObjectEntry,
    ObjectList,
    QuoteReceipt,
    VerificationReceipt,
)
from folio.cli_search import search_app
from folio.cli_source import source_app
from folio.cli_viewer import render_command
from folio.composition import Configuration, compose
from folio.contracts import FolioError, record_id
from folio.demo import create_demo
from folio.ontology import Frame
from folio.records import (
    ADAPTER,
    load_records,
    load_verified_records,
    parse_record,
    put_record,
    verify_workspace,
)
from folio.reporting import build_report
from folio.schema_catalog import SCHEMA_MODELS
from folio.source import ingest, make_anchor, resolve_anchor
from folio.storage import Store

__all__ = [
    "AnchorReceipt",
    "ImportReceipt",
    "IngestReceipt",
    "ObjectEntry",
    "ObjectList",
    "QuoteReceipt",
    "VerificationReceipt",
    "app",
    "emit",
    "main",
]

app.add_typer(source_app, name="source")
app.add_typer(bundle_app, name="bundle")
app.add_typer(search_app, name="search")
app.add_typer(reanchor_app, name="reanchor")
app.add_typer(inquiry_app, name="inquiry")
app.add_typer(frame_app, name="frame")
app.add_typer(configuration_app, name="configuration")
app.add_typer(action_app, name="action")
app.add_typer(provenance_app, name="provenance")
app.add_typer(p3if_app, name="p3if")
_ = inquiry_app.command("agenda")(agenda_command)
_ = app.command("render")(render_command)
_ = app.command("dashboard")(dashboard_command)
_ = app.command("serve")(serve_command)


@app.command("ingest")
def ingest_command(
    path: Path,
    workspace: WorkspaceOption = _LIBRARY,
    revision_of: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Retain an immutable UTF-8, DOCX or PDF source representation."""
    digest, document = ingest(path, Store(workspace), revision_of=revision_of)
    emit(IngestReceipt(document_id=digest, document=document))


@app.command("anchor")
def anchor_command(
    document_id: str,
    start: int,
    end: int,
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Select a nonempty half-open Unicode codepoint span."""
    digest, anchor = make_anchor(Store(workspace), document_id, start, end)
    emit(AnchorReceipt(anchor_id=digest, anchor=anchor))


@app.command("resolve")
def resolve_command(
    anchor_id: str,
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Resolve and verify the original exact quotation."""
    emit(
        QuoteReceipt(
            anchor_id=anchor_id, exact=resolve_anchor(open_workspace(workspace), anchor_id)
        )
    )


def _read_record_input(path: Path) -> bytes:
    """Refuse oversized record input before loading it into memory."""
    if path.stat().st_size > RECORD_READ_LIMITS.object_bytes:
        limit = RECORD_READ_LIMITS.object_bytes
        message = f"Record input exceeds the read byte limit ({limit}): {path}"
        raise FolioError(message)
    return path.read_bytes()


@app.command("put")
def put_command(
    path: Path,
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Import any supported record after semantic validation."""
    emit(ImportReceipt(id=put_record(parse_record(_read_record_input(path)), Store(workspace))))


@app.command("register")
def register_command(
    path: Path,
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Register or revise an explicit inquiry frame."""
    record = Frame.model_validate_json(_read_record_input(path), strict=True)
    emit(ImportReceipt(id=put_record(record, Store(workspace))))


@app.command("assess")
def assess_command(
    path: Path,
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Import an attributable assessment, checking its source and frame references."""
    record = import_assessment(_read_record_input(path))
    emit(ImportReceipt(id=put_record(record, Store(workspace))))


@app.command("validate")
def validate_command(path: Path) -> None:
    """Validate a record schema; use verify for workspace semantics."""
    record = parse_record(_read_record_input(path))
    emit(record)


@app.command("objects")
def objects_command(
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """List retained record identities, including historical versions."""
    emit(
        ObjectList(
            objects=tuple(
                ObjectEntry(id=key, kind=value.kind)
                for key, value in load_records(open_workspace(workspace)).items()
            )
        )
    )


@app.command("show")
def show_command(
    identity: str,
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Inspect a frame, evidence, run or other retained record by identity."""
    record = load_records(open_workspace(workspace)).get(identity)
    if record is None:
        message = f"Unknown record: {identity}"
        raise FolioError(message)
    emit(record)


@app.command("report")
def report_command(
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Report current and historical observations with explicit denominators."""
    store = open_workspace(workspace)
    emit(build_report(load_verified_records(store)))


@app.command("verify")
def verify_command(
    workspace: WorkspaceOption = _LIBRARY,
) -> None:
    """Check stored bytes, citations, schemas and references."""
    errors = verify_workspace(open_workspace(workspace))
    emit(VerificationReceipt(valid=not errors, errors=errors))
    if errors:
        raise typer.Exit(1)


@app.command("compose")
def compose_command(
    path: Path,
    workspace: WorkspaceOption = _LIBRARY,
    frames: Annotated[list[Path] | None, typer.Option()] = None,
) -> None:
    """Evaluate all configuration constraints; failed combinations exit nonzero."""
    configuration = Configuration.model_validate_json(path.read_bytes(), strict=True)
    known: dict[str, Frame] = {}
    if workspace.exists() or not frames:
        known.update(
            (key, value)
            for key, value in load_records(open_workspace(workspace)).items()
            if isinstance(value, Frame)
        )
    for frame_path in frames or []:
        frame = Frame.model_validate_json(frame_path.read_bytes(), strict=True)
        known[record_id(frame)] = frame
    result = compose(configuration, known)
    emit(result)
    if not result.valid:
        raise typer.Exit(1)


@app.command("schemas")
def schemas_command(output: Annotated[Path, typer.Option()] = _SCHEMAS) -> None:
    """Export JSON Schema for every supported immutable record kind."""
    output.mkdir(parents=True, exist_ok=True)
    for model in SCHEMA_MODELS:
        _replace_json(output / f"{model.__name__.lower()}.schema.json", model.model_json_schema())
    _replace_json(output / "record.schema.json", ADAPTER.json_schema())
    typer.echo(str(output))


def _replace_json(path: Path, value: dict[str, object]) -> None:
    """Replace one schema file whole, so an interrupted export never leaves a truncated file."""
    pending = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        _ = pending.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        _ = pending.replace(path)
    except BaseException:
        pending.unlink(missing_ok=True)
        raise


@app.command("demo")
def demo_command(
    workspace: WorkspaceOption = _DEMO,
) -> None:
    """Build a reproducible synthetic inquiry and resolve its citations."""
    create_demo(Store(workspace))
    report_command(workspace)


def main() -> None:
    """Convert expected boundary failures into a JSON error and nonzero exit."""
    try:
        app()
    except (FolioError, ValidationError, OSError, UnicodeError) as error:
        typer.echo(json.dumps({"error": str(error)}), err=True)
        raise SystemExit(1) from None
