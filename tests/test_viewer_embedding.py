"""Hostile source text cannot leave the data elements of exported offline HTML."""

import json
import re
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import pytest

from folio import viewer_payload
from folio.contracts import FolioError, Record
from folio.inquiry_report_models import InquiryInspection
from folio.operator_dashboard import OPERATOR_SCRIPTS, OperatorSnapshot, build_operator_dashboard
from folio.viewer import build_offline_viewer
from folio.viewer_payload import VIEWER_SCRIPTS, embedded_json, inline_assets
from folio.viewer_supplement import ViewerSupplement
from tests.viewer_fixtures import ExportHTML, viewer_fixture

HOSTILE = (
    "Exact </SCRIPT >\r\n<!--<script>alert(1)</script>--> "
    "</style><img src=x onerror=alert(2)> &amp; &lt;"
    "\u2028line\u2029paragraph 🚀 \x00end"
)
_SEQUENCES = ("</script", "</style", "<!--", "-->", "<script", "<img", "\u2028", "\u2029")


class _Note(Record):
    text: str


def _data_elements(html: str) -> tuple[str, ...]:
    """Return the raw contents between the template's data delimiters."""
    data = re.search(
        r'<script (?:id="folio-data" type="application/json"|type="application/json" id="folio-operator-data")>(.*?)</script>',  # noqa: E501
        html,
        re.DOTALL,
    )
    supplement = re.search(r'<div id="folio-supplement" hidden>(.*?)</div>', html, re.DOTALL)
    return tuple(match.group(1) for match in (data, supplement) if match is not None)


def _assert_inert(html: str, parsed: ExportHTML, data: tuple[str, ...]) -> None:
    for content in data:
        lowered = content.lower()
        for sequence in _SEQUENCES:
            assert sequence not in lowered
        assert "&" not in content
    assert len(parsed.scripts) == 2
    assert [tag for tag, _ in parsed.elements].count("script") == 2
    assert [tag for tag, _ in parsed.elements].count("img") == 0
    assert html.lower().count("</script") == 2
    assert "\u2028" not in html
    assert "\u2029" not in html


def _root(path: Path) -> Callable[[str], Path]:
    def root(_name: str) -> Path:
        return path / "folio"

    return root


@contextmanager
def _exported(tmp_path: Path, name: str) -> Generator[tuple[str, ExportHTML]]:
    store, inquiry_id = viewer_fixture(tmp_path, HOSTILE)
    before = tuple(store.iter_record_bytes())
    destination = tmp_path / name
    if name.startswith("viewer"):
        _ = build_offline_viewer(store, inquiry_id, destination)
    else:
        _ = build_operator_dashboard(store, inquiry_id, destination)
    html = destination.read_text(encoding="utf-8")
    yield html, ExportHTML(html)
    assert tuple(store.iter_record_bytes()) == before


def test_viewer_embeds_hostile_source_exactly_and_inertly(tmp_path: Path) -> None:
    with _exported(tmp_path, "viewer.html") as (html, parsed):
        data = _data_elements(html)
        assert len(data) == 2
        _assert_inert(html, parsed, data)
        inspection = InquiryInspection.model_validate_json(parsed.scripts[0])
        assert inspection.documents[0].text == HOSTILE
        assert parsed.scripts[0] == data[0]
        _ = ViewerSupplement.model_validate_json(data[1])


def test_operator_dashboard_embeds_hostile_source_exactly_and_inertly(tmp_path: Path) -> None:
    with _exported(tmp_path, "operator.html") as (html, parsed):
        data = _data_elements(html)
        assert len(data) == 1
        _assert_inert(html, parsed, data)
        snapshot = OperatorSnapshot.model_validate_json(parsed.scripts[0])
        assert snapshot.documents[0].text == HOSTILE


@pytest.mark.parametrize(
    "text",
    [
        "",
        "</script>",
        "</ScRiPt\t>",
        "<!--",
        "-->",
        "&lt;&#x3c;&amp;",
        "\u2028\u2029",
        "\\u003c already escaped",
        '"quoted" \\ backslash',
        "🚀\U0010ffff\x7f",
        HOSTILE,
    ],
)
def test_embedded_json_round_trips_exactly(text: str) -> None:
    encoded = embedded_json(_Note(text=text))
    assert not set(encoded) & {"<", ">", "&", "\u2028", "\u2029"}
    decoded = cast("dict[str, str]", json.loads(encoded))
    assert decoded["text"] == text


def test_shipped_assets_are_free_of_raw_text_terminators() -> None:
    for package, stylesheet, scripts in (
        ("viewer_assets", "viewer.css", VIEWER_SCRIPTS),
        ("operator_assets", "operator.css", OPERATOR_SCRIPTS),
    ):
        css, javascript = inline_assets(package, stylesheet, scripts)
        assert css
        assert javascript.count("\n") >= len(scripts) - 1


@pytest.mark.parametrize(
    ("stylesheet", "script"),
    [
        ("body{}", "const a = '</script>';"),
        ("body{}", "const a = '</SCRIPT';"),
        ("body{}", "// <!-- legacy comment"),
        ("body{content:'</style>'}", "const a = 1;"),
        ("body{}", "const a = '</StYlE';"),
    ],
)
def test_inline_asset_guard_refuses_raw_text_terminators(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stylesheet: str, script: str
) -> None:
    package = tmp_path / "folio" / "hostile_assets"
    package.mkdir(parents=True)
    _ = (package / "hostile.css").write_text(stylesheet, encoding="utf-8")
    _ = (package / "hostile.js").write_text(script, encoding="utf-8")
    monkeypatch.setattr(viewer_payload, "files", _root(tmp_path))
    with pytest.raises(FolioError, match="raw-text terminator"):
        _ = inline_assets("hostile_assets", "hostile.css", ("hostile.js",))


def test_inline_asset_guard_accepts_ordinary_comparisons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "folio" / "plain_assets"
    package.mkdir(parents=True)
    _ = (package / "plain.css").write_text("a > b {}", encoding="utf-8")
    _ = (package / "one.js").write_text("const a = 1 < 2;", encoding="utf-8")
    _ = (package / "two.js").write_text("const b = '<p>';", encoding="utf-8")
    monkeypatch.setattr(viewer_payload, "files", _root(tmp_path))
    css, javascript = inline_assets("plain_assets", "plain.css", ("one.js", "two.js"))
    assert css == "a > b {}"
    assert javascript == "const a = 1 < 2;\nconst b = '<p>';"
