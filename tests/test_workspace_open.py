"""Read-only consumers must not create or repair workspace directories."""

from pathlib import Path

import pytest

from folio.cli_context import open_workspace
from folio.contracts import FolioError
from folio.storage import Store


def test_opening_missing_workspace_leaves_no_directory(tmp_path: Path) -> None:
    # Given
    missing = tmp_path / "missing"
    # When / Then
    with pytest.raises(FolioError):
        _ = open_workspace(missing)
    assert not missing.exists()


def test_opening_incomplete_workspace_does_not_repair_it(tmp_path: Path) -> None:
    # Given
    workspace = tmp_path / "library"
    _ = Store(workspace)
    (workspace / "texts").rmdir()
    # When / Then
    with pytest.raises(FolioError):
        _ = open_workspace(workspace)
    assert not (workspace / "texts").exists()
