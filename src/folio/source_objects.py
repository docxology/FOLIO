"""Operation-owned source object observations with final identity and hash checks."""

import hashlib
import os
import stat
from dataclasses import dataclass
from typing import Final

from pydantic import ValidationError

from folio.bundle_files import FileVersion, directory_handle
from folio.contracts import FolioError, Hash, Record, canonical_bytes
from folio.source_errors import SourceUnavailableError
from folio.storage import Area, Store, digest_filename

_CHUNK_BYTES: Final = 64 * 1024


class ObjectReadBudgetError(FolioError):
    """A bounded operation cannot admit the requested object bytes."""


@dataclass(frozen=True, slots=True)
class ObjectReadLimits:
    """Per-object and aggregate byte limits for one read operation."""

    object_bytes: int
    total_bytes: int

    def admit(self, total: int, size: int) -> int:
        """Check declared size before opening the object body."""
        if size > self.object_bytes:
            message = f"Stored object exceeds the read byte limit ({self.object_bytes})"
            raise ObjectReadBudgetError(message)
        if total + size > self.total_bytes:
            message = f"Stored objects exceed the aggregate read byte limit ({self.total_bytes})"
            raise ObjectReadBudgetError(message)
        return total + size


@dataclass(frozen=True, slots=True)
class _Observation:
    """Bind an object version to the directory in which its name was observed."""

    file: FileVersion
    directory: tuple[int, int]


class SourceObjects:
    """Track only objects used by one finite verification; never cache their bytes."""

    def __init__(self, store: Store, *, limits: ObjectReadLimits | None = None) -> None:
        """Own the used-object observation map until verification exits."""
        self.store: Store = store
        self.used: dict[tuple[Area, Hash], _Observation] = {}
        self._limits: ObjectReadLimits | None = limits
        self._read_bytes: int = 0

    def _read(self, area: Area, digest: Hash, *, retain: bool, admit: bool) -> bytes:
        name = digest_filename(digest)
        chunks: list[bytes] = []
        checksum = hashlib.sha256()
        try:
            with directory_handle(self.store.workspace / area) as directory:
                parent = os.fstat(directory)
                admitted: FileVersion | None = None
                if self._limits is not None and admit:
                    metadata = os.stat(name, dir_fd=directory, follow_symlinks=False)
                    admitted = FileVersion.from_stat(metadata)
                    self._read_bytes = self._limits.admit(self._read_bytes, admitted.size)
                descriptor = os.open(
                    name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
                )
                with os.fdopen(descriptor, "rb") as handle:
                    before = os.fstat(handle.fileno())
                    if not stat.S_ISREG(before.st_mode):
                        msg = f"Stored object is not a regular file: {digest}"
                        raise SourceUnavailableError(msg)
                    observation = _Observation(
                        FileVersion.from_stat(before), (parent.st_dev, parent.st_ino)
                    )
                    previous = self.used.get((area, digest))
                    if (admitted is not None and admitted != observation.file) or (
                        previous is not None and previous != observation
                    ):
                        msg = f"Stored object changed during source verification: {digest}"
                        raise FolioError(msg)
                    remaining = before.st_size
                    while chunk := handle.read(min(_CHUNK_BYTES, remaining + 1)):
                        remaining -= len(chunk)
                        if remaining < 0:
                            msg = f"Stored object grew during source verification: {digest}"
                            raise FolioError(msg)
                        checksum.update(chunk)
                        if retain:
                            chunks.append(chunk)
                    if remaining or observation.file != FileVersion.from_stat(
                        os.fstat(handle.fileno())
                    ):
                        msg = f"Stored object changed during source verification: {digest}"
                        raise FolioError(msg)
        except OSError as error:
            msg = f"Source object unavailable: {area}/{digest}: {error.strerror}"
            raise SourceUnavailableError(msg) from error
        if checksum.hexdigest() != digest:
            msg = f"Stored object failed SHA-256 verification: {digest}"
            raise FolioError(msg)
        self.used[(area, digest)] = observation
        return b"".join(chunks)

    def read(self, area: Area, digest: Hash) -> bytes:
        """Read original bytes after hash and stable regular-file admission."""
        return self._read(area, digest, retain=True, admit=True)

    def observe(self, area: Area, digest: Hash) -> None:
        """Admit, stream-hash and record an object under the same budget without retaining it."""
        _ = self._read(area, digest, retain=False, admit=True)

    def record[T: Record](self, digest: Hash, model: type[T]) -> T:
        """Parse a source dependency without losing its object observation."""
        data = self.read("records", digest)
        try:
            record = model.model_validate_json(data)
        except ValidationError as error:
            msg = f"Invalid {model.__name__} record: {digest}"
            raise FolioError(msg) from error
        if canonical_bytes(record) != data:
            msg = f"Record is not canonical JSON: {digest}"
            raise FolioError(msg)
        return record

    def revalidate(self) -> None:
        """Reopen and stream-hash each used object before accepting operation success."""
        for area, digest in tuple(self.used):
            _ = self._read(area, digest, retain=False, admit=False)

    def clear(self) -> None:
        """Release all operation-owned observations after verification exits."""
        self.used.clear()
