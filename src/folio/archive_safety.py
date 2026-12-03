"""Shared bounded ZIP inspection; no archive member is extracted to a path."""

import stat
import zlib
from dataclasses import dataclass
from typing import Final, Never
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from folio.contracts import FolioError


@dataclass(frozen=True, slots=True)
class ArchiveLimits:
    """Resource budgets shared by document packages and workspace bundles."""

    max_archive_bytes: int = 32 * 1024 * 1024
    max_members: int = 4096
    max_member_bytes: int = 16 * 1024 * 1024
    max_total_bytes: int = 64 * 1024 * 1024
    max_ratio: int = 200

    def __post_init__(self) -> None:
        """Require meaningful finite positive budgets."""
        if (
            min(
                self.max_archive_bytes,
                self.max_members,
                self.max_member_bytes,
                self.max_total_bytes,
                self.max_ratio,
            )
            <= 0
        ):
            reject_archive("Archive limits must be positive")


@dataclass(frozen=True, slots=True)
class ArchiveMember:
    """A validated member identity tied to its original central-directory index."""

    name: str
    index: int
    compressed_size: int
    size: int
    compression: int
    is_directory: bool


DEFAULT_ARCHIVE_LIMITS: Final = ArchiveLimits()
_MAX_NAME_BYTES: Final = 512


def reject_archive(message: str) -> Never:
    """Raise the common typed boundary error for invalid package data."""
    raise FolioError(message)


def inspect_archive(archive: ZipFile, *, limits: ArchiveLimits) -> tuple[ArchiveMember, ...]:
    """Reject unsafe names, ambiguous entries and exceeded declared expansion budgets."""
    infos = archive.infolist()
    if len(infos) > limits.max_members:
        reject_archive("Archive member count exceeds its budget")
    seen: set[str] = set()
    total = 0
    members: list[ArchiveMember] = []
    for index, info in enumerate(infos):
        name = info.filename
        parts = name.removesuffix("/").split("/")
        if (
            not name
            or name != info.orig_filename
            or len(name.encode("utf-8")) > _MAX_NAME_BYTES
            or "\\" in name
            or "\x00" in name
            or any(part in {"", ".", ".."} or ":" in part for part in parts)
        ):
            reject_archive("Archive contains an unsafe member name")
        normalized = name.removesuffix("/").casefold()
        if normalized in seen:
            reject_archive("Archive contains duplicate or ambiguous member names")
        seen.add(normalized)
        mode = stat.S_IFMT(info.external_attr >> 16)
        expected = stat.S_IFDIR if info.is_dir() else stat.S_IFREG
        total += info.file_size
        checks = (
            (mode not in {0, expected}, "Archive contains a symlink or nonregular member"),
            (bool(info.flag_bits & 1), "Encrypted archive members are unsupported"),
            (
                info.compress_type not in {ZIP_STORED, ZIP_DEFLATED},
                "Archive compression method is unsupported",
            ),
            (min(info.file_size, info.compress_size) < 0, "Archive member has an invalid size"),
            (info.is_dir() and info.file_size != 0, "Archive directory carries file data"),
            (
                info.file_size > limits.max_member_bytes or total > limits.max_total_bytes,
                "Archive declared expansion exceeds its budget",
            ),
            (
                info.file_size > limits.max_ratio * max(1, info.compress_size),
                "Archive compression ratio exceeds its budget",
            ),
        )
        for invalid, message in checks:
            if invalid:
                reject_archive(message)
        members.append(
            ArchiveMember(
                name=name,
                index=index,
                compressed_size=info.compress_size,
                size=info.file_size,
                compression=info.compress_type,
                is_directory=info.is_dir(),
            )
        )
    return tuple(members)


def read_member_bounded(archive: ZipFile, member: ArchiveMember, *, max_bytes: int) -> bytes:
    """Read at most one bounded member; callers track the cumulative actual-byte budget."""
    if max_bytes < 0 or member.size > max_bytes or member.is_directory:
        reject_archive("Archive member exceeds the read budget or is a directory")
    infos = archive.infolist()
    if not 0 <= member.index < len(infos):
        reject_archive("Archive member index is unavailable")
    info = infos[member.index]
    if (info.filename, info.file_size, info.compress_size, info.compress_type) != (
        member.name,
        member.size,
        member.compressed_size,
        member.compression,
    ):
        reject_archive("Archive member metadata changed after inspection")
    try:
        with archive.open(info) as handle:
            data = handle.read(max_bytes + 1)
    except (BadZipFile, RuntimeError, NotImplementedError, zlib.error) as error:
        message = "Archive member could not be decoded or verified"
        raise FolioError(message) from error
    if len(data) > max_bytes or len(data) != member.size:
        reject_archive("Archive member actual size disagrees with its bounded manifest")
    return data
