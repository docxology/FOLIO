"""Verified import into an independent, newly published workspace."""

import os
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from folio.bundle_archive import validate_bundle
from folio.bundle_files import check_parent, directory_handle, directory_names, require_absent
from folio.bundle_models import BundleImportError, BundleImportReceipt, BundlePublicationError
from folio.bundle_publish import publish_directory
from folio.contracts import FolioError


def _independent_destination(path: Path, destination: Path) -> None:
    """Refuse occupied destinations and locations inside an existing workspace."""
    if path.absolute().is_relative_to(destination):
        message = "Bundle destination must be independent of the archive"
        raise FolioError(message)
    for ancestor in (destination.parent, *destination.parent.parents):
        with directory_handle(ancestor) as directory:
            if {"sources", "texts", "records"}.issubset(directory_names(directory)):
                message = "Bundle destination must be outside existing workspaces"
                raise FolioError(message)


def _sync_staging(staging: Path, parent: int, staging_root: int) -> None:
    """Flush area entries and check that the held staging directory will be renamed."""
    os.fsync(staging_root)
    check_parent(staging.parent, parent)
    staged = os.stat(staging.name, dir_fd=parent, follow_symlinks=False)
    original = os.fstat(staging_root)
    if (staged.st_dev, staged.st_ino) != (original.st_dev, original.st_ino):
        message = "Bundle staging directory changed before publication"
        raise FolioError(message)


def import_workspace_bundle(path: Path, destination: Path) -> BundleImportReceipt:
    """Verify in retained sibling staging, then publish with native nonreplace rename."""
    target = destination.absolute()
    try:
        _independent_destination(path, target)
        with directory_handle(target.parent) as parent:
            require_absent(parent, target.name)
            staging_name = f".folio-import-{uuid4().hex}"
            os.mkdir(staging_name, mode=0o700, dir_fd=parent)
            staging = target.parent / staging_name
            try:
                with directory_handle(staging) as staging_root:
                    inspected = validate_bundle(path, staging)
                    _sync_staging(staging, parent, staging_root)
                    publish_directory(parent, staging_name, target.name)
            except BundlePublicationError as error:
                raise BundlePublicationError(target) from error
            except (FolioError, OSError, ValidationError) as error:
                raise BundleImportError(str(error), staging) from error
        return BundleImportReceipt(
            bundle_path=inspected.bundle_path,
            bundle_sha256=inspected.bundle_sha256,
            archive_bytes=inspected.archive_bytes,
            manifest=inspected.manifest,
            workspace=target,
        )
    except OSError as error:
        message = f"Bundle import failed: {error}"
        raise FolioError(message) from error
