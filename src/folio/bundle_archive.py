"""Bounded workspace archive decoding and whole-graph verification."""

import hashlib
import io
import os
import tempfile
from pathlib import Path
from typing import Final
from zipfile import BadZipFile, ZipFile

from pydantic import ValidationError

from folio.archive_safety import (
    DEFAULT_ARCHIVE_LIMITS,
    inspect_archive,
    read_member_bounded,
)
from folio.bundle_files import directory_handle, read_regular, workspace_snapshot
from folio.bundle_models import BundleInspection, BundleManifest, canonical_bundle_bytes
from folio.contracts import FolioError
from folio.records import verify_workspace
from folio.storage import Store

MANIFEST_NAME: Final = "manifest.json"


def validate_bundle(path: Path, workspace: Path) -> BundleInspection:
    """Decode only declared hash paths into an owned workspace and verify all references."""
    limits = DEFAULT_ARCHIVE_LIMITS
    with directory_handle(path.absolute().parent) as directory:
        data, _ = read_regular(directory, path.name, limits.max_archive_bytes)
    store = Store(workspace)
    try:
        with ZipFile(io.BytesIO(data), "r") as archive:
            members = inspect_archive(archive, limits=limits)
            by_name = {member.name: member for member in members}
            manifest_member = by_name.get(MANIFEST_NAME)
            if manifest_member is None:
                message = "Bundle manifest is missing"
                raise FolioError(message)
            raw_manifest = read_member_bounded(
                archive, manifest_member, max_bytes=limits.max_member_bytes
            )
            manifest = BundleManifest.model_validate_json(raw_manifest, strict=True)
            if canonical_bundle_bytes(manifest) != raw_manifest:
                message = "Bundle manifest is not canonical JSON"
                raise FolioError(message)
            expected = {MANIFEST_NAME, *(entry.name for entry in manifest.entries)}
            if set(by_name) != expected:
                message = "Bundle members disagree with the manifest"
                raise FolioError(message)
            total = len(raw_manifest)
            for entry in manifest.entries:
                payload = read_member_bounded(
                    archive,
                    by_name[entry.name],
                    max_bytes=min(limits.max_member_bytes, limits.max_total_bytes - total),
                )
                total += len(payload)
                if (
                    len(payload) != entry.size
                    or hashlib.sha256(payload).hexdigest() != entry.sha256
                ):
                    message = f"Bundle member failed size or SHA-256 verification: {entry.name}"
                    raise FolioError(message)
                area, name = entry.name.split("/")
                with directory_handle(workspace / area) as directory:
                    descriptor = os.open(
                        name,
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                        mode=0o600,
                        dir_fd=directory,
                    )
                    with os.fdopen(descriptor, "wb") as handle:
                        _ = handle.write(payload)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.fsync(directory)
    except (BadZipFile, ValidationError) as error:
        message = "Bundle archive or manifest is invalid"
        raise FolioError(message) from error
    errors = verify_workspace(store)
    if errors:
        raise FolioError("; ".join(errors))
    observed = workspace_snapshot(workspace, limits)
    if tuple(item.entry for item in observed.objects) != manifest.entries:
        message = "Bundle staging objects changed during verification"
        raise FolioError(message)
    return BundleInspection(
        bundle_path=path.absolute(),
        bundle_sha256=hashlib.sha256(data).hexdigest(),
        archive_bytes=len(data),
        manifest=manifest,
    )


def inspect_bundle(path: Path) -> BundleInspection:
    """Verify bytes, typed records, references and source replay without retaining files."""
    try:
        with tempfile.TemporaryDirectory(prefix="folio-bundle-inspect-") as owned:
            return validate_bundle(path, Path(owned).resolve(strict=True))
    except (OSError, ValidationError) as error:
        message = f"Bundle inspection failed: {error}"
        raise FolioError(message) from error
