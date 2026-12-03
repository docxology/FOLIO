"""Deterministic interference checks at source observations and publication seams."""

import os
from pathlib import Path

import pytest

from folio import bundle_export, bundle_import
from folio.archive_safety import ArchiveLimits
from folio.bundle_archive import inspect_bundle, validate_bundle
from folio.bundle_export import export_workspace
from folio.bundle_files import WorkspaceSnapshot, check_parent, workspace_snapshot
from folio.bundle_import import import_workspace_bundle
from folio.bundle_models import BundleImportError, BundleInspection
from folio.bundle_publish import publish_directory
from folio.contracts import FolioError
from tests.bundle_fixtures import populated_workspace


def test_export_detects_added_object_during_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    observe = workspace_snapshot
    observations = 0

    def changing_snapshot(workspace: Path, limits: ArchiveLimits) -> WorkspaceSnapshot:
        nonlocal observations
        observations += 1
        if observations == 2:
            _ = store.put_blob(b"concurrent addition", area="sources")
        return observe(workspace, limits)

    monkeypatch.setattr(bundle_export, "workspace_snapshot", changing_snapshot)
    target = tmp_path / "changed.zip"
    # When / Then
    with pytest.raises(FolioError, match="changed"):
        _ = export_workspace(store.workspace, target)
    assert not target.exists()
    assert tuple(tmp_path.glob(".folio-bundle-*")) == ()


def test_export_detects_same_bytes_rewritten_during_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    observe = workspace_snapshot
    observations = 0
    object_path = next((store.workspace / "sources").iterdir())

    def changing_snapshot(workspace: Path, limits: ArchiveLimits) -> WorkspaceSnapshot:
        nonlocal observations
        observations += 1
        if observations == 2:
            _ = object_path.write_bytes(object_path.read_bytes())
        return observe(workspace, limits)

    monkeypatch.setattr(bundle_export, "workspace_snapshot", changing_snapshot)
    # When / Then
    with pytest.raises(FolioError, match="changed"):
        _ = export_workspace(store.workspace, tmp_path / "changed.zip")


def test_import_preserves_empty_destination_appearing_at_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    publish = publish_directory
    target = tmp_path / "appeared"
    inodes: list[int] = []

    def publish_after_appearance(parent: int, source: str, destination: str) -> None:
        os.mkdir(destination, dir_fd=parent)
        inodes.append(os.stat(destination, dir_fd=parent).st_ino)
        publish(parent, source, destination)

    monkeypatch.setattr(bundle_import, "publish_directory", publish_after_appearance)
    # When / Then
    with pytest.raises(BundleImportError) as failure:
        _ = import_workspace_bundle(bundle, target)
    assert target.stat().st_ino == inodes[0]
    assert tuple(target.iterdir()) == ()
    assert failure.value.staging_path.is_dir()


def test_import_refuses_a_replaced_staging_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    retained = tmp_path / "retained-staging"
    target = tmp_path / "imported"

    def validate_then_replace(path: Path, staging: Path) -> BundleInspection:
        inspected = validate_bundle(path, staging)
        _ = staging.rename(retained)
        staging.mkdir()
        return inspected

    monkeypatch.setattr(bundle_import, "validate_bundle", validate_then_replace)
    with pytest.raises(BundleImportError, match="staging directory changed"):
        _ = import_workspace_bundle(bundle, target)
    assert not target.exists()
    assert (retained / "records").is_dir()


def test_export_preserves_file_appearing_at_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    target = tmp_path / "appeared.zip"
    check = check_parent

    def check_after_appearance(path: Path, descriptor: int) -> None:
        _ = target.write_bytes(b"concurrent original")
        check(path, descriptor)

    monkeypatch.setattr(bundle_export, "check_parent", check_after_appearance)
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(store.workspace, target)
    assert target.read_bytes() == b"concurrent original"


def test_export_refuses_symlinked_source_object(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    original = next((store.workspace / "sources").iterdir())
    external = tmp_path / "external"
    _ = original.rename(external)
    original.symlink_to(external)
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(store.workspace, tmp_path / "bundle.zip")
    assert external.is_file()


def test_inspect_refuses_symlinked_archive(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    linked = tmp_path / "linked.zip"
    linked.symlink_to(bundle)
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(linked)


def test_export_preserves_dangling_target_symlink(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    target = tmp_path / "occupied.zip"
    target.symlink_to(tmp_path / "missing")
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(store.workspace, target)
    assert target.is_symlink()
