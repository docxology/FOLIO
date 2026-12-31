"""Check the repository's published license and API entry points."""

import tomllib
from datetime import date
from pathlib import Path

from pydantic import JsonValue, TypeAdapter

from folio import __version__

_ROOT = Path(__file__).resolve().parents[1]


def test_codemeta_points_to_the_proprietary_license() -> None:
    metadata = TypeAdapter(dict[str, JsonValue])
    codemeta = metadata.validate_json((_ROOT / "codemeta.json").read_bytes())
    manifest = metadata.validate_python(
        tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    )
    project = manifest["project"]
    assert isinstance(project, dict)
    citation = (_ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines()
    terms = (_ROOT / "LICENSE").read_text(encoding="utf-8")

    assert "All rights reserved" in terms
    assert "FOLIO software is proprietary" in terms
    assert project["license"] == "LicenseRef-Proprietary"
    assert not any(line.startswith("license:") for line in citation)
    assert codemeta["license"] == f"{codemeta['codeRepository']}/blob/main/LICENSE"
    assert f'license-url: "{codemeta["license"]}"' in citation


def test_api_index_connects_python_and_cli_verification() -> None:
    api = _ROOT / "docs" / "api"
    index = (api / "index.md").read_text(encoding="utf-8")
    assert "verify_workspace(store)" in index
    assert "`folio verify`" in index
    for target in ("python.md", "../api.md"):
        assert f"]({target})" in index
        assert (api / target).is_file()


def test_development_version_and_study_citation() -> None:
    version = __version__
    assert date.fromisoformat(version.replace(".", "-")).strftime("%Y.%m.%d") == version
    metadata = TypeAdapter(dict[str, JsonValue])
    current = metadata.validate_json((_ROOT / "codemeta.json").read_bytes())
    assert current["version"] == version
    assert {"dateCreated", "datePublished", "doi"}.isdisjoint(current)
    assert f'version = "{version}"' in (_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    summary = (_ROOT / "docs/manuscript/config.yaml").read_text(encoding="utf-8")
    assert f'  version: "{version}"' in summary
    assert f'  intended_version: "{version}"' in summary
    assert '  release_status: "unreleased"' in summary
    assert "doi:" not in summary
    assert "FOLIO_REVISION" not in summary
    assert "FOLIO_FRONT_MATTER" not in summary
    assert f"## [{version}] (planned)" in (_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    citation = (_ROOT / "CITATION.cff").read_text(encoding="utf-8")
    archive = (_ROOT / "docs/releases/v0.3.0/CITATION.cff").read_text(encoding="utf-8")
    study = (_ROOT / "docs/manuscript/print.yaml").read_text(encoding="utf-8")
    assert f'version: "{version}"' in citation
    assert "date-released" not in citation
    assert 'version: 0.3.0\ndate-released: "2026-11-06"' in archive
    for source in (citation, archive, study):
        assert '  doi: "10.5281/zenodo.24803915"' in source
    assert "FOLIO_REVISION" in study
    assert "FOLIO_FRONT_MATTER" in study
