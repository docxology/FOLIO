"""Transparent anchor denominators and explicit editorial policy comparisons."""

from collections.abc import Mapping
from typing import Final, assert_never

from folio.assessment import Policy, Stance, State
from folio.assessment_refs import validate_references
from folio.contracts import Hash, Record, record_id
from folio.ontology import Frame
from folio.report_models import (
    PolicyResult,
    PositionSummary,
    ReportCell,
    StanceCount,
    TargetResult,
)
from folio.report_resolution import citation_eligible, resolved_current
from folio.source import Anchor, Document

_STANCES: Final[tuple[Stance, ...]] = ("endorses", "rejects", "mixed", "neutral", "unspecified")


def _attention_denominator(cells: tuple[ReportCell, ...], frame: Frame) -> int | None:
    if not (frame.exclusive and frame.exhaustive):
        return None
    anchors: dict[Hash, dict[str, State]] = {}
    for cell in cells:
        anchors.setdefault(cell.anchor_id, {})[cell.position_key] = cell.state
    for selected in anchors.values():
        if len(selected) != len(frame.positions):
            return None
        if any(state not in {"observed", "not_observed"} for state in selected.values()):
            return None
        if sum(state == "observed" for state in selected.values()) != 1:
            return None
    return len(anchors) or None


def position_summaries(cells: tuple[ReportCell, ...], frame: Frame) -> tuple[PositionSummary, ...]:
    """Count each anchor once; absence and historical evidence never become zero."""
    current = resolved_current(cells)
    eligible = tuple(cell for cell in current if cell.applicability == "applicable")
    attention_denominator = _attention_denominator(eligible, frame)
    relevant_by_key: dict[str, list[ReportCell]] = {}
    active_by_key: dict[str, list[ReportCell]] = {}
    for cell in cells:
        relevant_by_key.setdefault(cell.position_key, []).append(cell)
    for cell in current:
        active_by_key.setdefault(cell.position_key, []).append(cell)
    frame_id = record_id(frame)
    summaries: list[PositionSummary] = []
    for position in frame.positions:
        relevant = relevant_by_key.get(position.key, [])
        active = active_by_key.get(position.key, [])
        states = {cell.anchor_id: cell.state for cell in active}
        observed = sum(state == "observed" for state in states.values())
        conflicting = sum(state == "conflicting" for state in states.values())
        assessed = {
            cell.anchor_id: cell.state for cell in active if cell.applicability == "applicable"
        }
        denominator = sum(
            state in {"observed", "not_observed", "conflicting"} for state in assessed.values()
        )
        metric_observed = sum(state == "observed" for state in assessed.values())
        metric_conflicting = any(state == "conflicting" for state in assessed.values())
        evidence = {record_id(item): item for cell in active for item in cell.evidence}
        summaries.append(
            PositionSummary(
                frame_id=frame_id,
                position_key=position.key,
                assessed_anchors=denominator,
                observed=observed,
                not_observed=sum(state == "not_observed" for state in states.values()),
                not_assessed=sum(state == "not_assessed" for state in states.values()),
                abstained=sum(state == "abstained" for state in states.values()),
                not_applicable=sum(state == "not_applicable" for state in states.values()),
                conflicting=conflicting,
                current_anchors=len(states),
                historical_cells=sum(cell.freshness == "stale" for cell in relevant),
                ambiguous_cells=sum(cell.freshness == "ambiguous" for cell in relevant),
                position_coverage=metric_observed / denominator
                if denominator and not metric_conflicting
                else None,
                attention_share=metric_observed / attention_denominator
                if attention_denominator
                else None,
                stance_counts=tuple(
                    StanceCount(
                        stance=stance,
                        count=len({cell.anchor_id for cell in active if cell.stance == stance}),
                    )
                    for stance in _STANCES
                ),
                evidence_ids=tuple(sorted(evidence)),
                dependency_clusters=tuple(
                    sorted(
                        {
                            cluster
                            for item in evidence.values()
                            for cluster in item.dependency_clusters
                        }
                    )
                ),
            )
        )
    return tuple(summaries)


def _exclusion_matches(selector: str, cell: ReportCell) -> bool:
    return selector in {
        f"anchor:{cell.anchor_id}",
        f"document:{cell.document_id}",
    } or (
        cell.freshness == "current"
        and citation_eligible(cell)
        and selector == f"review:{cell.review.status}"
    )


def _supported_exclusion(selector: str, records: Mapping[Hash, Record]) -> bool:
    kind, separator, value = selector.partition(":")
    match kind:
        case "review":
            return value in {"unreviewed", "approved", "rejected", "changes_requested"}
        case "anchor":
            return bool(separator) and isinstance(records.get(value), Anchor)
        case "document":
            return bool(separator) and isinstance(records.get(value), Document)
        case _:
            return False


def compare_policy(
    policy: Policy, cells: tuple[ReportCell, ...], records: Mapping[Hash, Record]
) -> PolicyResult:
    """Apply supported exclusions or return an explicitly unavailable comparison."""
    reasons = list(validate_references(policy, records))
    unsupported = tuple(
        item for item in policy.exclusions if not _supported_exclusion(item, records)
    )
    reasons.extend(f"unsupported exclusion: {item}" for item in unsupported)
    scoped = tuple(
        cell
        for cell in cells
        if cell.frame_id == policy.frame_id
        and (not policy.document_ids or cell.document_id in policy.document_ids)
    )
    excluded = {
        cell.anchor_id
        for cell in scoped
        if any(_exclusion_matches(selector, cell) for selector in policy.exclusions)
    }
    selected = tuple(cell for cell in scoped if cell.anchor_id not in excluded)
    applied = tuple(item for item in policy.exclusions if item not in unsupported)
    summaries: tuple[PositionSummary, ...] = ()
    frame = records.get(policy.frame_id)
    match frame:
        case Frame() as frame:
            summaries = position_summaries(selected, frame)
        case Record() | None:
            pass
        case _:
            assert_never(frame)
    by_key = {summary.position_key: summary for summary in summaries}
    targets: list[TargetResult] = []
    for target in policy.targets:
        summary = by_key.get(target.position_key)
        actual: float | None = None
        denominator = 0
        if summary is not None:
            denominator = summary.assessed_anchors
            match policy.metric:
                case "position_coverage":
                    actual = summary.position_coverage
                case "attention_share":
                    actual = summary.attention_share
                case _:
                    assert_never(policy.metric)
        if actual is None:
            reasons.append(f"metric unavailable for position: {target.position_key}")
        if reasons:
            actual = None
        targets.append(
            TargetResult(
                position_key=target.position_key,
                target=target.value,
                actual=actual,
                deviation=actual - target.value if actual is not None else None,
                denominator=denominator,
            )
        )
    if reasons:
        targets = [
            target.model_copy(update={"actual": None, "deviation": None}) for target in targets
        ]
    return PolicyResult(
        policy_id=record_id(policy),
        name=policy.name,
        available=not reasons,
        reasons=tuple(dict.fromkeys(reasons)),
        exclusions=policy.exclusions,
        applied_exclusions=applied,
        excluded_anchors=tuple(sorted(excluded)),
        targets=tuple(targets),
    )
