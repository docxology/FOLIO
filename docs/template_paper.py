# ruff: noqa: INP001
"""Run the pinned Template PDF renderer in its isolated dependency environment."""

from __future__ import annotations

import importlib
import shutil
import sys
import tomllib
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

if TYPE_CHECKING:
    from collections.abc import Callable

PYPDF_PACKAGE = "pypdf"


def _require_locked_pdf_writer(template: Path) -> None:
    lock = tomllib.loads((template / "uv.lock").read_text(encoding="utf-8"))
    expected = next(
        package["version"] for package in lock["package"] if package["name"] == PYPDF_PACKAGE
    )
    if version(PYPDF_PACKAGE) != expected:
        message = f"Template requires the pinned PDF writer {PYPDF_PACKAGE}=={expected}"
        raise SystemExit(message)


def _compact_cover_author_lines(
    native: Callable[[dict[str, object]], list[str]], config: dict[str, object]
) -> list[str]:
    """Lay out the renderer's escaped author and identifier text on one row."""
    lines = native(config)
    fields = [
        line.removesuffix(r"\par}").replace("ORCID: ", "ORCID ").replace("DOI: ", "DOI ") + "}"
        for line in lines
        if line.endswith(r"\par}")
    ]
    return [r"\enspace\textperiodcentered\enspace ".join(fields) + r"\par"] if fields else lines


def _main() -> None:
    template, project, output = map(Path, sys.argv[1:4])
    revision = sys.argv[4]
    _require_locked_pdf_writer(template)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    verifier = importlib.import_module("check_manuscript_pdf")
    sys.path.insert(0, str(template))
    rendering = importlib.import_module("infrastructure.rendering")
    config_module = importlib.import_module("infrastructure.rendering.config")
    title_page = importlib.import_module("infrastructure.rendering._pdf_title_page")

    manuscript = project / "manuscript"
    native_output = project / "output"
    config = config_module.RenderingConfig(
        manuscript_dir=str(manuscript),
        output_dir=str(native_output),
        pdf_dir=str(native_output / "pdf"),
        figures_dir=str(native_output / "figures"),
    )
    manager = rendering.RenderManager(config=config)
    sources = sorted(path for path in manuscript.rglob("*.md") if path.name != "preamble.md")
    # Only replace the author layout used by the pinned paper cover. Native escaping
    # and DOI link handling still come from Template's author formatter.
    formatter_name = "_paper_cover_author_lines"
    compact_cover = partial(_compact_cover_author_lines, getattr(title_page, formatter_name))
    with patch.object(title_page, formatter_name, compact_cover):
        paper = manager.render_combined_pdf(sources, manuscript, "FOLIO")
    try:
        verifier.check_manuscript(Path(paper), revision)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    shutil.copyfile(paper, output / "FOLIO-Manuscript.pdf")


if __name__ == "__main__":
    _main()
