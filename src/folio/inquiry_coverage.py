"""Coverage rows that keep a numerator, its denominator and every exclusion together."""

from collections import Counter
from typing import Final

from folio.contracts import Hash
from folio.inquiry_cells import observation_evidence_anchors
from folio.inquiry_report_models import (
    CellStatus,
    CoverageRow,
    CoverageWithheld,
    InquiryCell,
    InquiryInspection,
    PassageCoverageRow,
    PassageStatus,
    PassageStatusCount,
    StatusCount,
)

_CONTRIBUTING: Final[frozenset[CellStatus]] = frozenset({"observed", "not_observed", "conflicting"})


def _row(frame_id: Hash, position_key: str, cells: tuple[InquiryCell, ...]) -> CoverageRow:
    contributing = tuple(cell for cell in cells if cell.status in _CONTRIBUTING)
    numerator = sum(cell.status == "observed" for cell in contributing)
    conflicting = any(cell.status == "conflicting" for cell in contributing)
    withheld: CoverageWithheld | None = (
        "conflicting" if conflicting else None if contributing else "zero_denominator"
    )
    excluded: Counter[CellStatus] = Counter(
        cell.status for cell in cells if cell.status not in _CONTRIBUTING
    )
    current = {
        cell.anchor_id: scope
        for cell in contributing
        for scope in cell.scopes
        if scope.assessment_id == cell.current_assessment_id
    }
    return CoverageRow(
        frame_id=frame_id,
        position_key=position_key,
        selected_anchors=len(cells),
        numerator=numerator,
        denominator=len(contributing),
        coverage=None if withheld else numerator / len(contributing),
        withheld=withheld,
        contributing_anchor_ids=tuple(cell.anchor_id for cell in contributing),
        exclusions=tuple(
            StatusCount(status=status, count=count) for status, count in sorted(excluded.items())
        ),
        projected_anchor_ids=tuple(
            anchor for anchor, scope in current.items() if scope.projection == "projected"
        ),
        origin_unknown_anchor_ids=tuple(
            anchor for anchor, scope in current.items() if scope.projection == "origin_unknown"
        ),
        selected_witness_anchor_ids=tuple(cell.anchor_id for cell in cells if cell.witness_for),
        outside_selection_witnesses=tuple(
            dict.fromkeys(
                witness
                for scope in current.values()
                for witness in scope.evidence_outside_selection
            )
        ),
    )


def _passage_row(
    frame_id: Hash, position_key: str, cells: tuple[InquiryCell, ...]
) -> PassageCoverageRow:
    contributing = tuple(cell for cell in cells if cell.passage_status in _CONTRIBUTING)
    observed = tuple(cell for cell in contributing if cell.passage_status == "observed")
    conflicting = any(cell.passage_status == "conflicting" for cell in contributing)
    withheld: CoverageWithheld | None = (
        "conflicting" if conflicting else None if contributing else "zero_denominator"
    )
    excluded: Counter[PassageStatus] = Counter(
        cell.passage_status for cell in cells if cell.passage_status not in _CONTRIBUTING
    )
    selected = {cell.anchor_id for cell in cells}
    cited = dict.fromkeys(
        anchor_id
        for cell in cells
        for anchor_id in observation_evidence_anchors(cell)
        if anchor_id != cell.anchor_id
    )
    return PassageCoverageRow(
        frame_id=frame_id,
        position_key=position_key,
        selected_anchors=len(cells),
        numerator=len(observed),
        denominator=len(contributing),
        coverage=None if withheld else len(observed) / len(contributing),
        withheld=withheld,
        observed_anchor_ids=tuple(cell.anchor_id for cell in observed),
        cited_witness_anchor_ids=tuple(
            cell.anchor_id for cell in observed if cell.anchor_id in cited
        ),
        exclusions=tuple(
            PassageStatusCount(status=status, count=count)
            for status, count in sorted(excluded.items())
        ),
        outside_selection_witnesses=tuple(anchor for anchor in cited if anchor not in selected),
    )


def _groups(inspection: InquiryInspection) -> dict[tuple[Hash, str], list[InquiryCell]]:
    groups: dict[tuple[Hash, str], list[InquiryCell]] = {}
    for cell in inspection.cells:
        groups.setdefault((cell.frame_id, cell.position_key), []).append(cell)
    return groups


def passage_coverage_rows(inspection: InquiryInspection) -> tuple[PassageCoverageRow, ...]:
    """Count each position per passage: which selected passages carry the observation."""
    return tuple(
        _passage_row(frame_id, position_key, tuple(cells))
        for (frame_id, position_key), cells in _groups(inspection).items()
    )


def coverage_rows(inspection: InquiryInspection) -> tuple[CoverageRow, ...]:
    """Summarize every selected frame position from the inquiry's own enumerated cells.

    An undefined value stays undefined: a zero denominator and an eligible conflicting
    observation each withhold the ratio and say which condition applied.
    """
    return tuple(
        _row(frame_id, position_key, tuple(cells))
        for (frame_id, position_key), cells in _groups(inspection).items()
    )
