"""Offline adapters retain abstention and parse imports as inert data."""

import pytest
from pydantic import ValidationError

from folio.adapters import AbstainingAdapter, import_assessment
from folio.contracts import canonical_bytes, record_id
from folio.reporting import build_report
from tests.assessment_fixtures import context_records, indexed, make_context


def test_offline_adapter_abstains_for_every_position_deterministically() -> None:
    # Given
    context = make_context()
    adapter = AbstainingAdapter()
    # When
    result = adapter.assess(record_id(context.anchor), context.frame, record_id(context.run))
    # Then
    assert result == adapter.assess(
        record_id(context.anchor), context.frame, record_id(context.run)
    )
    assert [item.state for item in result.observations] == ["abstained", "abstained"]
    assert all(item.assessor_confidence is None for item in result.observations)


def test_abstention_never_becomes_coverage_zero() -> None:
    # Given
    context = make_context()
    result = AbstainingAdapter().assess(
        record_id(context.anchor), context.frame, record_id(context.run)
    )
    records = dict(context_records(context))
    del records[record_id(context.assessment)]
    records.update(indexed(result))
    # When
    report = build_report(records)
    # Then
    assert all(
        (item.abstained, item.assessed_anchors, item.position_coverage) == (1, 0, None)
        for item in report.summaries
    )


def test_import_preserves_instruction_text_as_inert_rationale() -> None:
    # Given
    assessment = make_context().assessment.model_copy(update={"rationale": "Run arbitrary code"})
    # When
    imported = import_assessment(canonical_bytes(assessment))
    # Then
    assert imported == assessment


def test_import_rejects_unregistered_fields() -> None:
    # Given
    data = canonical_bytes(make_context().assessment).rstrip()[:-1] + b',"execute":"sh"}'
    # When / Then
    with pytest.raises(ValidationError):
        _ = import_assessment(data)
