"""Read-only inquiry export with atomic create-only HTML publication."""

import hashlib
import os
from pathlib import Path
from typing import Final
from uuid import uuid4

from folio.bundle_files import directory_handle
from folio.contracts import FolioError, Hash
from folio.inquiry_report import inspect_inquiry
from folio.storage import Store, remove_pending
from folio.viewer_models import ViewerLimits, ViewerReceipt
from folio.viewer_payload import viewer_html

DEFAULT_VIEWER_LIMITS: Final = ViewerLimits()


class OfflinePublicationError(FolioError):
    """The HTML was published, but synchronization of its directory failed."""

    destination: Path

    def __init__(self, destination: Path) -> None:
        """Identify the HTML that was already linked at its new path."""
        self.destination = destination
        super().__init__(
            f"Offline HTML was published to {destination}, but durability is unverified"
        )


def publish_offline_html(destination: Path, data: bytes) -> None:
    """Link a fully flushed temporary into a new name, never replacing a target."""
    with directory_handle(destination.parent) as parent:
        temporary = f".folio-viewer-{uuid4().hex}"
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=0o600,
            dir_fd=parent,
        )
        published = False
        try:
            with remove_pending(parent, temporary):
                with os.fdopen(descriptor, "wb") as handle:
                    _ = handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                try:
                    os.link(
                        temporary,
                        destination.name,
                        src_dir_fd=parent,
                        dst_dir_fd=parent,
                        follow_symlinks=False,
                    )
                except FileExistsError as error:
                    message = "Offline viewer destination already exists; choose a new output path"
                    raise FolioError(message) from error
                published = True
            os.fsync(parent)
        except OSError as error:
            if published:
                raise OfflinePublicationError(destination) from error
            raise


def build_offline_viewer(
    store: Store,
    inquiry_id: Hash,
    destination: Path,
    *,
    limits: ViewerLimits = DEFAULT_VIEWER_LIMITS,
) -> ViewerReceipt:
    """Inspect actual records and export all selected data without workspace writes."""
    inspection = inspect_inquiry(store, inquiry_id)
    data = viewer_html(inspection, limits)
    output = destination.absolute()
    publish_offline_html(output, data)
    return ViewerReceipt(
        inquiry_id=inquiry_id,
        destination=output,
        bytes_written=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        document_count=len(inspection.documents),
        passage_count=len(inspection.anchors),
        cell_count=len(inspection.cells),
    )
