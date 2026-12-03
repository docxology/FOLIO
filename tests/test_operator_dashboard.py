"""Exercise the public offline dashboard with real retained objects."""

import base64
import hashlib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from folio.cli import app
from folio.contracts import FolioError
from folio.operator_dashboard import (
    OperatorDashboardReceipt,
    OperatorSnapshot,
    build_operator_dashboard,
)
from folio.viewer_models import ViewerLimits
from tests.viewer_fixtures import ExportHTML, viewer_fixture


def test_dashboard_cli_keeps_exact_source_and_hash_bound_assets(tmp_path: Path) -> None:
    text = "Retained 🚀\r\n</script><script>unsafe()</script>"
    store, inquiry_id = viewer_fixture(tmp_path, text)
    before = tuple(store.iter_record_bytes())
    destination = tmp_path / "operator.html"
    runner = CliRunner()
    invocation = [
        "dashboard",
        inquiry_id,
        "--workspace",
        str(store.workspace),
        "--output",
        str(destination),
    ]
    result = runner.invoke(app, invocation)
    assert result.exit_code == 0, result.output
    receipt = OperatorDashboardReceipt.model_validate_json(result.stdout)
    data = destination.read_bytes()
    parsed = ExportHTML(data.decode("utf-8"))
    snapshot = OperatorSnapshot.model_validate_json(parsed.scripts[0])
    assert receipt.sha256 == hashlib.sha256(data).hexdigest()
    assert receipt.bytes_written == len(data)
    assert snapshot.documents[0].text == text
    assert snapshot.analytics.inquiry_id == inquiry_id
    assert receipt.cell_count == len(snapshot.analytics.cells) == 2
    assert len(parsed.scripts) == 2
    assert "</script>" not in parsed.scripts[0]
    policy = next(
        attrs["content"]
        for tag, attrs in parsed.elements
        if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"
    )
    assert policy is not None
    for content in (*parsed.scripts, *parsed.styles):
        digest = base64.b64encode(hashlib.sha256(content.encode()).digest()).decode()
        assert f"'sha256-{digest}'" in policy
    assert "connect-src 'none'" in policy
    assert "unsafe-inline" not in policy
    assert not any("src" in attrs for tag, attrs in parsed.elements if tag == "script")
    assert tuple(store.iter_record_bytes()) == before
    assert runner.invoke(app, invocation).exit_code != 0
    assert destination.read_bytes() == data


def test_dashboard_refuses_oversized_snapshot_before_publication(tmp_path: Path) -> None:
    store, inquiry_id = viewer_fixture(tmp_path)
    destination = tmp_path / "operator.html"
    with pytest.raises(FolioError, match="output budget"):
        _ = build_operator_dashboard(
            store, inquiry_id, destination, limits=ViewerLimits(max_bytes=99)
        )
    assert not destination.exists()
