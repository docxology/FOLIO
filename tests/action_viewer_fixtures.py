"""Populated administrative and history states for parent browser verification."""

from pathlib import Path

from folio.action_models import ActionOutcomeSpec, ActionSpec
from folio.actions import propose_action, record_action_outcome, review_action
from folio.contracts import Hash
from folio.storage import Store
from tests.action_fixtures import action_fixture, outcome_spec, review_spec


def action_viewer_fixture(path: Path) -> tuple[Store, Hash]:
    """Retain seventeen actions, disagreement, and immutable historical snapshots."""
    store, spec, evidence_id = action_fixture(path)
    action_id, action = propose_action(store, spec)
    accepted_id, _ = review_action(store, action_id, review_spec())
    historical = ActionOutcomeSpec.model_validate(
        outcome_spec(action, evidence_id).model_dump() | {"review_ids": (accepted_id,)}
    )
    _ = record_action_outcome(store, action_id, historical)
    _ = review_action(store, action_id, review_spec("rejected"))
    for index in range(1, 17):
        request = ActionSpec.model_validate(
            spec.model_dump()
            | {
                "key": f"reading-{index:02}",
                "proposed_observation": (
                    "Read the exact retained passage; imported strings remain data. "
                    "<img src=x onerror=alert(1)>"
                ),
            }
        )
        identity, proposal = propose_action(store, request)
        if index in {1, 2}:
            review_ids: tuple[Hash, ...] = ()
            if index == 2:
                review_ids = (review_action(store, identity, review_spec("rejected"))[0],)
            outcome = ActionOutcomeSpec.model_validate(
                outcome_spec(proposal, evidence_id).model_dump()
                | {"key": f"result-{index:02}", "review_ids": review_ids}
            )
            _ = record_action_outcome(store, identity, outcome)
    return store, spec.inquiry_id
