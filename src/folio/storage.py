"""Verified, append-only content storage with symlink-safe publication."""

import errno
import hashlib
import os
import stat
from collections.abc import Generator, Iterator
from contextlib import contextmanager, suppress
from dataclasses import InitVar, dataclass, field
from pathlib import Path
from typing import Final, Literal
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from folio.contracts import FolioError, Hash, Record, canonical_bytes

type BlobArea = Literal["sources", "texts"]
type Area = Literal["sources", "texts", "records"]
_AREAS: Final[tuple[Area, ...]] = ("sources", "texts", "records")
_HASH: Final = TypeAdapter(Hash)
_BLOB_AREA: Final = TypeAdapter(BlobArea)
_DIRECTORY_FLAGS: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def digest_filename(value: Hash) -> Hash:
    """Admit only a canonical SHA-256 name before resolving an object path."""
    try:
        return _HASH.validate_python(value, strict=True)
    except ValidationError as error:
        message = "Invalid SHA-256 identifier"
        raise FolioError(message) from error


@contextmanager
def remove_pending(directory: int, name: str) -> Generator[None]:
    """Unlink a private pending name on every exit without masking the original failure.

    A failed body keeps its own exception even if cleanup also fails; a successful
    body still reports a cleanup failure, because a leftover pending name would later
    surface as an invalid object name during verification.
    """
    try:
        yield
    except BaseException:
        with suppress(OSError):
            os.unlink(name, dir_fd=directory)
        raise
    os.unlink(name, dir_fd=directory)


def _names(directory: int) -> tuple[str, ...]:
    with os.scandir(directory) as entries:
        return tuple(sorted(entry.name for entry in entries))


@dataclass(frozen=True, slots=True)
class Store:
    """Own immutable blobs; every operation reopens protected directory handles."""

    workspace: Path
    create: InitVar[bool] = field(default=True, kw_only=True)

    def __post_init__(self, create: bool) -> None:
        """Create storage directories without traversing symlinks."""
        object.__setattr__(self, "workspace", self.workspace.absolute())
        for area in _AREAS:
            with self._directory(area, create=create):
                continue

    @contextmanager
    def _directory(self, area: Area, *, create: bool = False) -> Generator[int]:
        descriptor = os.open(self.workspace.anchor, _DIRECTORY_FLAGS)
        try:
            for part in (*self.workspace.parts[1:], area):
                if create:
                    with suppress(FileExistsError):
                        os.mkdir(part, mode=0o700, dir_fd=descriptor)
                child = os.open(part, _DIRECTORY_FLAGS, dir_fd=descriptor)
                os.close(descriptor)
                descriptor = child
            yield descriptor
        except OSError as error:
            message = f"Storage directory unavailable: {area}: {error.strerror}"
            if error.errno in {errno.ENOTDIR, errno.ELOOP}:
                # A symbolic link in the workspace path is refused, never followed.
                message += (
                    ". The workspace path may contain a symbolic link; pass its physical path"
                )
            raise FolioError(message) from error
        finally:
            os.close(descriptor)

    def _read(self, directory: int, digest: Hash) -> bytes:
        descriptor = os.open(
            digest_filename(digest), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        with os.fdopen(descriptor, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                message = f"Stored object is not a regular file: {digest}"
                raise FolioError(message)
            data = handle.read()
        if hashlib.sha256(data).hexdigest() != digest:
            message = f"Stored object failed SHA-256 verification: {digest}"
            raise FolioError(message)
        return data

    def _put(self, data: bytes, area: Area) -> Hash:
        digest = hashlib.sha256(data).hexdigest()
        with self._directory(area) as directory:
            pending = f".pending-{uuid4().hex}"
            descriptor = os.open(
                pending,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                mode=0o600,
                dir_fd=directory,
            )
            with remove_pending(directory, pending):
                with os.fdopen(descriptor, "wb") as handle:
                    _ = handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                try:
                    os.link(
                        pending,
                        digest,
                        src_dir_fd=directory,
                        dst_dir_fd=directory,
                        follow_symlinks=False,
                    )
                except FileExistsError:
                    if self._read(directory, digest) != data:
                        message = f"Existing object differs: {digest}"
                        raise FolioError(message) from None
            os.fsync(directory)
        return digest

    def put_blob(self, data: bytes, *, area: BlobArea) -> Hash:
        """Publish bytes atomically, preserving and checking an existing object."""
        try:
            checked_area = _BLOB_AREA.validate_python(area, strict=True)
        except ValidationError as error:
            message = "Invalid blob area"
            raise FolioError(message) from error
        return self._put(data, checked_area)

    def read_blob(self, digest: Hash, *, area: BlobArea) -> bytes:
        """Read bytes only after checking their name and actual content hash."""
        try:
            checked_area = _BLOB_AREA.validate_python(area, strict=True)
        except ValidationError as error:
            message = "Invalid blob area"
            raise FolioError(message) from error
        with self._directory(checked_area) as directory:
            return self._read(directory, digest)

    def put_record(self, record: Record) -> Hash:
        """Publish the canonical JSON of an immutable typed record."""
        return self._put(canonical_bytes(record), "records")

    def get_record[T: Record](self, digest: Hash, model: type[T]) -> T:
        """Read and parse a canonical record of the requested closed schema."""
        with self._directory("records") as directory:
            data = self._read(directory, digest)
        try:
            record = model.model_validate_json(data)
        except ValidationError as error:
            message = f"Invalid {model.__name__} record: {digest}"
            raise FolioError(message) from error
        if canonical_bytes(record) != data:
            message = f"Record is not canonical JSON: {digest}"
            raise FolioError(message)
        return record

    def iter_record_bytes(self) -> Iterator[tuple[Hash, bytes]]:
        """Yield verified record bytes in stable identity order."""
        with self._directory("records") as directory:
            for name in _names(directory):
                digest = digest_filename(name)
                yield digest, self._read(directory, digest)

    def verify_files(self) -> tuple[str, ...]:
        """Collect integrity failures across all areas without hiding peers."""
        errors: list[str] = []
        for area in _AREAS:
            try:
                with self._directory(area) as directory:
                    for name in _names(directory):
                        try:
                            _ = self._read(directory, name)
                        except (FolioError, OSError) as error:
                            errors.append(f"{area}/{name}: {error}")
            except FolioError as error:
                errors.append(str(error))
        return tuple(errors)
