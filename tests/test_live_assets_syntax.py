"""Every packaged script parses, is served or inlined, and writes no HTML sinks."""

import re
import shutil
import subprocess
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest

from folio import live_server
from folio.operator_dashboard import OPERATOR_SCRIPTS
from folio.viewer_payload import VIEWER_SCRIPTS

_PACKAGES = ("live_assets", "operator_assets", "viewer_assets")
_SINK_PATTERNS = (
    r"\.(?:innerHTML|outerHTML)\b",
    r"\binsertAdjacentHTML\b",
    r"\bdocument\.write(?:ln)?\b",
    r"\beval\s*\(",
    r"\bnew\s+Function\b",
    r"\bset(?:Timeout|Interval)\s*\(\s*['\"`]",
    r"\bcreateContextualFragment\b",
    r"\bsrcdoc\b",
)
_SINKS = re.compile("|".join(_SINK_PATTERNS))


def _assets(suffix: str) -> tuple[tuple[str, Traversable], ...]:
    found: list[tuple[str, Traversable]] = []
    for package in _PACKAGES:
        found.extend(
            (f"{package}/{item.name}", item)
            for item in files("folio").joinpath(package).iterdir()
            if item.name.endswith(suffix)
        )
    return tuple(sorted(found, key=lambda pair: pair[0]))


_SCRIPTS = _assets(".js")


def test_every_packaged_asset_family_has_scripts() -> None:
    families = {name.split("/", 1)[0] for name, _ in _SCRIPTS}
    assert families == set(_PACKAGES)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
@pytest.mark.parametrize(("name", "asset"), _SCRIPTS, ids=[name for name, _ in _SCRIPTS])
def test_packaged_script_passes_node_syntax_check(
    tmp_path: Path, name: str, asset: Traversable
) -> None:
    node = shutil.which("node")
    assert node is not None
    copy = tmp_path / Path(name).name
    _ = copy.write_text(asset.read_text(encoding="utf-8"), encoding="utf-8")
    result = subprocess.run(  # noqa: S603
        [node, "--check", str(copy)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("name", "asset"), _SCRIPTS, ids=[name for name, _ in _SCRIPTS])
def test_packaged_script_writes_text_not_markup(name: str, asset: Traversable) -> None:
    source = asset.read_text(encoding="utf-8")
    assert _SINKS.search(source) is None, name
    assert re.search(r"</(?:script|style)|<!--", source, re.IGNORECASE) is None, name


def test_every_live_asset_is_allow_listed_and_every_entry_exists() -> None:
    served = {name for name, _ in live_server._STATIC.values()}  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
    packaged = {
        item.name for item in files("folio").joinpath("live_assets").iterdir() if item.is_file()
    }
    assert served == packaged


def test_every_offline_script_is_inlined() -> None:
    for package, scripts in (
        ("viewer_assets", VIEWER_SCRIPTS),
        ("operator_assets", OPERATOR_SCRIPTS),
    ):
        packaged = {
            item.name
            for item in files("folio").joinpath(package).iterdir()
            if item.name.endswith(".js")
        }
        assert set(scripts) == packaged
        assert len(scripts) == len(set(scripts))
