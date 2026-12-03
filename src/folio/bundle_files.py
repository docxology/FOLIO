"""Bounded, read-only workspace inventory and safe directory handles."""

import hashlib
import os
import stat
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pydantic import ValidationError

from folio.archive_safety import ArchiveLimits
from folio.bundle_models import BundleEntry
from folio.contracts import FolioError

AREAS: Final = ("sources", "texts", "records")
DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@dataclass(frozen=True, slots=True)
class FileVersion:
    """Detect replacement or changes during an observation."""

    device: int
    inode: int
    size: int
    modified_ns: int
    changed_ns: int

    @classmethod
    def from_stat(cls, value: os.stat_result) -> Self:
        """Capture inode identity and nanosecond change indicators."""
        return cls(value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


@dataclass(frozen=True, slots=True)
class WorkspaceObject:
    """Bind one manifest entry to its observed version and payload."""

    entry: BundleEntry
    version: FileVersion
    data: bytes


@dataclass(frozen=True, slots=True)
class WorkspaceSnapshot:
    """A bounded observation, rather than a filesystem snapshot or write lock."""

    objects: tuple[WorkspaceObject, ...]
    directories: tuple[FileVersion, ...]


@contextmanager
def directory_handle(path: Path) -> Generator[int]:
    """Open every absolute path component without following symlinks."""
    absolute = path.absolute()
    descriptor = os.open(absolute.anchor, DIRECTORY_FLAGS)
    try:
        for part in absolute.parts[1:]:
            child = os.open(part, DIRECTORY_FLAGS, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def require_absent(directory: int, name: str) -> None:
    """Refuse occupied targets, including dangling symlinks."""
    try:
        _ = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    message = "Bundle destination already exists"
    raise FolioError(message)


def directory_names(directory: int) -> tuple[str, ...]:
    """List names through the already protected directory descriptor."""
    with os.scandir(directory) as entries:
        return tuple(sorted(entry.name for entry in entries))


def check_parent(path: Path, descriptor: int) -> None:
    """Refuse publication if the named parent no longer denotes the held directory."""
    with directory_handle(path) as current:
        before = os.fstat(descriptor)
        after = os.fstat(current)
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            message = "Bundle destination parent changed during the operation"
            raise FolioError(message)


def read_regular(directory: int, name: str, limit: int) -> tuple[bytes, FileVersion]:
    """Read a bounded regular file and detect changes during that read."""
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(descriptor, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            message = "Bundle input must be a regular file within its byte budget"
            raise FolioError(message)
        data = handle.read(limit + 1)
        version = FileVersion.from_stat(before)
        if (
            len(data) > limit
            or len(data) != before.st_size
            or version != FileVersion.from_stat(os.fstat(handle.fileno()))
        ):
            message = "Bundle input changed while reading or exceeded its byte budget"
            raise FolioError(message)
        return data, version


def workspace_snapshot(workspace: Path, limits: ArchiveLimits) -> WorkspaceSnapshot:
    """Read every object and refuse unknown entries, corruption and symlinks."""
    objects: list[WorkspaceObject] = []
    directories: list[FileVersion] = []
    total = 0
    with directory_handle(workspace) as root:
        if set(directory_names(root)) != set(AREAS):
            message = "Workspace contains unknown entries or missing storage areas"
            raise FolioError(message)
        directories.append(FileVersion.from_stat(os.fstat(root)))
        for area in sorted(AREAS):
            directory = os.open(area, DIRECTORY_FLAGS, dir_fd=root)
            try:
                before = FileVersion.from_stat(os.fstat(directory))
                directories.append(before)
                for name in directory_names(directory):
                    if len(objects) + 1 >= limits.max_members:
                        message = "Workspace object count exceeds the bundle budget"
                        raise FolioError(message)
                    data, version = read_regular(directory, name, limits.max_member_bytes)
                    digest = hashlib.sha256(data).hexdigest()
                    try:
                        entry = BundleEntry(name=f"{area}/{name}", sha256=digest, size=len(data))
                    except ValidationError as error:
                        message = "Workspace object has an invalid name or SHA-256"
                        raise FolioError(message) from error
                    total += len(data)
                    if total > limits.max_total_bytes:
                        message = "Workspace bytes exceed the bundle expansion budget"
                        raise FolioError(message)
                    objects.append(WorkspaceObject(entry, version, data))
                if before != FileVersion.from_stat(os.fstat(directory)):
                    message = "Workspace storage area changed during observation"
                    raise FolioError(message)
            finally:
                os.close(directory)
        if directories[0] != FileVersion.from_stat(os.fstat(root)):
            message = "Workspace changed during observation"
            raise FolioError(message)
    return WorkspaceSnapshot(tuple(objects), tuple(directories))
