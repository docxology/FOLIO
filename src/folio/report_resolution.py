"""One position-level resolution authority for parallel retained judgments."""

from dataclasses import dataclass
from typing import Final

from folio.contracts import Hash, record_id
from folio.report_models import ReportCell

_JUDGMENT_PRIORITY: Final = 3


def citation_eligible(cell: ReportCell) -> bool:
    """Permit pure unchecked reports while requiring verified observed citations."""
    return cell.citation_eligibility in {"unchecked", "verified"}


def substantive(cell: ReportCell) -> bool:
    """Identify a judgment that can independently establish a position result."""
    return cell.applicability == "not_applicable" or (
        cell.applicability == "applicable"
        and cell.state in {"observed", "not_observed", "conflicting", "not_applicable"}
    )


def _priority(cell: ReportCell) -> int:
    if substantive(cell):
        return _JUDGMENT_PRIORITY
    if cell.applicability == "applicable" and cell.state == "abstained":
        return 2
    if cell.applicability == "applicable":
        return 1
    return 0


def _signature(cell: ReportCell) -> tuple[str | float | tuple[Hash, ...] | None, ...]:
    return (
        cell.state,
        cell.stance,
        cell.engagement,
        cell.applicability,
        cell.expressed_uncertainty,
        cell.assessor_confidence,
        tuple(sorted(record_id(item) for item in cell.evidence)),
    )


@dataclass(frozen=True, slots=True)
class PositionResolution:
    """Current agreeing representatives, or explicit unresolved current evidence."""

    current: tuple[ReportCell, ...]
    ambiguous: bool


def resolve_position(history: tuple[ReportCell, ...]) -> PositionResolution:
    """Resolve one anchor/frame/position without promoting missing annotations."""
    eligible = tuple(cell for cell in history if citation_eligible(cell))
    if any(cell.freshness == "ambiguous" for cell in eligible):
        return PositionResolution(current=(), ambiguous=True)
    current = tuple(cell for cell in eligible if cell.freshness == "current")
    if not current:
        return PositionResolution(current=(), ambiguous=False)
    priority = max(_priority(cell) for cell in current)
    selected = tuple(cell for cell in current if _priority(cell) == priority)
    ambiguous = priority == _JUDGMENT_PRIORITY and len({_signature(cell) for cell in selected}) > 1
    return PositionResolution(current=() if ambiguous else selected, ambiguous=ambiguous)


def position_groups(
    cells: tuple[ReportCell, ...],
) -> tuple[tuple[ReportCell, ...], ...]:
    """Group exact citation positions while preserving all raw cell order."""
    groups: dict[tuple[Hash, Hash, str], list[ReportCell]] = {}
    for cell in cells:
        groups.setdefault((cell.anchor_id, cell.frame_id, cell.position_key), []).append(cell)
    return tuple(tuple(group) for group in groups.values())


def resolve_cells(cells: tuple[ReportCell, ...]) -> tuple[ReportCell, ...]:
    """Label only affected positions when parallel current judgments conflict."""
    conflicts = {
        (group[0].anchor_id, group[0].frame_id, group[0].position_key)
        for group in position_groups(cells)
        if resolve_position(group).ambiguous
    }
    return tuple(
        cell.model_copy(
            update={
                "freshness": "ambiguous",
                "freshness_reasons": (
                    *cell.freshness_reasons,
                    "conflicting parallel assessments",
                ),
            }
        )
        if (cell.anchor_id, cell.frame_id, cell.position_key) in conflicts
        and cell.freshness == "current"
        and citation_eligible(cell)
        else cell
        for cell in cells
    )


def resolved_current(cells: tuple[ReportCell, ...]) -> tuple[ReportCell, ...]:
    """Return one deterministic agreeing current judgment per citation position."""
    return tuple(
        resolution.current[0]
        for group in position_groups(cells)
        if (resolution := resolve_position(group)).current
    )


def current_assessment_ids(cells: tuple[ReportCell, ...]) -> frozenset[Hash]:
    """Count current cells, allowing useful positions beside independent conflicts."""
    ambiguous = {cell.assessment_id for cell in cells if cell.freshness == "ambiguous"}
    return frozenset(
        cell.assessment_id
        for group in position_groups(cells)
        for cell in resolve_position(group).current
        if substantive(cell) or cell.assessment_id not in ambiguous
    )
