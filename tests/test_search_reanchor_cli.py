"""Search and review flows exercise the actual registered machine-readable CLI."""

from pathlib import Path

from typer.testing import CliRunner

from folio.cli import app
from folio.cli_reanchor import ReanchorProposalReceipt
from folio.reanchor import propose_reanchor
from folio.reanchor_models import ReanchorReceipt
from folio.search import LiteralSearchResult
from folio.source import resolve_anchor
from tests.reanchor_fixtures import review_spec, sources


def test_search_literal_emits_exact_json_when_document_is_selected(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    before = tuple(fixture.store.iter_record_bytes())
    # When
    result = CliRunner().invoke(
        app,
        [
            "search",
            "literal",
            "quote",
            "--document",
            fixture.target_id,
            "--workspace",
            str(fixture.store.workspace),
        ],
    )
    # Then
    assert result.exit_code == 0, result.output
    receipt = LiteralSearchResult.model_validate_json(result.stdout)
    assert len(receipt.hits) == 1
    assert receipt.hits[0].start == 4
    assert tuple(fixture.store.iter_record_bytes()) == before


def test_propose_emits_identity_when_target_is_explicit(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "quote moved")
    # When
    result = CliRunner().invoke(
        app,
        [
            "reanchor",
            "propose",
            fixture.anchor_id,
            "--target",
            fixture.target_id,
            "--workspace",
            str(fixture.store.workspace),
        ],
    )
    # Then
    assert result.exit_code == 0, result.output
    receipt = ReanchorProposalReceipt.model_validate_json(result.stdout)
    assert receipt.proposal.original_anchor_id == fixture.anchor_id
    assert receipt.proposal.candidates[0].start == 0


def test_review_creates_selected_anchor_when_typed_spec_is_supplied(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path, "quote then quote")
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    spec_path = tmp_path / "review.json"
    _ = spec_path.write_text(review_spec(candidate=1).model_dump_json(), encoding="utf-8")
    # When
    result = CliRunner().invoke(
        app,
        [
            "reanchor",
            "review",
            proposal_id,
            "--spec",
            str(spec_path),
            "--workspace",
            str(fixture.store.workspace),
        ],
    )
    # Then
    assert result.exit_code == 0, result.output
    receipt = ReanchorReceipt.model_validate_json(result.stdout)
    assert receipt.new_anchor is not None
    assert receipt.new_anchor.start == 11
    assert resolve_anchor(fixture.store, fixture.anchor_id) == "quote"


def test_missing_workspace_stays_absent_when_search_is_requested(tmp_path: Path) -> None:
    # Given
    workspace = tmp_path / "absent"
    # When
    result = CliRunner().invoke(
        app,
        [
            "search",
            "literal",
            "quote",
            "--workspace",
            str(workspace),
        ],
    )
    # Then
    assert result.exit_code != 0
    assert not workspace.exists()


def test_missing_candidate_creates_no_anchor_when_cli_review_is_attempted(tmp_path: Path) -> None:
    # Given
    fixture = sources(tmp_path)
    proposal_id, _ = propose_reanchor(fixture.store, fixture.anchor_id, fixture.target_id)
    spec_path = tmp_path / "review.json"
    _ = spec_path.write_text(
        review_spec().model_copy(update={"selected_candidate": None}).model_dump_json(),
        encoding="utf-8",
    )
    before = tuple(fixture.store.iter_record_bytes())
    # When
    result = CliRunner().invoke(
        app,
        [
            "reanchor",
            "review",
            proposal_id,
            "--spec",
            str(spec_path),
            "--workspace",
            str(fixture.store.workspace),
        ],
    )
    # Then
    assert result.exit_code != 0
    assert tuple(fixture.store.iter_record_bytes()) == before
