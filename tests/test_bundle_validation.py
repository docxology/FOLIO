"""Fail closed on malformed manifests, typed records and unsafe ZIP metadata."""

import hashlib
import stat
from pathlib import Path
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZipFile, ZipInfo

import pytest

from folio import bundle_archive
from folio.archive_safety import ArchiveLimits
from folio.bundle_archive import inspect_bundle
from folio.bundle_export import export_workspace
from folio.contracts import FolioError, canonical_bytes
from folio.source import Anchor
from tests.bundle_fixtures import (
    archive_objects,
    populated_workspace,
    write_archive,
    write_object_bundle,
)


@pytest.mark.parametrize("name", ["../outside", "sources\\outside", "/absolute", "x/../y"])
def test_rejects_unsafe_member_names(tmp_path: Path, name: str) -> None:
    # Given
    bundle = tmp_path / "unsafe.zip"
    write_archive(bundle, ((name, b"payload"),))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_rejects_symlink_members(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "symlink.zip"
    info = ZipInfo("manifest.json")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with ZipFile(bundle, "w") as archive:
        archive.writestr(info, "outside")
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_rejects_duplicate_member_names(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "duplicate.zip"
    with pytest.warns(UserWarning, match="Duplicate name"):
        write_archive(bundle, (("manifest.json", b"{}"), ("manifest.json", b"{}")))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_rejects_case_aliased_member_names(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "case.zip"
    write_archive(bundle, (("manifest.json", b"{}"), ("MANIFEST.JSON", b"{}")))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_rejects_unsupported_compression(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "compression.zip"
    with ZipFile(bundle, "w", compression=ZIP_BZIP2) as archive:
        archive.writestr("manifest.json", b"{}")
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_rejects_encrypted_member_metadata(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "encrypted.zip"
    write_archive(bundle, (("manifest.json", b"{}"),))
    raw = bytearray(bundle.read_bytes())
    central = raw.index(b"PK\x01\x02")
    raw[central + 8] |= 1
    _ = bundle.write_bytes(raw)
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


@pytest.mark.parametrize(
    "manifest",
    [
        b"{}",
        b'{"entries":[],"format_version":"99","kind":"workspace_bundle"}',
        b"".join(
            (
                b'{"entries": [],"format_version":"0.2","kind":"workspace_bundle",',
                b'"scope":"all_workspace_objects"}\n',
            )
        ),
        b"".join(
            (
                b'{"entries":[],"entries":[],"format_version":"0.2",',
                b'"kind":"workspace_bundle","scope":"all_workspace_objects"}\n',
            )
        ),
    ],
)
def test_rejects_malformed_or_noncanonical_manifest(tmp_path: Path, manifest: bytes) -> None:
    # Given
    bundle = tmp_path / "manifest.zip"
    write_archive(bundle, (("manifest.json", manifest),))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


@pytest.mark.parametrize("keep_manifest", [False, True])
def test_rejects_missing_members_or_manifest(tmp_path: Path, keep_manifest: bool) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "original.zip"
    _ = export_workspace(store.workspace, bundle)
    members = archive_objects(bundle)
    remaining = members[:1] if keep_manifest else members[1:]
    changed = tmp_path / "missing.zip"
    write_archive(changed, remaining)
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(changed)


def test_rejects_undeclared_extra_member(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "extra.zip"
    write_object_bundle(bundle, ())
    members = archive_objects(bundle)
    write_archive(bundle, (*members, ("extra.txt", b"unknown")))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


@pytest.mark.parametrize(
    "record",
    [b'{"kind":"unknown","schema_version":"0.1"}\n', b'{"kind": "document"}\n'],
)
def test_rejects_unknown_or_malformed_record(tmp_path: Path, record: bytes) -> None:
    # Given
    bundle = tmp_path / "record.zip"
    name = f"records/{hashlib.sha256(record).hexdigest()}"
    write_object_bundle(bundle, ((name, record),))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_rejects_unresolved_record_references(tmp_path: Path) -> None:
    # Given
    record = canonical_bytes(
        Anchor(document_id="f" * 64, start=0, end=1, exact="x", prefix="", suffix="")
    )
    bundle = tmp_path / "reference.zip"
    write_object_bundle(bundle, ((f"records/{hashlib.sha256(record).hexdigest()}", record),))
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


@pytest.mark.parametrize(
    "limits",
    [
        ArchiveLimits(max_archive_bytes=1),
        ArchiveLimits(max_members=1),
        ArchiveLimits(max_member_bytes=1),
        ArchiveLimits(max_total_bytes=1),
    ],
)
def test_enforces_each_archive_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limits: ArchiveLimits
) -> None:
    # Given
    store = populated_workspace(tmp_path)
    bundle = tmp_path / "budget.zip"
    _ = export_workspace(store.workspace, bundle)
    monkeypatch.setattr(bundle_archive, "DEFAULT_ARCHIVE_LIMITS", limits)
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)


def test_enforces_compression_ratio(tmp_path: Path) -> None:
    # Given
    bundle = tmp_path / "ratio.zip"
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", b"x" * 100_000)
    # When / Then
    with pytest.raises(FolioError):
        _ = inspect_bundle(bundle)
