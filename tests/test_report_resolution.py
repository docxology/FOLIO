"""Per-position parallel annotations retain information without invented conflicts."""

import pytest

from folio.assessment import Observation
from folio.contracts import record_id
from folio.reporting import build_report
from tests.assessment_fixtures import context_records, indexed, make_context


def test_partial_parallel_annotations_when_positions_differ_remain_current() -> None:
    # Given
    context = make_context()
    partial = context.assessment.model_copy(
        update={"observations": (Observation(position_key="b", state="observed"),)}
    )
    records = dict(context_records(context)) | dict(indexed(partial))
    # When
    report = build_report(records)
    # Then
    assert (report.current_assessments, report.ambiguous_assessments) == (2, 0)
    assert [(item.observed, item.assessed_anchors) for item in report.summaries] == [(1, 1), (1, 1)]


def test_conflict_when_one_position_disagrees_preserves_other_position() -> None:
    # Given
    context = make_context()
    first = context.assessment.model_copy(
        update={
            "observations": (
                *context.assessment.observations,
                Observation(position_key="b", state="observed"),
            )
        }
    )
    second = context.assessment.model_copy(
        update={
            "observations": (
                Observation(position_key="a", state="not_observed"),
                Observation(position_key="b", state="observed"),
            )
        }
    )
    records = indexed(context.document, context.anchor, context.frame, context.run, first, second)
    # When
    report = build_report(records)
    # Then
    by_position = {item.position_key: item for item in report.summaries}
    assert by_position["a"].assessed_anchors == 0
    assert (by_position["b"].observed, by_position["b"].assessed_anchors) == (1, 1)
    assert (report.current_assessments, report.ambiguous_assessments) == (2, 2)
    assert {cell.assessment_id for cell in report.cells} == {record_id(first), record_id(second)}


@pytest.mark.parametrize(
    ("state", "applicability"), [("abstained", "applicable"), ("observed", "undetermined")]
)
def test_parallel_incomplete_judgment_when_applicable_observed_exists_preserves_it(
    state: str, applicability: str
) -> None:
    # Given
    context = make_context()
    incomplete = context.assessment.model_validate(
        context.assessment.model_dump()
        | {"observations": ({"position_key": "a", "state": state},), "applicability": applicability}
    )
    records = dict(context_records(context)) | dict(indexed(incomplete))
    # When
    report = build_report(records)
    # Then
    first = report.summaries[0]
    assert (first.observed, first.assessed_anchors, first.position_coverage) == (1, 1, 1.0)
    assert report.ambiguous_assessments == 0
