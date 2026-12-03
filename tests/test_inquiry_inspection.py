"""Bounded inquiry cells distinguish missingness, history and exact source gaps."""

from pathlib import Path

import pytest

from folio.assessment import Assessment, Observation, State
from folio.contracts import record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import CellStatus, Span
from folio.source import Document, ingest, make_anchor
from tests.domain_fixtures import inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment


def test_cells_when_no_assessment_exists_are_explicit(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    identity, _ = create_inquiry(store, spec)
    before = tuple(store.iter_record_bytes())
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert [(cell.position_key, cell.status, cell.assessments) for cell in result.cells] == [
        ("a", "no_assessment", ()),
        ("b", "no_assessment", ()),
    ]
    assert tuple(store.iter_record_bytes()) == before


@pytest.mark.parametrize("state", ["not_assessed", "abstained", "not_applicable", "not_observed"])
def test_cells_when_explicit_missingness_exists_preserve_state(
    tmp_path: Path,
    state: State,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    assessment_id, _ = save_assessment(store, spec, (Observation(position_key="a", state=state),))
    identity, _ = create_inquiry(store, spec)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    first = result.cells[0]
    assert first.status == state
    assert first.assessment_ids == (assessment_id,)
    assert (first.assessments[0].state, first.assessments[0].freshness) == (state, "current")


def test_cells_when_applicability_is_undetermined_preserve_raw_state(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _, assessment = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    undetermined = Assessment.model_validate(
        assessment.model_dump()
        | {
            "applicability": "undetermined",
            "revision_of": record_id(assessment),
        }
    )
    _ = store.put_record(undetermined)
    identity, _ = create_inquiry(store, spec)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert result.cells[0].status == "undetermined"
    assert {cell.state for cell in result.cells[0].assessments} == {"observed"}
    assert result.source_gaps[0].selected_unassessed == (Span(start=0, end=5),)


def test_cells_when_source_revised_retain_historical_assessments(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    assessment_id, _ = save_assessment(
        store, spec, (Observation(position_key="a", state="observed"),)
    )
    identity, _ = create_inquiry(store, spec)
    revised_source = tmp_path / "changed.txt"
    _ = revised_source.write_text("new wording", encoding="utf-8")
    _ = ingest(revised_source, store, revision_of=spec.document_ids[0])
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert {cell.status for cell in result.cells} == {"historical_only"}
    assert result.cells[0].assessments[0].assessment_id == assessment_id
    assert result.cells[0].assessments[0].freshness == "stale"
    assert result.cells[0].assessments[0].freshness_reasons


def test_cells_when_revisions_compete_preserve_all_reasons(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    assessment_id, assessment = save_assessment(
        store, spec, (Observation(position_key="a", state="observed"),)
    )
    for rationale in ("first reading", "second reading"):
        _ = store.put_record(
            Assessment.model_validate(
                assessment.model_dump()
                | {
                    "rationale": rationale,
                    "revision_of": assessment_id,
                }
            )
        )
    identity, _ = create_inquiry(store, spec)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    first = result.cells[0]
    assert first.status == "ambiguous"
    assert len(first.assessments) == 3
    assert {cell.freshness for cell in first.assessments} == {"stale", "ambiguous"}
    assert all(cell.freshness_reasons for cell in first.assessments)


def test_gaps_when_selected_anchors_overlap_use_interval_union(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    overlap_id, _ = make_anchor(store, spec.document_ids[0], 3, 8)
    selected = InquirySpec.model_validate(
        spec.model_dump()
        | {
            "anchor_ids": (*spec.anchor_ids, overlap_id),
        }
    )
    _ = save_assessment(store, selected, (Observation(position_key="a", state="observed"),))
    identity, _ = create_inquiry(store, selected)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    by_position = {gap.position_key: gap for gap in result.source_gaps}
    assert by_position["a"].outside_selected_anchors == (Span(start=8, end=12),)
    assert by_position["a"].selected_unassessed == (Span(start=5, end=8),)
    assert by_position["b"].selected_unassessed == (Span(start=0, end=8),)


def test_gaps_when_anchor_membership_is_empty_show_whole_source(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    empty = InquirySpec.model_validate(spec.model_dump() | {"anchor_ids": ()})
    identity, _ = create_inquiry(store, empty)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert result.cells == ()
    assert len(result.source_gaps) == 2
    assert all(
        gap.outside_selected_anchors == (Span(start=0, end=12),) and gap.selected_unassessed == ()
        for gap in result.source_gaps
    )


def test_sources_when_blob_missing_keep_unavailable_separate_from_assessment(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    identity, _ = create_inquiry(store, spec)
    document = store.get_record(spec.document_ids[0], Document)
    _ = (store.workspace / "sources" / document.source_sha256).rename(tmp_path / "preserved-source")
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert result.documents[0].available is False
    assert result.documents[0].text is None
    assert result.documents[0].reasons
    assert {cell.status for cell in result.cells} == {"no_assessment"}
    assert all(not cell.source_available for cell in result.cells)
    assert all(
        not gap.source_available and gap.outside_selected_anchors == ()
        for gap in result.source_gaps
    )


def test_cells_when_selected_reference_missing_remain_unavailable(tmp_path: Path) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    inquiry = InquiryObject.model_validate(spec.model_dump() | {"anchor_ids": ("e" * 64,)})
    identity = store.put_record(inquiry)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    statuses: set[CellStatus] = {cell.status for cell in result.cells}
    assert statuses == {"unavailable"}
    assert result.issues
