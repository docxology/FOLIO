"""Inquiry status and gap coverage use the same position resolution as reports."""

from pathlib import Path

import pytest

from folio.assessment import Assessment, Observation, Run
from folio.extraction_models import ExtractedSource, IngestLimits
from folio.inquiry import create_inquiry
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.records import put_record
from folio.source import ingest, make_anchor
from folio.source_models import ParserProvenance
from folio.source_parsers import replay_source
from tests.domain_fixtures import AUTHORED_AT, inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment


def test_inspection_when_parallel_annotations_cover_separate_positions_has_no_false_gap(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _ = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    _ = save_assessment(store, spec, (Observation(position_key="b", state="observed"),))
    identity, _ = create_inquiry(store, spec)
    # When
    inspection = inspect_inquiry(store, identity)
    # Then
    assert [cell.status for cell in inspection.cells] == ["observed", "observed"]
    assert all(gap.selected_unassessed == () for gap in inspection.source_gaps)
    assert (inspection.report.current_assessments, inspection.report.ambiguous_assessments) == (
        2,
        0,
    )


def test_inspection_when_report_and_sources_share_document_replays_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _ = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    identity, _ = create_inquiry(store, spec)
    replays: list[int] = []

    def counted(source: bytes, parser: ParserProvenance, limits: IngestLimits) -> ExtractedSource:
        replays.append(len(source))
        return replay_source(source, parser, limits)

    monkeypatch.setattr("folio.source_verification.replay_source", counted)
    # When
    inspection = inspect_inquiry(store, identity)
    # Then
    assert inspection.report.current_assessments == 1
    assert len(replays) == 1


def test_inspection_does_not_spend_its_history_budget_on_unrelated_assessments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, spec = inquiry_fixture(tmp_path)
    observations = (Observation(position_key="a", state="observed"),)
    _ = save_assessment(store, spec, observations)
    inquiry_id, _ = create_inquiry(store, spec)
    unrelated = tmp_path / "unrelated.txt"
    _ = unrelated.write_text("an unrelated passage", encoding="utf-8")
    document_id, _ = ingest(unrelated, store)
    anchor_id, _ = make_anchor(store, document_id, 0, 2)
    other_spec = spec.model_copy(
        update={"document_ids": (document_id,), "anchor_ids": (anchor_id,)}
    )
    other_assessment_id, _ = save_assessment(store, other_spec, observations)
    monkeypatch.setattr(
        "folio.inquiry_report.INSPECTION_LIMITS",
        INSPECTION_LIMITS.model_copy(update={"assessment_cells": 2}),
    )
    replayed: list[bytes] = []

    def counted(source: bytes, parser: ParserProvenance, limits: IngestLimits) -> ExtractedSource:
        replayed.append(source)
        return replay_source(source, parser, limits)

    monkeypatch.setattr("folio.source_verification.replay_source", counted)
    result = inspect_inquiry(store, inquiry_id)
    assert result.report.current_assessments == 1
    assert other_assessment_id not in {entry.id for entry in result.records}
    assert replayed == [b"first second"]


def test_scoped_inspection_respects_a_successor_on_an_unselected_anchor(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    original_id, original = save_assessment(
        store, spec, (Observation(position_key="a", state="observed"),)
    )
    anchor_id, _ = make_anchor(store, spec.document_ids[0], 6, 12)
    run = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(anchor_id, original.frame_id),
    )
    successor = original.model_copy(
        update={
            "anchor_id": anchor_id,
            "run_id": put_record(run, store),
            "revision_of": original_id,
        }
    )
    successor_id = put_record(successor, store)
    identity, _ = create_inquiry(store, spec)

    result = inspect_inquiry(store, identity)

    assert successor_id in {entry.id for entry in result.records}
    assert {cell.assessment_id for cell in result.report.cells} == {original_id}
    assert result.cells[0].status == "historical_only"
    assert (result.report.current_assessments, result.report.historical_assessments) == (0, 1)


def test_inspection_when_parallel_citation_is_unavailable_keeps_verified_current_judgment(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _, valid = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    unavailable = Assessment.model_validate(
        valid.model_dump()
        | {
            "run_id": "f" * 64,
            "observations": (Observation(position_key="a", state="not_observed"),),
        }
    )
    _ = store.put_record(unavailable)
    identity, _ = create_inquiry(store, spec)
    # When
    inspection = inspect_inquiry(store, identity)
    # Then
    assert inspection.cells[0].status == "observed"
    assert inspection.report.summaries[0].position_coverage == 1.0
    assert {cell.citation_eligibility for cell in inspection.cells[0].assessments} == {
        "verified",
        "unavailable",
    }
