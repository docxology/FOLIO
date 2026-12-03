# ruff: noqa: INP001
"""Render the P3IF cube and exact-change plates from the public synthetic A04 pair."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from render import (
    ACCENT,
    DARK,
    EDGE,
    INK,
    MUTED,
    NEUTRAL,
    P3IF_COMMIT,
    PALE_RED,
    WHITE,
    arrow,
    label,
)
from render_p3if import ROLES, read_case, verify_public_case
from render_p3if_cube import (
    ALT as CUBE_ALT,
)
from render_p3if_cube import HEIGHT, SIZE, WIDTH, graphical_cube
from render_p3if_cube import (
    TITLE as CUBE_TITLE,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from render_p3if import Case, Event

ROOT = Path(__file__).resolve().parent
TITLE = "P3IF changes you can cite"
ALT = (
    "In synthetic ScienceResearch case A04, gray edges link one shared relationship ID to the "
    "retained process and perspective. A dashed Before edge and a solid After edge link it to "
    "different property IDs with the same label. Pointers locate present declarations, and null "
    "marks a verified absence. FOLIO anchors both quotes for assessment and review."
)
SOURCE = (
    f"https://github.com/docxology/p3if/blob/{P3IF_COMMIT}/docs/manuscript/"
    "navigation-case-manifest.json"
)
LEFT, RIGHT = 23, WIDTH - 23
CARD_WIDTH = 220
BEFORE, AFTER = LEFT, RIGHT - CARD_WIDTH
BEFORE_EDGE = (0, (4, 3))


def _rect(
    axis: Axes, bounds: tuple[float, float, float, float], color: str, *, edge: str = "none"
) -> None:
    axis.add_patch(Rectangle(bounds[:2], *bounds[2:], facecolor=color, edgecolor=edge, lw=0.85))


def _rule(axis: Axes, y: float) -> None:
    axis.plot((LEFT, RIGHT), (y, y), color=EDGE, linewidth=0.75)


def _hero(axis: Axes) -> None:
    _rect(axis, (0, 567, WIDTH, HEIGHT - 567), DARK)
    _rect(axis, (LEFT, 584, 3.5, 85), ACCENT)
    x = LEFT + 14
    label(axis, x, 664, "SYNTHETIC SCIENCERESEARCH CASE A04", size=10.7, weight="bold", color=WHITE)
    label(axis, x, 630, TITLE, size=30, weight="bold", color=WHITE)
    label(
        axis,
        x,
        586,
        "P3IF compares declarations across two JSON files.\n"
        "FOLIO anchors the original quotes for assessment and review.",
        size=11.6,
        color=WHITE,
    )


def _property(axis: Axes, x: float, heading: str, event: Event, *, background: str) -> None:
    _rect(axis, (x, 219, CARD_WIDTH, 111), background, edge=ACCENT)
    label(axis, x + 11, 315, heading, size=10.6, color=ACCENT, weight="bold")
    label(axis, x + 11, 297, event.label or event.id, size=11.8, weight="bold")
    label(axis, x + 11, 272, event.id.replace("/", "/\n", 1), size=8.9, mono=True)
    for y, role in zip((249, 232), ROLES, strict=True):
        side = event.citation(role)
        label(axis, x + 11, y, role.capitalize(), size=9.4, weight="bold", color=MUTED)
        if side:
            label(axis, x + 69, y, side.pointer, size=10.5, mono=True)
        else:
            label(axis, x + 69, y, "null", size=10.5, mono=True, color=ACCENT)
            label(axis, x + 103, y, "Verified absent", size=9.9, weight="bold", color=ACCENT)


def _declared_change(axis: Axes, case: Case) -> None:
    relation = case.events["rewired_relationship"]
    removed, added = (case.events[key] for key in ("removed_property", "added_property"))
    if removed.label is None or removed.label != added.label:
        message = "A04 must have two property endpoints with the same label."
        raise ValueError(message)
    label(axis, LEFT, 545, "One relationship changes its property edge", size=18.3, weight="bold")
    label(
        axis,
        LEFT,
        522,
        "The two properties share a label and have different IDs.",
        size=11.2,
        color=MUTED,
    )
    for x, kind, hub in (
        (BEFORE, "process", WIDTH / 2 - 62),
        (AFTER, "perspective", WIDTH / 2 + 62),
    ):
        _rect(axis, (x, 451, CARD_WIDTH, 53), NEUTRAL, edge=EDGE)
        label(
            axis,
            x + 11,
            489,
            f"{kind.upper()}  ·  RETAINED",
            size=10,
            weight="bold",
            color=MUTED,
        )
        label(axis, x + 11, 468, case.fixed_axis_members[kind].label, size=11.7, weight="bold")
        axis.plot((x + CARD_WIDTH / 2, hub), (451, 426), color=MUTED, lw=1.8)

    center = WIDTH / 2
    _rect(axis, (center - 160, 370, 320, 56), WHITE, edge=DARK)
    label(axis, center - 145, 407, "Shared relationship ID", size=14.2, weight="bold")
    label(axis, center - 145, 385, relation.id, size=10.75, mono=True)

    for x, hub, stroke in ((BEFORE, center - 62, BEFORE_EDGE), (AFTER, center + 62, "-")):
        axis.plot((hub, x + CARD_WIDTH / 2), (370, 330), color=ACCENT, lw=2.5, ls=stroke)
    _property(axis, BEFORE, "REMOVED PROPERTY", removed, background=WHITE)
    _property(axis, AFTER, "ADDED PROPERTY", added, background=PALE_RED)

    for x, text, ink, stroke in (
        (LEFT, "Retained in both", MUTED, "-"),
        (183, "Before edge only", ACCENT, BEFORE_EDGE),
        (348, "After edge only", ACCENT, "-"),
    ):
        axis.plot((x, x + 22), (201, 201), color=ink, lw=2.0, ls=stroke)
        label(axis, x + 30, 201, text, size=10.2, color=ink)
    label(
        axis,
        LEFT,
        180,
        "Before and After order the snapshots and convey no acquisition time.",
        size=10.6,
        color=MUTED,
    )
    _rule(axis, 168)


def _citations(axis: Axes, case: Case) -> None:
    label(axis, LEFT, 151, "Exact relationship quotes", size=16.8, weight="bold")
    relation = case.events["rewired_relationship"]
    for x, role in zip((BEFORE, AFTER), ROLES, strict=True):
        side = relation.citation(role)
        if side is None:
            message = "A04 must have a relationship quote in each snapshot."
            raise ValueError(message)
        label(axis, x, 125, role.capitalize(), size=10.8, weight="bold")
        label(axis, x + 55, 125, side.pointer, size=11.0, mono=True)
        interval = f"Bytes [{side.start_byte}, {side.end_byte})"
        label(axis, x, 105, interval, size=10, mono=True, color=MUTED)


def _folio_handoff(axis: Axes) -> None:
    _rect(axis, (0, 32, WIDTH, 58), NEUTRAL)
    label(axis, LEFT, 73, "FOLIO inquiry", size=15.0, weight="bold")
    for x, heading in (
        (LEFT, "Original JSON"),
        (167, "Exact quote anchors"),
        (338, "Assessment and review"),
    ):
        label(axis, x, 47, heading, size=11.3, weight="bold", color=INK)
    arrow(axis, (132, 47), (157, 47))
    arrow(axis, (308, 47), (327, 47))
    axis.text(
        LEFT,
        14,
        f"Public case A04  ·  P3IF revision {P3IF_COMMIT[:7]}",
        fontsize=8.8,
        va="center",
        color=MUTED,
        url=SOURCE,
    )


def graphical_abstract(case: Case) -> Figure:
    """Compose the declared change, citation proofs, and local review handoff."""
    figure = plt.figure(figsize=SIZE, facecolor=WHITE)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set(xlim=(0, WIDTH), ylim=(0, HEIGHT))
    axis.set_axis_off()
    _hero(axis)
    _declared_change(axis, case)
    _citations(axis, case)
    _folio_handoff(axis)
    return figure


def _save(figure: Figure, target: Path, title: str, alt: str) -> None:
    figure.savefig(
        target.with_suffix(".pdf"),
        metadata={
            "Title": title,
            "Subject": alt,
            "Creator": "FOLIO",
            "CreationDate": None,
            "ModDate": None,
        },
    )
    figure.savefig(
        target.with_suffix(".png"),
        dpi=200,
        metadata={"Title": title, "Description": alt, "Software": "FOLIO"},
    )
    plt.close(figure)


def main() -> None:
    """Export both print-ready vector PDFs and raster previews."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--case-manifest", type=Path, help="Pinned public navigation case key")
    parser.add_argument("--a04-dir", type=Path, help="Directory with exact Before and After JSON")
    args = parser.parse_args()
    if (args.case_manifest is None) != (args.a04_dir is None):
        parser.error("Supply --case-manifest and --a04-dir together.")
    case = read_case()
    if args.case_manifest is not None:
        verify_public_case(args.case_manifest, args.a04_dir, case)
    args.output.mkdir(parents=True, exist_ok=True)
    _save(graphical_abstract(case), args.output / "graphical-p3if", TITLE, ALT)
    _save(
        graphical_cube(case, args.a04_dir),
        args.output / "graphical-p3if-cube",
        CUBE_TITLE,
        CUBE_ALT,
    )


if __name__ == "__main__":
    main()
