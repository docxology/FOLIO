"""Offline export boundaries exercised against actual immutable workspaces."""

import base64
import hashlib
import os
import stat
from pathlib import Path
from typing import Literal, assert_never

import pytest

from folio.contracts import FolioError
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import InquiryInspection
from folio.viewer import OfflinePublicationError, build_offline_viewer
from folio.viewer_models import ViewerLimits
from tests.viewer_fixtures import ExportHTML, add_viewer_assessment, viewer_fixture


def test_export_retains_real_assessment_and_source_when_inquiry_is_rendered(tmp_path: Path) -> None:
    # Given
    text = "first\r\nsecond \u03b2"
    store, inquiry_id = viewer_fixture(tmp_path, text)
    inquiry = store.get_record(inquiry_id, InquiryObject)
    assessment_id = add_viewer_assessment(store, inquiry)
    original_records = tuple(store.iter_record_bytes())
    output = tmp_path / "report.html"
    # When
    receipt = build_offline_viewer(store, inquiry_id, output)
    # Then
    data = output.read_bytes()
    parsed = ExportHTML(data.decode("utf-8"))
    embedded = InquiryInspection.model_validate_json(parsed.scripts[0])
    assert embedded.documents[0].text == text
    assert assessment_id in {item.id for item in embedded.records}
    assert embedded.cells[0].assessments[0].stance == "mixed"
    assert (receipt.bytes_written, receipt.sha256) == (len(data), hashlib.sha256(data).hexdigest())
    assert tuple(store.iter_record_bytes()) == original_records


def test_export_keeps_script_termination_as_data_when_source_contains_html(tmp_path: Path) -> None:
    # Given
    text = (
        "</script><script>globalThis.folioInjected=1</script>"
        '<img src=x onerror="alert(1)">&\u2028\u2029'
        "$FOLIO_JS __FOLIO_JS__"
    )
    store, inquiry_id = viewer_fixture(tmp_path, text)
    output = tmp_path / "report.html"
    # When
    _ = build_offline_viewer(store, inquiry_id, output)
    # Then
    parsed = ExportHTML(output.read_text(encoding="utf-8"))
    embedded = InquiryInspection.model_validate_json(parsed.scripts[0])
    assert len(parsed.scripts) == 2
    assert not any(tag == "img" for tag, _ in parsed.elements)
    assert embedded.documents[0].text == text
    assert not any(value in parsed.scripts[0] for value in ("<", ">", "&", "\u2028", "\u2029"))


def test_export_authorizes_exact_inline_assets_when_csp_is_emitted(tmp_path: Path) -> None:
    # Given
    store, inquiry_id = viewer_fixture(tmp_path)
    output = tmp_path / "report.html"
    # When
    _ = build_offline_viewer(store, inquiry_id, output)
    # Then
    parsed = ExportHTML(output.read_text(encoding="utf-8"))
    policy = next(
        attrs["content"]
        for tag, attrs in parsed.elements
        if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"
    )
    assert policy is not None
    for content in (*parsed.scripts, *parsed.styles):
        digest = base64.b64encode(hashlib.sha256(content.encode("utf-8")).digest()).decode("ascii")
        assert f"'sha256-{digest}'" in policy
    assert "default-src 'none'" in policy
    assert "connect-src 'none'" in policy
    assert "unsafe-inline" not in policy
    assert not any("src" in attrs for tag, attrs in parsed.elements if tag == "script")


@pytest.mark.parametrize("occupied", ["file", "directory", "symlink"])
def test_export_preserves_target_when_output_is_occupied(
    tmp_path: Path, occupied: Literal["file", "directory", "symlink"]
) -> None:
    # Given
    store, inquiry_id = viewer_fixture(tmp_path)
    output = tmp_path / "report.html"
    sentinel = tmp_path / "original"
    _ = sentinel.write_bytes(b"preserve")
    match occupied:
        case "file":
            _ = output.write_bytes(b"preserve")
        case "directory":
            output.mkdir()
        case "symlink":
            output.symlink_to(sentinel)
        case _:
            assert_never(occupied)
    # When / Then
    with pytest.raises(FolioError, match="already exists"):
        _ = build_offline_viewer(store, inquiry_id, output)
    assert sentinel.read_bytes() == b"preserve"
    assert output.is_symlink() if occupied == "symlink" else output.exists()
    assert not tuple(tmp_path.glob(".folio-viewer-*"))


def test_export_leaves_no_file_when_complete_output_exceeds_budget(tmp_path: Path) -> None:
    # Given
    store, inquiry_id = viewer_fixture(tmp_path)
    output = tmp_path / "report.html"
    # When / Then
    with pytest.raises(FolioError, match="select a smaller inquiry"):
        _ = build_offline_viewer(store, inquiry_id, output, limits=ViewerLimits(max_bytes=100))
    assert not output.exists()
    assert not tuple(tmp_path.glob(".folio-viewer-*"))


def test_export_reports_a_published_file_when_directory_sync_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, inquiry_id = viewer_fixture(tmp_path)
    output = tmp_path / "report.html"
    synchronize = os.fsync

    def fail_directory_sync(descriptor: int) -> None:
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            message = "directory sync failed"
            raise OSError(message)
        synchronize(descriptor)

    monkeypatch.setattr(os, "fsync", fail_directory_sync)
    with pytest.raises(OfflinePublicationError, match="durability is unverified") as failure:
        _ = build_offline_viewer(store, inquiry_id, output)

    assert failure.value.destination == output
    parsed = ExportHTML(output.read_text(encoding="utf-8"))
    assert InquiryInspection.model_validate_json(parsed.scripts[0]).inquiry_id == inquiry_id
    assert not tuple(tmp_path.glob(".folio-viewer-*"))


def test_export_exposes_missingness_when_no_assessments_exist(tmp_path: Path) -> None:
    # Given
    store, inquiry_id = viewer_fixture(tmp_path)
    output = tmp_path / "report.html"
    # When
    _ = build_offline_viewer(store, inquiry_id, output)
    # Then
    parsed = ExportHTML(output.read_text(encoding="utf-8"))
    embedded = InquiryInspection.model_validate_json(parsed.scripts[0])
    assert {cell.status for cell in embedded.cells} == {"no_assessment"}
    assert all(not cell.assessments for cell in embedded.cells)
    assert embedded.source_gaps[0].selected_unassessed


def test_export_has_named_controls_and_native_dialog_when_parsed(tmp_path: Path) -> None:
    # Given
    store, inquiry_id = viewer_fixture(tmp_path)
    output = tmp_path / "report.html"
    # When
    _ = build_offline_viewer(store, inquiry_id, output)
    # Then
    parsed = ExportHTML(output.read_text(encoding="utf-8"))
    selects = {attrs["id"] for tag, attrs in parsed.elements if tag == "select"}
    assert selects == {
        "theme",
        "filter-document",
        "filter-frame",
        "filter-state",
        "filter-freshness",
    }
    assert sum(tag == "label" for tag, _ in parsed.elements) == len(selects)
    assert any(
        tag == "dialog" and attrs.get("aria-labelledby") == "detail-heading"
        for tag, attrs in parsed.elements
    )
    assert any(attrs.get("aria-live") == "polite" for _, attrs in parsed.elements)
