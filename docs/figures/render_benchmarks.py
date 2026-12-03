# ruff: noqa: INP001
"""Render the empirical manuscript figures from current benchmark receipts."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib as mpl

mpl.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, LogLocator, MaxNLocator, NullLocator
from render import (
    ACCENT,
    DARK,
    EDGE,
    MUTED,
    NEUTRAL,
    PALE_RED,
    ROOT,
    WHITE,
    arrow,
    label,
    make_canvas,
    rounded_box,
    save,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

BENCHMARKS = ROOT.parent / "benchmark-data"
NAVIGATION_RECEIPT = BENCHMARKS / "p3if-navigation.json"
NAVIGATION_SCALE_RECEIPT = BENCHMARKS / "p3if-navigation-scale.json"
FOLIO_RECEIPT = BENCHMARKS / "folio.json"
NANOSECONDS_PER_MICROSECOND = 1_000
NANOSECONDS_PER_MILLISECOND = 1_000_000
MILLISECONDS_PER_SECOND = 1_000


@dataclass(frozen=True, slots=True)
class NavigationCase:
    """The matched work and paired elapsed-time statistic for one case."""

    case_id: str
    classification: str
    sides: int
    hinted: int
    pointer_examined: int
    fallback_examined: int
    median_delta_ns: float


@dataclass(frozen=True, slots=True)
class NavigationResult:
    """The benchmark case rows, with repetitions retained for figure labeling."""

    cases: tuple[NavigationCase, ...]
    repeats: int


@dataclass(frozen=True, slots=True)
class NavigationScalePoint:
    """Work counts and median latency for the two routes at one array scale."""

    factor: int
    indexed_declarations: int
    examined: tuple[int, int]
    wall_us: tuple[float, float]


@dataclass(frozen=True, slots=True)
class NavigationScaleResult:
    """Matched case suites under the base and enlarged declaration arrays."""

    scales: tuple[NavigationScalePoint, ...]
    sides: int
    repeats: int


@dataclass(frozen=True, slots=True)
class ScalingPoint:
    """One size and its recorded latency summaries for a FOLIO workload."""

    documents: int
    median_ms: float
    p90_ms: float


def _navigation(path: Path) -> NavigationResult:
    data = json.loads(path.read_bytes())
    if (
        data["schema_version"] != "folio.p3if-navigation-benchmark.v1"
        or data["timing_unit"] != "nanoseconds per complete case pass"
    ):
        message = "Unexpected navigation benchmark schema or timing unit"
        raise ValueError(message)
    cases = []
    for row in data["cases"]:
        pointer, fallback = row["pointer"], row["fallback"]
        timing = row["paired_pointer_minus_fallback_wall_ns"]
        sides = row["sides"]
        hinted = row["hinted_sides"]
        if (
            row["present_sides"] + row["absent_sides"] != sides
            or pointer["correct_sides"] != sides
            or fallback["correct_sides"] != sides
            or not 0 <= hinted <= sides
            or min(pointer["declarations_examined"], fallback["declarations_examined"]) < 0
            or not timing["min"] <= timing["median"] <= timing["max"]
        ):
            message = f"Invalid paired navigation evidence in {row['case_id']}"
            raise ValueError(message)
        cases.append(
            NavigationCase(
                row["case_id"],
                row["classification"],
                sides,
                hinted,
                pointer["declarations_examined"],
                fallback["declarations_examined"],
                timing["median"],
            )
        )
    if not cases or len({row.case_id for row in cases}) != len(cases) or data["repeats"] < 1:
        message = "The navigation receipt needs unique cases and at least one paired repeat"
        raise ValueError(message)
    return NavigationResult(tuple(cases), data["repeats"])


def _navigation_scale(path: Path) -> NavigationScaleResult:
    data = json.loads(path.read_bytes())
    scales = sorted(data["scales"], key=lambda row: row["factor"])
    if (
        data["schema_version"] != "folio.p3if-navigation-input-scale.v1"
        or [row["factor"] for row in scales] != [1, 10]
        or data["repeats"] < 1
    ):
        message = "Unexpected P3IF declaration-scale benchmark"
        raise ValueError(message)
    sides = scales[0]["summary"]["sides"]
    points = []
    for row in scales:
        summary = row["summary"]
        pointer, fallback = summary["pointer"], summary["fallback"]
        if (
            min(sides, row["declarations"]) < 1
            or summary["sides"] != sides
            or any(
                arm["correct_sides"] != sides
                or arm["declarations_examined"] < 0
                or not 0
                < arm["wall_ns"]["min"]
                <= arm["wall_ns"]["median"]
                <= arm["wall_ns"]["max"]
                for arm in (pointer, fallback)
            )
        ):
            message = f"Invalid P3IF scale evidence for factor {row['factor']}"
            raise ValueError(message)
        points.append(
            NavigationScalePoint(
                factor=row["factor"],
                indexed_declarations=row["declarations"],
                examined=(pointer["declarations_examined"], fallback["declarations_examined"]),
                wall_us=(
                    pointer["wall_ns"]["median"] / NANOSECONDS_PER_MICROSECOND,
                    fallback["wall_ns"]["median"] / NANOSECONDS_PER_MICROSECOND,
                ),
            )
        )
    return NavigationScaleResult(tuple(points), sides, data["repeats"])


type ScalingSeries = dict[tuple[str, str], tuple[ScalingPoint, ...]]


def _folio_series(path: Path) -> ScalingSeries:
    data = json.loads(path.read_bytes())
    if data["schema_version"] != "folio.performance.v1":
        message = "Unexpected FOLIO benchmark schema"
        raise ValueError(message)
    groups: dict[tuple[str, str], list[ScalingPoint]] = {}
    for row in data["measurements"]:
        if row["documents"] is None:
            continue
        if (
            row["documents"] < 1
            or row["samples"] < 1
            or not 0 < row["min_ns"] <= row["median_ns"] <= row["p90_ns"] <= row["max_ns"]
        ):
            message = f"Invalid FOLIO latency evidence in {row['workload']}"
            raise ValueError(message)
        key = row["workload"], row["cache_state"]
        groups.setdefault(key, []).append(
            ScalingPoint(
                row["documents"],
                row["median_ns"] / NANOSECONDS_PER_MILLISECOND,
                row["p90_ns"] / NANOSECONDS_PER_MILLISECOND,
            )
        )
    series = {
        key: tuple(sorted(points, key=lambda point: point.documents))
        for key, points in groups.items()
    }
    if any(
        left.documents >= right.documents
        for points in series.values()
        for left, right in pairwise(points)
    ):
        message = "A plotted FOLIO workload repeats a corpus size"
        raise ValueError(message)
    return series


def _design() -> Figure:
    """Explain the paired lookup intervention and the common exactness check."""
    figure, axis = make_canvas(4.55, width=7.45)
    label(
        axis, 0.044, 0.943, "Two lookup routes for the same citation task", size=17, weight="bold"
    )
    label(
        axis,
        0.044,
        0.875,
        "For each citation side, both routes start from the same prepared snapshot.",
        size=11.1,
        color=MUTED,
    )
    rounded_box(axis, (0.044, 0.707, 0.912, 0.111), NEUTRAL)
    label(axis, 0.064, 0.781, "Common input", size=12, weight="bold")
    label(
        axis, 0.064, 0.731, "One snapshot, a declaration kind and its stable identifier", size=11.5
    )
    routes = (
        (
            0.044,
            "Direct pointer when supplied",
            "Use the supplied location to retrieve\nand validate the requested declaration.",
            "Find by stable ID when a hint is absent.",
            PALE_RED,
            ACCENT,
        ),
        (
            0.527,
            "Stable-ID lookup",
            "Examine declarations of the\nrequested kind for its stable identifier.",
            None,
            WHITE,
            DARK,
        ),
    )
    for left, title, detail, fallback, fill, color in routes:
        center = left + 0.211
        arrow(axis, (center, 0.693), (center, 0.641))
        rounded_box(axis, (left, 0.395, 0.424, 0.232), fill)
        label(axis, left + 0.021, 0.575, title, color=color, weight="bold", size=12.1)
        label(axis, left + 0.021, 0.500, detail, size=10.8)
        if fallback is not None:
            label(axis, left + 0.021, 0.433, fallback, size=9.4)
        arrow(axis, (center, 0.381), (center, 0.326))
    rounded_box(axis, (0.044, 0.131, 0.912, 0.179), NEUTRAL)
    label(axis, 0.064, 0.263, "Common exactness check", size=12, weight="bold")
    label(
        axis,
        0.064,
        0.208,
        "Compare source identity, pointer, character and byte spans, and quotation digest.",
        size=10.7,
    )
    label(axis, 0.064, 0.154, "An absent declaration has an explicit null span.", size=10.7)
    label(
        axis,
        0.044,
        0.053,
        "The benchmark records the work and elapsed time of each paired run.",
        color=MUTED,
        size=10.5,
    )
    return figure


def _navigation_axes(axis: Axes, rows: int, units: str) -> None:
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.tick_params(axis="y", length=0, labelsize=11.1, pad=6)
    axis.tick_params(axis="x", labelsize=9.6, color=EDGE, pad=3)
    axis.xaxis.set_major_locator(MaxNLocator(nbins=4))
    axis.grid(axis="x", color=EDGE, linewidth=0.55, alpha=0.6)
    axis.axvline(0, color=DARK, linewidth=0.95)
    axis.set_ylim(rows - 0.4, -0.6)
    axis.set_xlabel(units, fontsize=10.5, labelpad=5)


def _work_row(axis: Axes, case: NavigationCase, row: int) -> None:
    pointer, fallback = case.pointer_examined, case.fallback_examined
    axis.hlines(row, min(pointer, fallback), max(pointer, fallback), color=MUTED, linewidth=0.8)
    if pointer == fallback:
        axis.scatter(pointer, row, color=WHITE, edgecolor=DARK, s=46, zorder=4)
    else:
        axis.scatter(fallback, row, marker="o", color=DARK, s=38, zorder=4)
        axis.scatter(pointer, row, marker="s", color=ACCENT, s=45, zorder=4)
    axis.text(
        1.040,
        row,
        f"{pointer:,} / {fallback:,}",
        transform=axis.get_yaxis_transform(),
        va="center",
        fontsize=9.5,
        fontfamily="DejaVu Sans Mono",
    )


def _time_row(axis: Axes, case: NavigationCase, row: int) -> None:
    difference = case.median_delta_ns / NANOSECONDS_PER_MICROSECOND
    ink = ACCENT if case.hinted else DARK
    printed = f"{difference:+.2f}"
    if printed in {"+0.00", "-0.00"}:
        printed = "0.00"
    axis.hlines(row, min(0, difference), max(0, difference), color=ink, linewidth=0.8)
    axis.scatter(difference, row, color=ink, s=28, zorder=4)
    axis.text(
        1.035,
        row,
        printed.replace("-", "\N{MINUS SIGN}"),
        transform=axis.get_yaxis_transform(),
        va="center",
        fontsize=9.5,
        fontfamily="DejaVu Sans Mono",
    )


def _navigation_plot(result: NavigationResult) -> Figure:
    """Display paired declaration work and case-level elapsed-time medians."""
    cases = result.cases
    figure, axes = plt.subplots(1, 2, sharey=True, figsize=(7.45, 6.15), facecolor=WHITE)
    figure.subplots_adjust(left=0.133, right=0.855, bottom=0.215, top=0.736, wspace=0.78)
    work, time = axes
    figure.text(
        0.044,
        0.943,
        "Declaration work and elapsed time by lookup route",
        fontsize=16.8,
        fontweight="bold",
    )
    sides = sum(case.sides for case in cases)
    figure.text(
        0.044,
        0.898,
        f"{len(cases)} cases · {sides} exact sides per route · {result.repeats} paired rounds",
        fontsize=10.8,
        color=MUTED,
    )
    legend = [
        Line2D([], [], marker="s", linestyle="none", color=ACCENT, label="Pointers when supplied"),
        Line2D([], [], marker="o", linestyle="none", color=DARK, label="Stable-ID lookup"),
        Line2D(
            [],
            [],
            marker="o",
            linestyle="none",
            markerfacecolor=WHITE,
            color=DARK,
            label="Equal count",
        ),
    ]
    figure.legend(
        handles=legend,
        loc="upper left",
        bbox_to_anchor=(0.035, 0.873),
        frameon=False,
        ncol=3,
        fontsize=9.6,
        handletextpad=0.35,
        columnspacing=1.25,
    )
    for axis, title, units in (
        (work, "Lookup work", "Declarations examined\n(count per case pass)"),
        (
            time,
            "Median paired time difference",
            "Pointer route minus ID lookup\n(µs per case pass)",
        ),
    ):
        _navigation_axes(axis, len(cases), units)
        axis.set_title(title, loc="left", y=1.06, fontsize=12.3, weight="bold")
    work.set_ylabel("Matched snapshot-pair case", fontsize=10.3, labelpad=6)
    work.set_yticks(
        range(len(cases)),
        [
            f"{case.case_id}*" if case.classification != "declared_change" else case.case_id
            for case in cases
        ],
    )
    span = max(max(case.fallback_examined, case.pointer_examined) for case in cases)
    work.set_xlim(-0.03 * max(1, span), 1.04 * max(1, span))
    microseconds = tuple(case.median_delta_ns / NANOSECONDS_PER_MICROSECOND for case in cases)
    low, high = min(0, *microseconds), max(0, *microseconds)
    padding = 0.075 * max(1, high - low)
    time.set_xlim(low - padding, high + padding)
    for row, case in enumerate(cases):
        if case.classification != "declared_change":
            for axis in axes:
                axis.axhspan(row - 0.39, row + 0.39, color=NEUTRAL, zorder=0)
        _work_row(work, case, row)
        _time_row(time, case, row)
    figure.text(
        0.044,
        0.091,
        "Counts show pointers / ID. Red time marks identify hinted cases. * No-change controls.",
        fontsize=9.4,
        color=MUTED,
    )
    figure.text(
        0.044,
        0.057,
        "0 = equal wall time. Negative = quicker with pointers. Positive = quicker by ID.",
        fontsize=9.4,
        color=MUTED,
    )
    figure.text(
        0.044,
        0.024,
        "Timing begins after source preparation.",
        fontsize=9.4,
        color=MUTED,
    )
    return figure


def _latency_tick(milliseconds: float, _position: int | None) -> str:
    """Use compact, explicit units on both millisecond and second-scale panels."""
    if milliseconds >= MILLISECONDS_PER_SECOND:
        return f"{milliseconds / MILLISECONDS_PER_SECOND:g} s"
    return f"{milliseconds:g} ms"


def _navigation_scale_plot(result: NavigationScaleResult) -> Figure:
    """Compare the two lookup routes as declaration arrays grow."""
    points = result.scales
    figure, axes = plt.subplots(1, 2, figsize=(7.45, 3.86), facecolor=WHITE)
    figure.subplots_adjust(left=0.129, right=0.963, bottom=0.248, top=0.738, wspace=0.37)
    figure.text(
        0.044, 0.950, "Lookup work across two declaration scales", fontsize=17, weight="bold"
    )
    figure.text(
        0.044,
        0.902,
        f"{result.sides} exact citation sides per route and scale · {result.repeats} paired rounds",
        color=MUTED,
        fontsize=11,
    )
    key = (
        Patch(facecolor=ACCENT, edgecolor=ACCENT, label="Pointers when supplied"),
        Patch(facecolor=WHITE, edgecolor=DARK, label="Stable-ID lookup"),
    )
    figure.legend(
        handles=key,
        loc="upper left",
        bbox_to_anchor=(0.035, 0.878),
        frameon=False,
        ncol=2,
        fontsize=10,
        handletextpad=0.55,
    )
    positions = range(len(points))
    ticks = []
    for point in points:
        factor = f"{point.factor}\N{MULTIPLICATION SIGN}"
        if point.indexed_declarations != point.factor * points[0].indexed_declarations:
            factor = f"\N{ALMOST EQUAL TO}{factor}"
        ticks.append(f"{factor}\n{point.indexed_declarations:,}")
    data = (
        (
            "Lookup work per suite pass",
            "Declarations examined (count)",
            [point.examined for point in points],
            "{:,.0f}",
        ),
        (
            "Median time per suite pass",
            "Elapsed wall time (µs)",
            [point.wall_us for point in points],
            "{:,.1f}",
        ),
    )
    for axis, (title, units, pairs, number) in zip(axes, data, strict=True):
        axis.set_title(title, loc="left", fontsize=12.3, weight="bold", pad=8)
        axis.set_ylabel(units, fontsize=9.9, labelpad=4)
        axis.set_xticks(positions, labels=ticks)
        axis.set_ylim(0, max(max(pair) for pair in pairs) * 1.21)
        axis.spines[["top", "right"]].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis="y", color=EDGE, linewidth=0.55, alpha=0.60)
        axis.tick_params(labelsize=10, color=EDGE, pad=3)
        axis.yaxis.set_major_locator(MaxNLocator(nbins=4))
        axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:,.0f}"))
        routes = ((-0.21, ACCENT, ACCENT), (0.21, WHITE, DARK))
        for (offset, fill, edge), values in zip(routes, zip(*pairs, strict=True), strict=True):
            bars = axis.bar(
                [position + offset for position in positions],
                values,
                width=0.34,
                facecolor=fill,
                edgecolor=edge,
                linewidth=1.1,
            )
            axis.bar_label(
                bars, labels=[number.format(value) for value in values], padding=3, fontsize=9.4
            )
    figure.supxlabel(
        "Array-size group (indexed declaration count across snapshots)",
        y=0.094,
        fontsize=10.5,
        color=MUTED,
    )
    figure.text(
        0.044,
        0.034,
        "A suite pass covers every case. Timing begins after source preparation.",
        fontsize=9.5,
        color=MUTED,
    )
    return figure


def _plot_scaling_series(axis: Axes, points: tuple[ScalingPoint, ...], state: str) -> None:
    columns = [point.documents for point in points]
    medians = [point.median_ms for point in points]
    color = ACCENT if state == "warm" else DARK
    marker = {"cold": "o", "warm": "s", "uncached": "D"}[state]
    p90 = [point.p90_ms for point in points]
    axis.vlines(columns, medians, p90, color=color, linewidth=0.86, alpha=0.78)
    axis.plot(
        columns,
        p90,
        color=color,
        marker="_",
        markersize=7,
        markeredgewidth=0.85,
        linestyle="none",
        zorder=3,
    )
    axis.plot(
        columns,
        medians,
        color=color,
        marker=marker,
        markerfacecolor=WHITE if state == "cold" else color,
        markersize=4.7,
        linestyle="dashed" if state == "cold" else "solid",
        linewidth=1.08,
        zorder=4,
    )


def _folio_scaling(series: ScalingSeries) -> Figure:
    """Show latency and upper observations against tested workspace sizes."""
    panels = (
        ("live_search_hit", "Live search hit", ("cold", "warm")),
        ("live_search_miss", "Live search miss", ("cold", "warm")),
        ("live_anchor_replay", "Live anchor replay", ("cold", "warm")),
        ("inquiry_inspect", "Inquiry inspection", ("uncached",)),
        ("workspace_verify", "Workspace verification", ("uncached",)),
        ("offline_render", "Offline rendering", ("uncached",)),
    )
    figure, axes = plt.subplots(2, 3, figsize=(7.45, 5.45), facecolor=WHITE)
    figure.subplots_adjust(
        left=0.137, right=0.963, bottom=0.140, top=0.735, wspace=0.48, hspace=0.64
    )
    figure.text(
        0.044, 0.942, "FOLIO latency across tested corpus sizes", fontsize=17, weight="bold"
    )
    figure.text(
        0.044,
        0.886,
        "Points show medians. Caps show the empirical 90th percentile.",
        fontsize=11,
        color=MUTED,
    )
    legend = [
        Line2D(
            [],
            [],
            color=DARK,
            marker="o",
            markerfacecolor=WHITE,
            linestyle="dashed",
            label="Cleared FOLIO process cache",
        ),
        Line2D([], [], color=ACCENT, marker="s", label="Warm FOLIO process cache"),
        Line2D([], [], color=DARK, marker="D", label="Uncached workflow"),
    ]
    figure.legend(
        handles=legend,
        loc="upper left",
        bbox_to_anchor=(0.035, 0.850),
        frameon=False,
        ncol=3,
        fontsize=10,
        handletextpad=0.45,
        columnspacing=1.15,
    )
    live_points = [
        point
        for workload, _title, states in panels[:3]
        for state in states
        for point in series[workload, state]
    ]
    live_limits = (
        min(point.median_ms for point in live_points) / 1.25,
        max(point.p90_ms for point in live_points) * 1.25,
    )
    for axis, (workload, title, states) in zip(axes.flat, panels, strict=True):
        tested: list[list[int]] = []
        for state in states:
            points = series[workload, state]
            _plot_scaling_series(axis, points, state)
            tested.append([point.documents for point in points])
        if any(left != right for left, right in pairwise(tested)):
            message = f"Cold and warm workloads need the same corpus sizes in {workload}"
            raise ValueError(message)
        axis.set_title(title, loc="left", fontsize=11.1, weight="bold", pad=7)
        axis.set_xticks(tested[0], labels=[f"{size:,}" for size in tested[0]])
        if "cold" in states:
            axis.set_yscale("log")
            axis.set_ylim(live_limits)
            axis.yaxis.set_major_locator(LogLocator(numticks=7))
            axis.yaxis.set_minor_locator(NullLocator())
        else:
            axis.set_ylim(bottom=0)
            axis.yaxis.set_major_locator(MaxNLocator(nbins=3))
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color=EDGE, linewidth=0.55, alpha=0.65)
        axis.tick_params(labelsize=9, color=EDGE, pad=3)
        axis.yaxis.set_major_formatter(FuncFormatter(_latency_tick))
    figure.supxlabel("Workspace size (documents)", y=0.060, fontsize=10.5, color=MUTED)
    figure.supylabel("Elapsed wall time per operation", x=0.018, fontsize=10.5, color=MUTED)
    figure.text(
        0.044,
        0.018,
        "Top row shares a log scale (equal vertical steps mean equal ratios). "
        "Bottom panels are linear.",
        fontsize=9.1,
        color=MUTED,
    )
    return figure


def main() -> None:
    """Regenerate the vector and preview figures from the recorded benchmark data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--navigation-data", type=Path, default=NAVIGATION_RECEIPT)
    parser.add_argument("--navigation-scale-data", type=Path, default=NAVIGATION_SCALE_RECEIPT)
    parser.add_argument("--folio-data", type=Path, default=FOLIO_RECEIPT)
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    navigation = _navigation(args.navigation_data)
    navigation_scale = _navigation_scale(args.navigation_scale_data)
    scaling = _folio_series(args.folio_data)
    figures = (
        ("navigation-study-design", _design()),
        ("navigation-ablation", _navigation_plot(navigation)),
        ("p3if-navigation-scale", _navigation_scale_plot(navigation_scale)),
        ("folio-scaling", _folio_scaling(scaling)),
    )
    args.output.mkdir(parents=True, exist_ok=True)
    for name, figure in figures:
        save(figure, args.output, name)


if __name__ == "__main__":
    main()
