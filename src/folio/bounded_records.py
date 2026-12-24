"""Admit a read-only record graph before opening any object body."""

import hashlib
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from folio.bounded_lru import BoundedLru
from folio.bundle_files import FileVersion, directory_handle, read_regular
from folio.contracts import FolioError, Hash, canonical_bytes
from folio.record_types import AnyRecord, parse_record
from folio.source_objects import ObjectReadBudgetError, ObjectReadLimits
from folio.storage import Store, digest_filename

RECORD_COUNT_LIMIT: Final = 10_000
RECORD_READ_LIMITS: Final = ObjectReadLimits(
    object_bytes=16 * 1024 * 1024, total_bytes=64 * 1024 * 1024
)

type RecordSnapshotKey = tuple[str, int, int]


@dataclass(frozen=True, slots=True)
class RecordSnapshot:
    """Parsed canonical records bound to the exact file versions they were read from."""

    versions: Mapping[Hash, FileVersion]
    records: Mapping[Hash, AnyRecord]


type RecordSnapshotCache = BoundedLru[RecordSnapshotKey, RecordSnapshot]


def admit_record_append(
    retained: Mapping[Hash, AnyRecord],
    candidates: tuple[AnyRecord, ...],
    *,
    max_records: int | None = None,
) -> None:
    """Keep an append within the bounded reader's budget before publishing any objects."""
    limit = RECORD_COUNT_LIMIT if max_records is None else max_records
    new_sizes: dict[Hash, int] = {}
    for record in candidates:
        data = canonical_bytes(record)
        identity = hashlib.sha256(data).hexdigest()
        if identity not in retained:
            new_sizes[identity] = len(data)
    if not new_sizes:
        return
    if len(retained) + len(new_sizes) > limit:
        message = f"Workspace records exceed the input limit ({limit})"
        raise FolioError(message)
    total = sum(len(canonical_bytes(record)) for record in retained.values())
    for identity, size in new_sizes.items():
        if size > RECORD_READ_LIMITS.object_bytes:
            limit = RECORD_READ_LIMITS.object_bytes
            message = f"Record {identity} exceeds the read byte limit ({limit})"
            raise ObjectReadBudgetError(message)
        if total + size > RECORD_READ_LIMITS.total_bytes:
            limit = RECORD_READ_LIMITS.total_bytes
            message = f"Appending {identity} exceeds the aggregate read byte limit ({limit})"
            raise ObjectReadBudgetError(message)
        total += size


def _preflight(directory: int, max_records: int) -> Mapping[Hash, FileVersion]:
    """Check every admitted name and declared size with bounded enumeration."""
    admitted: dict[Hash, FileVersion] = {}
    total = 0
    with os.scandir(directory) as entries:
        for entry in entries:
            if len(admitted) >= max_records:
                message = f"Workspace records exceed the input limit ({max_records})"
                raise FolioError(message)
            identity = digest_filename(entry.name)
            metadata = entry.stat(follow_symlinks=False)
            if not stat.S_ISREG(metadata.st_mode):
                message = f"Stored record is not a regular file: {identity}"
                raise FolioError(message)
            total = RECORD_READ_LIMITS.admit(total, metadata.st_size)
            admitted[identity] = FileVersion.from_stat(metadata)
    return admitted


def _read_record(directory: int, identity: Hash, expected: FileVersion) -> AnyRecord:
    data, version = read_regular(directory, identity, expected.size)
    if version != expected:
        message = f"Stored record changed during bounded observation: {identity}"
        raise FolioError(message)
    if hashlib.sha256(data).hexdigest() != identity:
        message = f"Stored object failed SHA-256 verification: {identity}"
        raise FolioError(message)
    record = parse_record(data)
    if canonical_bytes(record) != data:
        message = f"Noncanonical record: {identity}"
        raise FolioError(message)
    return record


def load_bounded_records(
    store: Store, max_records: int, *, cache: RecordSnapshotCache | None = None
) -> Mapping[Hash, AnyRecord]:
    """Load exact canonical records without reading any source or text blobs.

    With a cache, a parsed record is reused only when its name, device, inode, size,
    modification and change times all equal the earlier verified read. Every other
    admitted file is read, hashed, parsed and checked for canonical bytes again.
    """
    path = store.workspace / "records"
    records: dict[Hash, AnyRecord] = {}
    with directory_handle(path) as directory:
        status = os.fstat(directory)
        before = FileVersion.from_stat(status)
        key: RecordSnapshotKey = (str(path), status.st_dev, status.st_ino)
        previous = cache.get(key) if cache is not None else None
        admitted = _preflight(directory, max_records)
        for identity in sorted(admitted):
            expected = admitted[identity]
            if previous is not None and previous.versions.get(identity) == expected:
                records[identity] = previous.records[identity]
                continue
            records[identity] = _read_record(directory, identity, expected)
        with directory_handle(path) as current:
            if before != FileVersion.from_stat(os.fstat(current)):
                message = "Workspace records directory changed during bounded observation"
                raise FolioError(message)
    if cache is not None:
        snapshot = RecordSnapshot(
            versions=MappingProxyType(dict(admitted)),
            records=MappingProxyType(dict(records)),
        )
        _ = cache.put(key, snapshot, sum(version.size for version in admitted.values()))
    return records
