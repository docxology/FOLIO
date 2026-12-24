"""P3IF benchmark runners hand a resolved physical path to FOLIO storage."""

import importlib.util
import os
import subprocess
import sys
import tempfile
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol, cast

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _ROOT / "examples"


class _Workdir(Protocol):
    def resolved_temporary_directory(self, prefix: str) -> AbstractContextManager[Path]: ...


def _load_workdir() -> object:
    path = _EXAMPLES / "p3if_workdir.py"
    spec = importlib.util.spec_from_file_location("p3if_workdir", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(script: str, tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    real = tmp_path / f"real-{script}"
    real.mkdir()
    alias = tmp_path / f"alias-{script}"
    alias.symlink_to(real, target_is_directory=True)
    return subprocess.run(  # noqa: S603
        [sys.executable, str(_EXAMPLES / script), *args],
        capture_output=True,
        check=False,
        env={**os.environ, "TMPDIR": str(alias)},
        text=True,
        timeout=120,
    )


def test_the_shared_temp_directory_resolves_a_symlinked_platform_tempdir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    monkeypatch.setenv("TMPDIR", str(alias))
    monkeypatch.setattr(tempfile, "tempdir", None)
    workdir = cast("_Workdir", _load_workdir())
    with workdir.resolved_temporary_directory("folio-test-") as directory:
        assert directory == directory.resolve()
        assert directory.parent == real.resolve()


def test_replay_runner_completes_when_the_platform_tempdir_is_a_symlink(tmp_path: Path) -> None:
    output = tmp_path / "replay.json"
    completed = _run(
        "benchmark_p3if_replay.py", tmp_path, "--samples", "1", "--output", str(output)
    )
    assert completed.returncode == 0, completed.stderr
    assert output.is_file()


def test_navigation_runner_checks_when_the_platform_tempdir_is_a_symlink(tmp_path: Path) -> None:
    completed = _run("benchmark_p3if_navigation.py", tmp_path, "--check")
    assert completed.returncode == 0, completed.stderr
