"""Portable workspace roundtrips, determinism and preservation."""

import hashlib
from pathlib import Path

import pytest

from folio.bundle_archive import inspect_bundle
from folio.bundle_export import export_workspace
from folio.bundle_import import import_workspace_bundle
from folio.bundle_models import BundleImportError
from folio.contracts import FolioError
from folio.records import verify_workspace
from folio.storage import Store
from tests.bundle_fixtures import (
    archive_objects,
    populated_workspace,
    workspace_objects,
    write_archive,
)


def test_roundtrip_preserves_every_object_and_identity(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    exported = export_workspace(store.workspace, bundle)
    # When
    imported = import_workspace_bundle(bundle, tmp_path / "restored")
    # Then
    assert workspace_objects(imported.workspace) == workspace_objects(store.workspace)
    assert imported.bundle_sha256 == exported.bundle_sha256
    assert len(imported.manifest.entries) == len(workspace_objects(store.workspace))
    assert verify_workspace(Store(imported.workspace, create=False)) == ()
    assert tuple(tmp_path.glob(".folio-import-*")) == ()


def test_export_is_byte_identical_on_replay(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    first = tmp_path / "first.zip"
    _ = export_workspace(store.workspace, first)
    # When
    repeated = export_workspace(store.workspace, tmp_path / "second.zip")
    # Then
    assert repeated.bundle_path.read_bytes() == first.read_bytes()
    assert repeated.bundle_sha256 == hashlib.sha256(first.read_bytes()).hexdigest()


def test_inspection_accepts_independent_member_order(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    original = tmp_path / "original.zip"
    exported = export_workspace(store.workspace, original)
    reordered = tmp_path / "reordered.zip"
    write_archive(reordered, tuple(reversed(archive_objects(original))))
    # When
    inspected = inspect_bundle(reordered)
    # Then
    assert inspected.manifest == exported.manifest
    assert inspected.valid


@pytest.mark.parametrize("directory", [False, True])
def test_export_preserves_occupied_target(tmp_path: Path, directory: bool) -> None:
    # Given
    store = populated_workspace(tmp_path)
    target = tmp_path / "occupied"
    if directory:
        target.mkdir()
    else:
        _ = target.write_bytes(b"keep me")
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(store.workspace, target)
    assert target.is_dir() if directory else target.read_bytes() == b"keep me"


def test_import_preserves_occupied_empty_directory(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    target = tmp_path / "occupied"
    target.mkdir()
    inode = target.stat().st_ino
    # When / Then
    with pytest.raises(FolioError):
        _ = import_workspace_bundle(bundle, target)
    assert target.stat().st_ino == inode
    assert tuple(target.iterdir()) == ()


def test_tampering_retains_explicit_failed_staging(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    members = list(archive_objects(bundle))
    name, data = members[-1]
    members[-1] = (name, b"X" * len(data))
    damaged = tmp_path / "damaged.zip"
    write_archive(damaged, tuple(members))
    target = tmp_path / "restored"
    # When / Then
    with pytest.raises(BundleImportError) as failure:
        _ = import_workspace_bundle(damaged, target)
    assert failure.value.staging_path.is_dir()
    assert not target.exists()
    assert damaged.is_file()


def test_export_refuses_unknown_workspace_entry(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    unexpected = store.workspace / "operator-note.txt"
    _ = unexpected.write_text("preserve", encoding="utf-8")
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(store.workspace, tmp_path / "bundle.zip")
    assert unexpected.read_text(encoding="utf-8") == "preserve"


def test_export_refuses_destination_inside_workspace(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    # When / Then
    with pytest.raises(FolioError):
        _ = export_workspace(store.workspace, store.workspace / "bundle.zip")
    assert not (store.workspace / "bundle.zip").exists()


def test_export_recognizes_dot_dot_alias_of_workspace(tmp_path: Path) -> None:
    store = populated_workspace(tmp_path)
    target = store.workspace / "sources" / ".." / "bundle.zip"
    with pytest.raises(FolioError, match="outside its source workspace"):
        _ = export_workspace(store.workspace, target)
    assert not target.exists()


def test_import_refuses_destination_inside_existing_workspace(tmp_path: Path) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "workspace.zip"
    _ = export_workspace(store.workspace, bundle)
    # When / Then
    with pytest.raises(FolioError):
        _ = import_workspace_bundle(bundle, store.workspace / "nested")
    assert not (store.workspace / "nested").exists()
