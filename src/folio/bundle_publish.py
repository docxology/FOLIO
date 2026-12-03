"""Native atomic directory publication that never replaces an existing name."""

import ctypes
import errno
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

from folio.bundle_models import BundlePublicationError
from folio.contracts import FolioError

if TYPE_CHECKING:
    from collections.abc import Callable

_LIBC: Final = ctypes.CDLL(None, use_errno=True)


class _Rename(Protocol):
    """The native signature configured before crossing the libc boundary."""

    def __call__(
        self, parent: int, source: bytes, target_parent: int, destination: bytes, flag: int
    ) -> int: ...


def _call_native(rename: _Rename, arguments: tuple[int, bytes, int, bytes, int]) -> int:
    """Marshal the exact five C operands through their configured typed signature."""
    return rename(*arguments)


def _rename_darwin(parent: int, source: bytes, destination: bytes) -> int:
    rename = _LIBC.renameatx_np
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    return _call_native(rename, (parent, source, parent, destination, 0x00000004))


def _rename_linux(parent: int, source: bytes, destination: bytes) -> int:
    rename = _LIBC.renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    return _call_native(rename, (parent, source, parent, destination, 1))


def publish_directory(parent: int, source: str, destination: str) -> None:
    """Use macOS RENAME_EXCL or Linux RENAME_NOREPLACE; refuse unsupported hosts."""
    implementations: dict[str, Callable[[int, bytes, bytes], int]] = {
        "darwin": _rename_darwin,
        "linux": _rename_linux,
    }
    rename = implementations.get(sys.platform)
    if rename is None:
        message = "Atomic nonreplacing directory publication is unsupported on this platform"
        raise FolioError(message)
    try:
        result = rename(parent, os.fsencode(source), os.fsencode(destination))
    except AttributeError as error:
        message = "Native nonreplacing directory publication is unavailable"
        raise FolioError(message) from error
    if result != 0:
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            message = "Bundle destination already exists"
            raise FolioError(message)
        raise OSError(code, os.strerror(code))
    try:
        os.fsync(parent)
    except OSError as error:
        raise BundlePublicationError(Path(destination)) from error
