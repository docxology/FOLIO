"""Deterministic export of every object from a verified workspace."""

import hashlib
import os
import stat
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pydantic import ValidationError

from folio.archive_safety import DEFAULT_ARCHIVE_LIMITS
from folio.bundle_archive import MANIFEST_NAME
from folio.bundle_files import check_parent, directory_handle, require_absent, workspace_snapshot
from folio.bundle_models import (
    BundleExportPublicationError,
    BundleExportReceipt,
    BundleManifest,
    canonical_bundle_bytes,
)
from folio.contracts import FolioError
from folio.records import verify_workspace
from folio.storage import Store, remove_pending


def _archive_bytes(descriptor: int, payloads: dict[str, bytes], limit: int) -> bytes:
    """Write and flush the deterministic ZIP before publishing its name."""
    with os.fdopen(descriptor, "w+b") as handle:
        with ZipFile(handle, "w", compression=ZIP_STORED) as archive:
            for name in sorted(payloads):
                info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o600) << 16
                info.compress_type = ZIP_STORED
                archive.writestr(info, payloads[name])
        handle.flush()
        os.fsync(handle.fileno())
        _ = handle.seek(0)
        data = handle.read(limit + 1)
    if len(data) > limit:
        message = "Bundle archive exceeds its raw-byte budget"
        raise FolioError(message)
    return data


def export_workspace(workspace: Path, destination: Path) -> BundleExportReceipt:
    """Publish a create-only ZIP of all objects; concurrent source changes refuse export."""
    source = workspace.absolute()
    target = destination.absolute()
    # Normalize dot-dot aliases for containment while retaining the original paths
    # for symlink-safe directory traversal.
    if Path(os.path.normpath(target)).is_relative_to(Path(os.path.normpath(source))):
        message = "Bundle destination must be outside its source workspace"
        raise FolioError(message)
    limits = DEFAULT_ARCHIVE_LIMITS
    try:
        store = Store(source, create=False)
        observed = workspace_snapshot(source, limits)
        errors = verify_workspace(store)
        if errors:
            raise FolioError("; ".join(errors))
        manifest = BundleManifest(entries=tuple(item.entry for item in observed.objects))
        payloads = {item.entry.name: item.data for item in observed.objects}
        payloads[MANIFEST_NAME] = canonical_bundle_bytes(manifest)
        if (
            len(payloads[MANIFEST_NAME]) > limits.max_member_bytes
            or sum(map(len, payloads.values())) > limits.max_total_bytes
        ):
            message = "Bundle manifest exceeds the archive expansion budget"
            raise FolioError(message)
        with directory_handle(target.parent) as parent:
            require_absent(parent, target.name)
            pending = f".folio-bundle-{uuid4().hex}.tmp"
            descriptor = os.open(
                pending,
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                mode=0o600,
                dir_fd=parent,
            )
            published = False
            try:
                with remove_pending(parent, pending):
                    data = _archive_bytes(descriptor, payloads, limits.max_archive_bytes)
                    if workspace_snapshot(source, limits) != observed:
                        message = "Workspace changed during bundle export"
                        raise FolioError(message)
                    check_parent(target.parent, parent)
                    os.link(
                        pending,
                        target.name,
                        src_dir_fd=parent,
                        dst_dir_fd=parent,
                        follow_symlinks=False,
                    )
                    published = True
                os.fsync(parent)
            except OSError as error:
                if published:
                    raise BundleExportPublicationError(target) from error
                raise
        return BundleExportReceipt(
            bundle_path=target,
            bundle_sha256=hashlib.sha256(data).hexdigest(),
            archive_bytes=len(data),
            manifest=manifest,
            workspace=source,
        )
    except (OSError, ValidationError) as error:
        message = f"Bundle export failed: {error}"
        raise FolioError(message) from error
