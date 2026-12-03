"""Published workspaces survive a post-rename durability failure."""

import errno
import os
from pathlib import Path

import pytest

from folio.bundle_export import export_workspace
from folio.bundle_import import import_workspace_bundle
from folio.bundle_models import (
    BundleExportPublicationError,
    BundleImportError,
    BundlePublicationError,
)
from folio.contracts import FolioError
from tests.bundle_fixtures import populated_workspace


def test_postrename_failure_reports_the_published_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    target = tmp_path / "imported"
    sync = os.fsync

    def failing_sync(descriptor: int) -> None:
        if target.is_dir():
            message = "injected parent durability failure"
            raise OSError(message)
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", failing_sync)
    # When / Then
    with pytest.raises(BundlePublicationError) as failure:
        _ = import_workspace_bundle(bundle, target)
    assert target.is_dir()
    assert failure.value.workspace == target
    assert failure.value.published
    assert not failure.value.durability_verified
    assert tuple(target.parent.glob(".folio-import-*")) == ()


def test_failed_export_leaves_no_pending_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "out" / "workspace.zip"
    bundle.parent.mkdir()

    def failing_link(*_args: object, **_kwargs: object) -> None:
        message = "injected publication failure"
        raise OSError(errno.EIO, message)

    monkeypatch.setattr(os, "link", failing_link)
    # When / Then
    with pytest.raises(FolioError, match="injected publication failure"):
        _ = export_workspace(store.workspace, bundle)
    assert tuple(bundle.parent.iterdir()) == ()


def test_failed_staging_root_sync_prevents_import_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    target = tmp_path / "imported"
    sync = os.fsync

    def failing_staging_sync(descriptor: int) -> None:
        (staging,) = tmp_path.glob(".folio-import-*")
        if os.path.samestat(os.fstat(descriptor), staging.stat()):
            assert not target.exists()
            message = "injected staging root durability failure"
            raise OSError(message)
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", failing_staging_sync)
    with pytest.raises(BundleImportError, match="staging root durability failure") as failure:
        _ = import_workspace_bundle(bundle, target)
    assert failure.value.staging_path.is_dir()
    assert not target.exists()


def test_export_reports_retained_archive_if_final_directory_sync_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = populated_workspace(tmp_path)
    target = tmp_path / "workspace.zip"
    sync = os.fsync

    def failing_sync(descriptor: int) -> None:
        if target.is_file():
            assert tuple(target.parent.glob(".folio-bundle-*")) == ()
            message = "injected parent durability failure"
            raise OSError(message)
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", failing_sync)
    with pytest.raises(BundleExportPublicationError) as failure:
        _ = export_workspace(store.workspace, target)
    assert target.is_file()
    assert failure.value.bundle_path == target
    assert failure.value.published
    assert not failure.value.durability_verified
    assert tuple(target.parent.glob(".folio-bundle-*")) == ()


def test_export_reports_retained_archive_if_pending_cleanup_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = populated_workspace(tmp_path)
    target = tmp_path / "workspace.zip"
    unlink = os.unlink

    def failing_cleanup(name: str, *, dir_fd: int | None = None) -> None:
        if target.is_file() and name.startswith(".folio-bundle-"):
            message = "injected pending cleanup failure"
            raise OSError(message)
        unlink(name, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", failing_cleanup)
    with pytest.raises(BundleExportPublicationError) as failure:
        _ = export_workspace(store.workspace, target)
    assert target.is_file()
    assert failure.value.bundle_path == target
    assert failure.value.published
    assert not failure.value.durability_verified
