"""Policy review filters apply to current judgments while retaining history."""

from datetime import UTC, datetime

from folio.assessment import Policy, Review, Target
from folio.contracts import record_id
from folio.reporting import build_report
from tests.assessment_fixtures import context_records, indexed, make_context


def test_historical_unreviewed_annotation_does_not_exclude_approved_revision() -> None:
    # Given
    context = make_context()
    approved = context.assessment.model_copy(
        update={
            "revision_of": record_id(context.assessment),
            "review": Review(
                status="approved",
                reviewer="reviewer",
                reviewed_at=datetime(2026, 11, 6, tzinfo=UTC),
            ),
        }
    )
    policy = Policy(
        name="reviewed coverage",
        version=1,
        frame_id=record_id(context.frame),
        exclusions=("review:unreviewed",),
        targets=(Target(position_key="a", value=1.0),),
        authority="editor",
        rationale="Use reviewed current annotations.",
    )
    records = dict(context_records(context)) | dict(indexed(approved, policy))
    # When
    result = build_report(records).policies[0]
    # Then
    assert result.available is True
    assert (result.targets[0].actual, result.targets[0].denominator) == (1.0, 1)
    assert result.excluded_anchors == ()
