"""Public readers retain invalid history without giving it decision authority."""

import re
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Final

import pytest
from typer.testing import CliRunner

from folio.action_inspection_models import ActionInspection
from folio.action_models import InquiryActionOutcome, InquiryActionReview
from folio.actions import propose_action, review_action
from folio.agenda_models import InquiryAgenda
from folio.cli import app
from folio.contracts import Hash
from folio.inquiry_report_models import InquiryInspection
from folio.storage import Store
from folio.viewer_supplement import ViewerSupplement
from tests.action_fixtures import action_fixture, outcome_spec, review_spec
from tests.viewer_fixtures import ExportHTML

RUNNER: Final = CliRunner()


@dataclass(frozen=True, slots=True)
class RetainedAction:
    workspace: Path
    inquiry_id: Hash
    action_id: Hash
    invalid_review: Hash
    valid_review: Hash
    invalid_outcome: Hash


@pytest.fixture
def retained_action(tmp_path: Path) -> RetainedAction:
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    valid_review, _ = review_action(store, action_id, review_spec("rejected"))
    invalid_review = store.put_record(
        InquiryActionReview.model_validate(
            review_spec("accepted").model_dump()
            | {"action_id": action_id, "reviewed_at": action.authored_at - timedelta(seconds=1)}
        )
    )
    invalid_outcome = store.put_record(
        InquiryActionOutcome.model_validate(
            outcome_spec(action, evidence_id).model_dump()
            | {
                "action_id": action_id,
                "review_ids": (invalid_review,),
                "review_status_at_recording": "accepted",
            }
        )
    )
    return RetainedAction(
        store.workspace, spec.inquiry_id, action_id, invalid_review, valid_review, invalid_outcome
    )


def test_action_inspect_excludes_ineligible_decisions_when_review_history_conflicts(
    retained_action: RetainedAction,
) -> None:
    # Given: real canonical objects contain a predating acceptance and a valid rejection.
    fixture = retained_action
    store = Store(fixture.workspace, create=False)
    before = tuple(store.iter_record_bytes())
    # When: action inspect reads the workspace through the public CLI.
    result = RUNNER.invoke(
        app, ["action", "inspect", fixture.action_id, "--workspace", str(fixture.workspace)]
    )
    assert result.exit_code == 0, result.output
    inspection = ActionInspection.model_validate_json(result.output)
    # Then: only the valid rejection has authority and the invalid rows remain intact.
    assert inspection.status == "rejected"
    assert dict(
        zip(inspection.review_ids, (row.decision for row in inspection.reviews), strict=True)
    ) == {
        fixture.invalid_review: "accepted",
        fixture.valid_review: "rejected",
    }
    assert inspection.outcome_ids == (fixture.invalid_outcome,)
    assert inspection.outcomes[0].review_status_at_recording == "accepted"
    eligibility = {row.id: row.eligibility for row in inspection.history_eligibility}
    assert eligibility[fixture.invalid_review].state == "mismatch"
    assert eligibility[fixture.valid_review].state == "verified"
    assert eligibility[fixture.invalid_outcome] == eligibility[fixture.invalid_review]
    assert tuple(store.iter_record_bytes()) == before


def test_agenda_retains_ineligible_outcome_when_invalid_consultation_is_stored(
    retained_action: RetainedAction,
) -> None:
    # Given: the raw outcome cites the predating accepted review.
    fixture = retained_action
    # When: inquiry agenda projects the existing work through the public CLI.
    result = RUNNER.invoke(
        app, ["inquiry", "agenda", fixture.inquiry_id, "--workspace", str(fixture.workspace)]
    )
    assert result.exit_code == 0, result.output
    agenda = InquiryAgenda.model_validate_json(result.output)
    # Then: the invalid decision creates no conflict, and the historical outcome is labeled.
    assert all(item.category != "action_review" for item in agenda.items)
    (outcome,) = (item for item in agenda.items if item.category == "outcome_history")
    assert outcome.record_ids == (fixture.invalid_outcome, fixture.action_id)
    assert "accepted" in outcome.detail
    assert "mismatch" in outcome.detail


def test_render_embeds_verified_status_and_exact_history_when_reviews_are_ineligible(
    retained_action: RetainedAction, tmp_path: Path
) -> None:
    # Given: the exported inquiry retains a valid rejection and ineligible history.
    fixture = retained_action
    output = tmp_path / "inquiry.html"
    # When: render creates the actual offline HTML through the public CLI.
    result = RUNNER.invoke(
        app,
        [
            "render",
            fixture.inquiry_id,
            "--workspace",
            str(fixture.workspace),
            "--output",
            str(output),
        ],
    )
    assert result.exit_code == 0, result.output
    # Then: the embedded current authority and historical record observations are independent.
    html = output.read_text(encoding="utf-8")
    parsed = ExportHTML(html)
    inspection = InquiryInspection.model_validate_json(parsed.scripts[0])
    records = {row.id: row for row in inspection.records}
    outcome = records[fixture.invalid_outcome]
    assert isinstance(outcome.record, InquiryActionOutcome)
    assert outcome.record.review_ids == (fixture.invalid_review,)
    assert outcome.record.review_status_at_recording == "accepted"
    assert outcome.eligibility is not None
    assert outcome.eligibility.state == "mismatch"
    payload = re.search(r'<div id="folio-supplement" hidden>(.*?)</div>', html, re.DOTALL)
    assert payload is not None
    supplement = ViewerSupplement.model_validate_json(payload.group(1))
    assert {row.id: row.status for row in supplement.action_statuses} == {
        fixture.action_id: "rejected"
    }
