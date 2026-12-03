# ruff: noqa: INP001
"""Draw the categorical P3IF cube and its FOLIO citation handoff."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle
from render import ACCENT, DARK, EDGE, INK, MUTED, NEUTRAL, P3IF_COMMIT, WHITE, arrow, label
from render_p3if import ROLES

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from render_p3if import Case

SIZE = (7.15, 8.45)
WIDTH, HEIGHT = SIZE[0] * 72, 695
TITLE = "Reading a P3IF cube"
ALT = (
    "An axonometric cube uses categorical Property, Process, and Perspective axes ordered by "
    "stable ID. In synthetic A04, a hollow Before circle and a filled After square show the "
    "same relationship changing only its Property endpoint. FOLIO retains the original JSON, "
    "replays quotes or verifies absence, projects axes into frames, and retains assessment "
    "and review."
)
ROOT = Path(__file__).resolve().parent
BUNDLED_A04 = ROOT.parents[1] / "tests" / "fixtures" / "p3if-public" / "A04"
SOURCE = (
    f"https://github.com/docxology/p3if/blob/{P3IF_COMMIT}/docs/manuscript/"
    "navigation-case-manifest.json"
)
AXES = ("property", "process", "perspective")
COLLECTIONS = ("properties", "processes", "perspectives")
LEFT = 23
type Coordinate = tuple[float, float, float]
type Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class _Ranks:
    """The union-axis ranks and axis sizes used by the live transition viewer."""

    before: tuple[int, int, int]
    after: tuple[int, int, int]
    counts: tuple[int, int, int]

    def coordinate(self, ranks: tuple[int, int, int]) -> Coordinate:
        prop, proc, view = ranks
        properties, processes, perspectives = self.counts
        return prop / properties, proc / processes, view / perspectives


def _ranks(case: Case, directory: Path) -> _Ranks:
    graphs = []
    rank_lists: list[tuple[int, int, int]] = []
    for role in ROLES:
        data = (directory / f"{role}.json").read_bytes()
        if sha256(data).hexdigest() != case.source_sha256[role]:
            message = f"A04 {role} does not match the audited source digest."
            raise ValueError(message)
        graphs.append(json.loads(data))
    members = tuple(
        sorted({item["id"] for graph in graphs for item in graph[collection]})
        for collection in COLLECTIONS
    )
    relation = case.events["rewired_relationship"]
    removed, added = (case.events[key] for key in ("removed_property", "added_property"))
    if removed.label is None or removed.label != added.label:
        message = "A04 must preserve the Property display label across the rewire."
        raise ValueError(message)
    for graph, prop in zip(graphs, (removed, added), strict=True):
        row = next(item for item in graph["relationships"] if item["id"] == relation.id)
        values = tuple(row[f"{axis}_id"] for axis in AXES)
        expected = (
            prop.id,
            case.fixed_axis_members["process"].id,
            case.fixed_axis_members["perspective"].id,
        )
        if values != expected:
            message = "A04 relationship endpoints differ from the audited projection."
            raise ValueError(message)
        p, q, v = (axis.index(identity) + 1 for axis, identity in zip(members, values, strict=True))
        rank_lists.append((p, q, v))
    before, after = rank_lists
    properties, processes, perspectives = (len(axis) for axis in members)
    return _Ranks(before, after, (properties, processes, perspectives))


def _project(coordinate: Coordinate) -> Point:
    prop, proc, view = coordinate
    return 164 + 240 * prop - 99 * proc, 280 - 24 * prop + 84 * proc + 140 * view


def _edge(
    axis: Axes,
    endpoints: tuple[Coordinate, Coordinate],
    *,
    color: str = EDGE,
    width: float = 0.95,
    style: str = "-",
) -> None:
    start, end = endpoints
    x1, y1 = _project(start)
    x2, y2 = _project(end)
    axis.plot((x1, x2), (y1, y2), color=color, lw=width, ls=style, zorder=2)


def _cube(axis: Axes, ranks: _Ranks) -> None:
    origin, prop, proc, view = (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)
    prop_proc, prop_view, proc_view, far = (1, 1, 0), (1, 0, 1), (0, 1, 1), (1, 1, 1)
    top = tuple(_project(point) for point in (view, prop_view, far, proc_view))
    axis.add_patch(Polygon(top, facecolor=NEUTRAL, edgecolor="none", zorder=1))
    for first, second in (
        (origin, view),
        (prop, prop_view),
        (prop, prop_proc),
        (proc, prop_proc),
        (prop_proc, far),
        (view, prop_view),
        (view, proc_view),
        (proc_view, far),
        (prop_view, far),
    ):
        _edge(axis, (first, second))
    for first, second in ((origin, prop), (origin, proc), (proc, proc_view)):
        _edge(axis, (first, second), color=DARK, width=1.9)
    label(axis, 277, 242, "Property", size=13.5, weight="bold")
    label(axis, 32, 324, "Process", size=13.5, weight="bold")
    axis.text(
        43, 435, "Perspective", rotation=90, ha="center", va="center", fontsize=13.5, weight="bold"
    )

    before, after = (ranks.coordinate(stage) for stage in (ranks.before, ranks.after))
    for point in (before, after):
        _edge(axis, (point, (point[0], point[1], 0)), color=MUTED, width=0.95, style=":")
    start, end = _project(before), _project(after)
    axis.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            shrinkA=9,
            shrinkB=9,
            mutation_scale=15,
            lw=2.6,
            color=ACCENT,
            zorder=4,
        )
    )
    axis.scatter(*start, s=92, marker="o", facecolors=WHITE, edgecolors=ACCENT, lw=2.0, zorder=5)
    axis.scatter(*end, s=80, marker="s", facecolors=ACCENT, edgecolors=ACCENT, zorder=5)
    label(axis, start[0] + 9, start[1] + 47, "Before", size=12, weight="bold", color=ACCENT)
    label(axis, start[0] + 9, start[1] + 29, f"Property rank {ranks.before[0]}", size=10.3)
    axis.plot((end[0] + 5, 410), (end[1] + 2, 406), color=ACCENT, lw=0.9, zorder=3)
    label(axis, 415, 413, "After", size=12, weight="bold", color=ACCENT)
    label(axis, 415, 394, f"Property rank {ranks.after[0]}", size=10.3)
    label(axis, 415, 346, "Fixed ranks", size=9.5, weight="bold", color=MUTED)
    label(axis, 415, 328, f"Process {ranks.before[1]}", size=10.3)
    label(axis, 415, 310, f"Perspective {ranks.before[2]}", size=10.3)


def _hero(axis: Axes) -> None:
    axis.add_patch(Rectangle((0, 565), WIDTH, HEIGHT - 565, facecolor=DARK, edgecolor="none"))
    axis.add_patch(Rectangle((LEFT, 583), 3.5, 86, facecolor=ACCENT, edgecolor="none"))
    x = LEFT + 14
    label(axis, x, 664, "P3IF INTERCHANGE", size=10.7, weight="bold", color=WHITE)
    label(axis, x, 630, TITLE, size=30, weight="bold", color=WHITE)
    label(
        axis,
        x,
        586,
        "Properties, Processes, and Perspectives Inter-Framework\n"
        "exports and compares declared graphs by stable ID.",
        size=11.6,
        color=WHITE,
    )


def _evidence(axis: Axes, case: Case) -> None:
    axis.plot((LEFT, WIDTH - LEFT), (226, 226), lw=0.75, color=EDGE)
    label(axis, LEFT, 212, "Shared relationship ID", size=11.6, weight="bold")
    label(axis, 184, 212, case.events["rewired_relationship"].id, size=10.9, mono=True)
    property_label = case.events["removed_property"].label
    label(axis, LEFT, 194, f"Shared Property label   {property_label}", size=11.3)
    label(
        axis,
        LEFT,
        175,
        "Property names a characteristic, Process an activity, and Perspective a viewpoint.",
        size=11.0,
    )
    label(axis, LEFT, 156, "A pair names two endpoints. A triad names all three.", size=11.3)
    label(
        axis,
        LEFT,
        137,
        "Ranks locate sorted IDs. Before and After order the snapshots.",
        size=10.7,
        color=MUTED,
    )


def _folio_handoff(axis: Axes) -> None:
    axis.add_patch(Rectangle((0, 32), WIDTH, 89, facecolor=NEUTRAL, edgecolor="none"))
    label(axis, LEFT, 103, "Carry the evidence into FOLIO", size=17.8, weight="bold")
    for x, heading, detail in (
        (LEFT, "Retain both files", "Keep original JSON\nand source identity."),
        (176, "Verify citations", "Anchor present quotes.\nVerify absent IDs."),
        (343, "Scope and review", "Project axes into frames.\nAssess and review."),
    ):
        label(axis, x, 75, heading, size=11.1, weight="bold", color=INK)
        label(axis, x, 49, detail, size=10.1)
    arrow(axis, (137, 75), (163, 75))
    arrow(axis, (290, 75), (328, 75))
    axis.text(
        LEFT,
        14,
        f"Public case A04  ·  P3IF revision {P3IF_COMMIT[:7]}",
        fontsize=8.8,
        va="center",
        color=MUTED,
        url=SOURCE,
    )


def graphical_cube(case: Case, a04_dir: Path | None = None) -> Figure:
    """Show an exact A04 Property rewire inside an axonometric categorical cube."""
    ranks = _ranks(case, a04_dir or BUNDLED_A04)
    figure = plt.figure(figsize=SIZE, facecolor=WHITE)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set(xlim=(0, WIDTH), ylim=(0, HEIGHT))
    axis.set_axis_off()
    _hero(axis)
    label(axis, LEFT, 543, "One relationship changes its Property ID", size=18.3, weight="bold")
    label(
        axis,
        LEFT,
        520,
        "Synthetic A04 changes the Property ID and retains the other endpoints.",
        size=11.1,
        color=MUTED,
    )
    _cube(axis, ranks)
    _evidence(axis, case)
    _folio_handoff(axis)
    return figure
