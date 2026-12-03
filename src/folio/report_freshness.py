"""Shared pure revision freshness over semantic inputs, excluding lineage edges."""

from collections.abc import Mapping
from typing import assert_never

from folio.assessment_refs import revision_parent, validate_references
from folio.contracts import Hash, Record, record_id
from folio.record_links import model_links
from folio.report_models import Freshness


def revision_states(records: Mapping[Hash, Record]) -> Mapping[Hash, Freshness]:
    """Classify revision leaves without treating a predecessor as a semantic input."""
    parents = {
        identity: parent
        for identity, record in records.items()
        if (parent := revision_parent(record)) is not None
    }
    superseded = set(parents.values())
    roots: dict[Hash, Hash] = {}
    for identity in records:
        current = identity
        path: dict[Hash, None] = {}
        while current in parents and current not in roots and current not in path:
            path[current] = None
            current = parents[current]
        if current in path:
            # Malformed mappings can have cycles. Preserve the first cycle entry
            # for each path, and let semantic validation report the cycle itself.
            in_cycle = False
            for member in path:
                in_cycle = in_cycle or member == current
                roots[member] = member if in_cycle else current
        else:
            root = roots.setdefault(current, current)
            roots.update(dict.fromkeys(path, root))
    leaves: dict[Hash, set[Hash]] = {}
    for identity in records:
        if identity not in superseded:
            leaves.setdefault(roots[identity], set()).add(identity)
    return {
        identity: "stale"
        if identity in superseded
        else "ambiguous"
        if len(leaves.get(roots[identity], ())) > 1
        else "current"
        for identity in records
    }


def record_freshness(
    identity: Hash,
    records: Mapping[Hash, Record],
    states: Mapping[Hash, Freshness] | None = None,
) -> tuple[Freshness, tuple[str, ...]]:
    """Observe immutable input revisions without certifying source-byte eligibility."""
    current_states = revision_states(records) if states is None else states
    pending = [identity]
    visited: set[Hash] = set()
    reasons: list[str] = []
    freshness: Freshness = "current"
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        record = records.get(current)
        if record is None:
            reasons.append(f"missing dependency: {current}")
            freshness = "ambiguous"
            continue
        failures = validate_references(record, records)
        if record_id(record) != current:
            failures = (*failures, "record identity does not match content")
        if failures:
            reasons.extend(f"{current}: {failure}" for failure in failures)
            freshness = "ambiguous"
        state = current_states[current]
        match state:
            case "stale":
                reasons.append(f"superseded dependency: {current}")
                if freshness != "ambiguous":
                    freshness = "stale"
            case "ambiguous":
                reasons.append(f"competing revision leaves: {current}")
                freshness = "ambiguous"
            case "current":
                pass
            case _:
                assert_never(state)
        pending.extend(
            link.target_id
            for link in model_links(record)
            if link.role in {"semantic_input", "membership"} and link.target_kind == "record"
        )
    return freshness, tuple(dict.fromkeys(reasons))
