# ruff: noqa: INP001
"""Resolved temporary workspaces shared by the P3IF benchmark runners."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


@contextmanager
def resolved_temporary_directory(prefix: str) -> Iterator[Path]:
    """Yield the physical path of a fresh temporary directory.

    FOLIO storage refuses paths that traverse a symlink, and the platform
    temporary directory can itself be a symlink (for example ``/var`` on macOS).
    Resolve the path before any runner hands it to ``Store``.
    """
    with TemporaryDirectory(prefix=prefix) as temporary:
        yield Path(temporary).resolve()
