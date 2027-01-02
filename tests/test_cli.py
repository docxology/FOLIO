"""Real process checks for the documented user interface."""

from pathlib import Path
from typing import cast

import pytest
import typer.main
from typer.core import TyperGroup
from typer.testing import CliRunner, Result

from folio.cli import AnchorReceipt, IngestReceipt, QuoteReceipt, VerificationReceipt, app
from folio.cli_context import DEMO, LIBRARY, WORKSPACE_HELP
from folio.contracts import canonical_bytes
from folio.demo_samples import conflicting_configuration, trial_frame
from folio.source import ingest, make_anchor
from folio.storage import Store


def run_cli(*arguments: str) -> Result:
    """Drive Typer's actual command surface with isolated streams."""
    return CliRunner().invoke(app, list(arguments))


def test_ingest_when_replayed_preserves_document_identity(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "unicode.md"
    _ = source.write_bytes("A 🧭 café\r\n".encode())
    workspace = str(tmp_path / "library")
    first = run_cli("ingest", str(source), "--workspace", workspace)
    original = IngestReceipt.model_validate_json(first.stdout)
    # When
    repeated = run_cli("ingest", str(source), "--workspace", workspace)
    # Then
    assert repeated.exit_code == 0, repeated.stderr
    assert IngestReceipt.model_validate_json(repeated.stdout).document_id == original.document_id


def test_resolve_when_source_revised_retains_original_quote(tmp_path: Path) -> None:
    # Given
    path = tmp_path / "source.md"
    _ = path.write_text("A 🧭 café\n", encoding="utf-8")
    workspace = tmp_path / "library"
    store = Store(workspace)
    original, _ = ingest(path, store)
    anchor_id, _ = make_anchor(store, original, 2, 3)
    _ = path.write_text("A revised text\n", encoding="utf-8")
    successor, _ = ingest(path, store, revision_of=original)
    assert original != successor
    # When
    result = run_cli("resolve", anchor_id, "--workspace", str(workspace))
    # Then
    assert result.exit_code == 0, result.stderr
    assert QuoteReceipt.model_validate_json(result.stdout).exact == "🧭"


def test_anchor_when_offsets_are_codepoints_selects_emoji(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "source.md"
    _ = source.write_text("A 🧭 café\n", encoding="utf-8")
    workspace = tmp_path / "library"
    digest, _ = ingest(source, Store(workspace))
    # When
    result = run_cli("anchor", digest, "2", "3", "--workspace", str(workspace))
    # Then
    assert result.exit_code == 0, result.stderr
    assert AnchorReceipt.model_validate_json(result.stdout).anchor.exact == "🧭"


def test_verify_when_stored_source_tampered_reports_failure(tmp_path: Path) -> None:
    # Given
    path = tmp_path / "source.md"
    _ = path.write_text("Original source\n", encoding="utf-8")
    workspace = tmp_path / "library"
    _, document = ingest(path, Store(workspace))
    _ = (workspace / "sources" / document.source_sha256).write_bytes(b"Changed bytes")
    # When
    result = run_cli("verify", "--workspace", str(workspace))
    # Then
    assert result.exit_code == 1
    receipt = VerificationReceipt.model_validate_json(result.stdout)
    assert receipt.valid is False
    assert any(document.source_sha256 in error for error in receipt.errors)


def test_validate_when_record_malformed_exits_nonzero(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "bad.json"
    _ = source.write_text('{"kind":"assessment","anchor_id":"../../secret"}', encoding="utf-8")
    # When
    result = run_cli("validate", str(source))
    # Then
    assert result.exit_code == 1
    assert result.exception is not None
    assert result.stdout == ""


def test_compose_when_higher_order_constraint_fails_exits_nonzero(tmp_path: Path) -> None:
    # Given
    frame = trial_frame()
    frame_path = tmp_path / "frame.json"
    _ = frame_path.write_bytes(canonical_bytes(frame))
    configuration = tmp_path / "configuration.json"
    _ = configuration.write_bytes(canonical_bytes(conflicting_configuration(frame)))
    # When
    result = run_cli(
        "compose",
        str(configuration),
        "--frames",
        str(frame_path),
        "--workspace",
        str(tmp_path / "library"),
    )
    # Then
    assert result.exit_code == 1
    assert '"valid": false' in result.stdout
    assert "forbidden combination" in result.stdout


def test_workspace_options_share_one_declaration() -> None:
    # Given
    sibling_owned = {"folio.cli_live", "folio.cli_operator", "folio.cli_viewer"}
    pending = [("", typer.main.get_command(app))]
    observed: dict[str, tuple[object, object]] = {}
    # When
    while pending:
        path, command = pending.pop()
        if isinstance(command, TyperGroup):
            pending.extend(
                (f"{path} {name}".strip(), child) for name, child in command.commands.items()
            )
            continue
        if command.callback is None or command.callback.__module__ in sibling_owned:
            continue
        for parameter in command.params:
            if parameter.name == "workspace":
                help_text = cast("object", getattr(parameter, "help", None))
                observed[path] = (help_text, parameter.default)
    # Then
    assert len(observed) >= 45
    assert {help_text for help_text, _ in observed.values()} == {WORKSPACE_HELP}
    assert observed.pop("demo")[1] == DEMO
    assert {default for _, default in observed.values()} == {LIBRARY}


def test_schema_export_reproduces_committed_schemas(tmp_path: Path) -> None:
    # Given
    committed = Path(__file__).parents[1] / "schemas"
    output = tmp_path / "schemas"
    # When
    result = run_cli("schemas", "--output", str(output))
    # Then
    assert result.exit_code == 0, result.stderr
    generated = {path.name: path.read_bytes() for path in output.iterdir()}
    assert len(generated) >= 80
    assert "reanchorproposalreceipt.schema.json" in generated
    assert all(not name.startswith(".") for name in generated)
    assert set(generated) == {path.name for path in committed.iterdir()}
    differing = {
        name for name, data in generated.items() if (committed / name).read_bytes() != data
    }
    assert differing == set()


def test_failed_schema_export_leaves_no_pending_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    output = tmp_path / "schemas"

    def failing_replace(_self: Path, _target: Path) -> Path:
        message = "injected replace failure"
        raise OSError(message)

    monkeypatch.setattr(Path, "replace", failing_replace)
    # When
    result = run_cli("schemas", "--output", str(output))
    # Then
    assert result.exit_code != 0
    assert isinstance(result.exception, OSError)
    assert tuple(output.iterdir()) == ()
