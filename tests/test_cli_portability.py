"""Structured source and portable archive commands through their real CLI."""

import os
from pathlib import Path
from typing import Literal

import pytest

from folio.bundle_models import BundleExportReceipt, BundleImportReceipt
from folio.contracts import FolioError
from folio.extraction_models import DocumentValidation, SourceStructure, StructuredIngestReceipt
from folio.storage import Store
from tests.test_cli import run_cli


@pytest.mark.parametrize("command", ["outline", "validate"])
@pytest.mark.parametrize("path_form", ["absolute", "relative"])
def test_source_commands_refuse_paths_before_opening_an_object(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    path_form: Literal["absolute", "relative"],
) -> None:
    # Given: a regular file exists outside the workspace under either spelling.
    store = Store(tmp_path / "library")
    outside = tmp_path / "outside.txt"
    _ = outside.write_text("synthetic sentinel", encoding="utf-8")
    identity = str(outside) if path_form == "absolute" else "../../outside.txt"
    original_open = os.open
    opened = False

    def observe_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal opened
        if path == identity:
            opened = True
        return original_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", observe_open)
    # When
    result = run_cli("source", command, identity, "--workspace", str(store.workspace))
    # Then
    assert not opened
    assert result.exit_code == 1
    assert isinstance(result.exception, FolioError)
    assert str(result.exception) == "Invalid SHA-256 identifier"


def test_structured_ingest_outline_and_replay(tmp_path: Path) -> None:
    # Given
    source = Path(__file__).parent / "fixtures" / "structured-source.docx"
    workspace = str(tmp_path / "library")
    # When
    ingest = run_cli("source", "ingest", str(source), "--workspace", workspace)
    receipt = StructuredIngestReceipt.model_validate_json(ingest.stdout)
    outline = run_cli("source", "outline", receipt.document_id, "--workspace", workspace)
    replay = run_cli("source", "validate", receipt.document_id, "--workspace", workspace)
    # Then
    assert ingest.exit_code == outline.exit_code == replay.exit_code == 0
    assert SourceStructure.model_validate_json(outline.stdout) == receipt.structure
    assert DocumentValidation.model_validate_json(replay.stdout).valid


def test_portable_commands_preserve_bytes_and_refuse_occupied_targets(tmp_path: Path) -> None:
    # Given
    workspace = str(tmp_path / "library")
    source = tmp_path / "source.md"
    _ = source.write_text("Citable café 🧭\n", encoding="utf-8")
    assert run_cli("source", "ingest", str(source), "--workspace", workspace).exit_code == 0
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"
    destination = tmp_path / "restored"
    # When
    export = run_cli("bundle", "export", "--output", str(first), "--workspace", workspace)
    repeated = run_cli("bundle", "export", "--output", str(second), "--workspace", workspace)
    inspect = run_cli("bundle", "inspect", str(first))
    imported = run_cli("bundle", "import", str(first), "--destination", str(destination))
    occupied = run_cli("bundle", "import", str(first), "--destination", str(destination))
    # Then
    assert export.exit_code == repeated.exit_code == inspect.exit_code == imported.exit_code == 0
    receipt = BundleExportReceipt.model_validate_json(export.stdout)
    assert first.read_bytes() == second.read_bytes()
    assert (
        BundleImportReceipt.model_validate_json(imported.stdout).bundle_sha256
        == receipt.bundle_sha256
    )
    assert occupied.exit_code == 1
    assert run_cli("verify", "--workspace", str(destination)).exit_code == 0


@pytest.mark.parametrize("command", ["objects", "show", "resolve", "report", "verify"])
def test_read_commands_never_initialize_a_missing_workspace(tmp_path: Path, command: str) -> None:
    # Given
    workspace = tmp_path / "missing"
    arguments = [command]
    if command in {"show", "resolve"}:
        arguments.append("0" * 64)
    # When
    result = run_cli(*arguments, "--workspace", str(workspace))
    # Then
    assert result.exit_code == 1
    assert not workspace.exists()
