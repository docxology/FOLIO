"""Pure exact-predecessor validation for action and outcome history."""

from collections.abc import Mapping
from typing import assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome
from folio.contracts import Hash, Record, record_id
from folio.inquiry_models import InquiryObject


def _inquiry_descends(
    current_id: Hash, predecessor_id: Hash, records: Mapping[Hash, Record]
) -> bool:
    visited: set[Hash] = set()
    while current_id not in visited:
        if current_id == predecessor_id:
            return True
        visited.add(current_id)
        current = records.get(current_id)
        match current:
            case InquiryObject() if current.revision_of is not None:
                parent = records.get(current.revision_of)
                match parent:
                    case InquiryObject() if parent.key == current.key:
                        current_id = current.revision_of
                    case Record() | None:
                        return False
                    case _:
                        assert_never(parent)
            case Record() | None:
                return False
            case _:
                assert_never(current)
    return False


def action_lineage_failures(
    action: InquiryAction, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    """Require exact next versions and explicit continuity of the selected inquiry."""
    if action.revision_of is None:
        if action.version != 1:
            return ("an original action requires version 1",)
        if any(
            isinstance(item, InquiryAction)
            and item.key == action.key
            and item.revision_of is None
            and record_id(item) != record_id(action)
            for item in records.values()
        ):
            return ("an existing action key requires an explicit revision",)
        return ()
    parent = records.get(action.revision_of)
    match parent:
        case InquiryAction():
            failures: list[str] = []
            if parent.key != action.key or action.version != parent.version + 1:
                failures.append("action revisions require the same key and exact next version")
            if not _inquiry_descends(action.inquiry_id, parent.inquiry_id, records):
                failures.append("action revisions require the same inquiry lineage")
            if action.authored_at < parent.authored_at:
                failures.append("action revision cannot predate its predecessor")
            return tuple(failures)
        case Record() | None:
            return ("action predecessor is missing or has the wrong kind",)
        case _:
            assert_never(parent)


def outcome_lineage_failures(
    outcome: InquiryActionOutcome, records: Mapping[Hash, Record]
) -> tuple[str, ...]:
    """Keep outcome revisions on one exact action and outcome key."""
    if outcome.revision_of is None:
        if outcome.version != 1:
            return ("an original action outcome requires version 1",)
        if any(
            isinstance(item, InquiryActionOutcome)
            and item.key == outcome.key
            and item.revision_of is None
            and record_id(item) != record_id(outcome)
            for item in records.values()
        ):
            return ("an existing outcome key requires an explicit revision",)
        return ()
    parent = records.get(outcome.revision_of)
    match parent:
        case InquiryActionOutcome():
            failures: list[str] = []
            if (
                parent.key != outcome.key
                or parent.action_id != outcome.action_id
                or outcome.version != parent.version + 1
            ):
                failures.append(
                    "outcome revisions require the same key, exact action, and next version"
                )
            if outcome.recorded_at < parent.recorded_at:
                failures.append("outcome revision cannot predate its predecessor")
            return tuple(failures)
        case Record() | None:
            return ("outcome predecessor is missing or has the wrong kind",)
        case _:
            assert_never(parent)
