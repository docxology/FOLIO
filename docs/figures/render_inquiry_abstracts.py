# ruff: noqa: INP001
"""Render two portrait figures on inquiry revision and verification evidence."""

from __future__ import annotations

import argparse
import json
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import FuncFormatter, LogLocator, MaxNLocator, NullLocator
from render import (
    ACCENT,
    DARK,
    EDGE,
    MUTED,
    NEUTRAL,
    PALE_RED,
    WHITE,
    WORKED_INQUIRY_SOURCE,
    WORKED_INQUIRY_SPANS,
    arrow,
    label,
    rounded_box,
    save,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent
FACTS = ROOT.parent / "manuscript-facts.json"
BENCHMARKS = ROOT.parent / "benchmark-data"


def _page(title: str, category: str, subtitle: str, *, title_y: float) -> tuple[Figure, Axes]:
    figure = plt.figure(figsize=(7.15, 8.45), facecolor=WHITE)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set(xlim=(0, 1), ylim=(0, 1))
    axis.set_axis_off()
    label(axis, 0.045, 0.974, category, size=10.4, color=ACCENT, weight="bold")
    label(axis, 0.045, title_y, title, size=29, weight="bold")
    label(axis, 0.045, 0.807 if "\n" in title else 0.865, subtitle, size=12.7, color=MUTED)
    return figure, axis


def _passages(axis: Axes, facts: dict[str, str]) -> None:
    source = WORKED_INQUIRY_SOURCE.read_bytes().decode("utf-8")
    texts = tuple(source[start:end] for start, end in WORKED_INQUIRY_SPANS)
    ledger_spans = tuple(
        (int(facts[f"span.{anchor}_start"]), int(facts[f"span.{anchor}_end"]))
        for anchor in ("q1", "q2")
    )
    if ledger_spans != WORKED_INQUIRY_SPANS:
        message = "The worked inquiry spans differ from the manuscript ledger."
        raise ValueError(message)
    if "\n".join((*texts, "")) != source:
        message = "The worked inquiry spans no longer cover the exact fixture."
        raise ValueError(message)
    rows = (
        (0.724, "q1  Trial note", NEUTRAL, DARK),
        (0.627, "q2  Follow-up note", PALE_RED, ACCENT),
    )
    label(axis, 0.045, 0.822, "Exact passages", size=15.5, weight="bold")
    for (bottom, heading, face, color), (start, end), quote in zip(
        rows, WORKED_INQUIRY_SPANS, texts, strict=True
    ):
        rounded_box(axis, (0.045, bottom, 0.910, 0.074), face)
        label(axis, 0.068, bottom + 0.055, heading, size=12.5, color=color, weight="bold")
        label(
            axis,
            0.685,
            bottom + 0.055,
            f"Codepoints [{start}, {end})",
            size=10,
            color=DARK,
            mono=True,
        )
        label(axis, 0.068, bottom + 0.023, quote, size=13.2)


def _witness_arrow(
    axis: Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    request: bool = False,
) -> None:
    axis.annotate(
        "",
        xy=end,
        xytext=start,
        arrowprops={
            "arrowstyle": "-|>",
            "color": ACCENT,
            "linewidth": 1.3,
            "linestyle": (0, (3, 2.5)) if request else "-",
            "mutation_scale": 12,
            "shrinkA": 0,
            "shrinkB": 0,
        },
        zorder=3,
    )


def _review_history(axis: Axes) -> None:
    for left, name in ((0.045, "I1  Original inquiry"), (0.518, "I2  Successor inquiry")):
        rounded_box(axis, (left, 0.515, 0.437, 0.067), WHITE)
        label(axis, left + 0.022, 0.563, name, size=13.2, weight="bold")
    label(axis, 0.067, 0.533, "Selects q1", size=12.2)
    label(axis, 0.540, 0.533, "Keeps q1, adds", size=12.2)
    rounded_box(axis, (0.775, 0.522, 0.057, 0.023), PALE_RED, ACCENT)
    label(axis, 0.787, 0.533, "q2", size=12.2, weight="bold", color=ACCENT)

    rail = 0.394
    positions = (0.148, 0.381, 0.615, 0.849)
    label(axis, 0.045, 0.422, "Assessed target q1", size=13, weight="bold")
    axis.plot((0.045, positions[0]), (rail, rail), color=DARK, linewidth=1.4, zorder=2)
    for start, end in pairwise(positions):
        arrow(axis, (start, rail), (end - 0.012, rail))
    _witness_arrow(axis, (positions[1], rail + 0.009), (0.787, 0.516), request=True)
    _witness_arrow(axis, (0.823, 0.515), (positions[2], rail + 0.009))
    label(axis, 0.393, 0.490, "Follow-up requested", size=10.4, color=ACCENT, weight="bold")
    label(
        axis,
        0.701,
        0.425,
        "Contextual witness",
        size=10.4,
        color=ACCENT,
        weight="bold",
    )

    stages = (
        ("A1  Assesses q1", "Not observed in\nthe selection", NEUTRAL, DARK),
        ("R1  Review", "Check the\nfollow-up", WHITE, DARK),
        ("A2  Assesses q1", "Observed via q2\nas a possibility", NEUTRAL, DARK),
        ("R2  Review", "Approves the\nrevised wording", DARK, WHITE),
    )
    for x, (name, finding, face, ink) in zip(positions, stages, strict=True):
        rounded_box(axis, (x - 0.102, 0.246, 0.204, 0.116), face, DARK if face == DARK else EDGE)
        axis.plot((x, x), (0.370, rail), color=DARK, linewidth=1.1, zorder=2)
        axis.plot(
            x, rail, marker="o", markersize=5, markerfacecolor=face, markeredgecolor=DARK, zorder=4
        )
        label(axis, x - 0.088, 0.337, name, size=10.6, color=ink, weight="bold")
        label(axis, x - 0.088, 0.285, finding, size=11.0, color=ink)


def _approved_views(axis: Axes) -> None:
    label(axis, 0.045, 0.210, "One approved reading, two inquiry views", size=14.2, weight="bold")
    views = (
        (0.045, "I1  Projected from I2", "q2 is outside the selection."),
        (0.518, "I2  Authored here", "q2 is an unassessed witness."),
    )
    for left, title, detail in views:
        rounded_box(axis, (left, 0.106, 0.437, 0.070), WHITE)
        label(axis, left + 0.022, 0.156, title, size=12.6, weight="bold")
        label(axis, left + 0.022, 0.123, detail, size=11.5)


def _inquiry(facts: dict[str, str]) -> Figure:
    figure, axis = _page(
        "New evidence, same target",
        "FOLIO  ·  WORKED INQUIRY",
        "Does the retained material name natural recovery as a possibility?",
        title_y=0.916,
    )
    _passages(axis, facts)
    _review_history(axis)
    _approved_views(axis)
    label(
        axis,
        0.045,
        0.061,
        "The cause remains unresolved.",
        size=14.3,
        weight="bold",
    )
    label(
        axis,
        0.045,
        0.018,
        "Synthetic trial note and simulated review · Section 5",
        size=9.5,
        color=MUTED,
    )
    return figure


def _navigation_comparison(figure: Figure, axis: Axes) -> None:
    receipt = json.loads((BENCHMARKS / "p3if-navigation-scale.json").read_bytes())
    scales = sorted(receipt["scales"], key=lambda row: row["factor"])
    if tuple(row["factor"] for row in scales) != (1, 10) or receipt["repeats"] < 1:
        message = "The paired navigation receipt needs two scales and measured rounds."
        raise ValueError(message)
    sides = scales[0]["summary"]["sides"]
    arm_names = ("pointer", "fallback")
    for row in scales:
        summary = row["summary"]
        if (
            summary["sides"] != sides
            or summary["present_sides"] + summary["absent_sides"] != sides
            or sum(case["sides"] for case in row["cases"]) != sides
            or any(
                summary[arm]["correct_sides"] != sides
                or summary[arm]["declarations_examined"]
                != sum(case[arm]["declarations_examined"] for case in row["cases"])
                or not 0
                < summary[arm]["wall_ns"]["min"]
                <= summary[arm]["wall_ns"]["median"]
                <= summary[arm]["wall_ns"]["max"]
                for arm in arm_names
            )
        ):
            message = f"The paired navigation totals disagree for scale {row['factor']}."
            raise ValueError(message)

    label(axis, 0.045, 0.818, "P3IF source lookup", size=15.2, weight="bold")
    label(
        axis,
        0.045,
        0.781,
        f"Both routes verify the same {sides} citation sides · "
        f"{receipt['repeats']} paired rounds per scale after preparation",
        size=9.9,
        color=MUTED,
    )
    figure.legend(
        handles=(
            Patch(facecolor=ACCENT, edgecolor=ACCENT, label="Pointers when supplied"),
            Patch(facecolor=WHITE, edgecolor=DARK, label="Find by stable ID"),
        ),
        loc="lower right",
        bbox_to_anchor=(0.962, 0.806),
        frameon=False,
        ncol=2,
        fontsize=9.2,
        columnspacing=0.75,
        handletextpad=0.40,
    )
    columns = (
        ("Work per suite pass", "Declarations examined", "declarations_examined", 0.142),
        ("Median time per suite pass", "Wall time (µs)", "wall_ns", 0.612),
    )
    ticks = [
        f"{group}\n{row['declarations']:,}"
        for group, row in zip(("Original arrays", "Expanded arrays"), scales, strict=True)
    ]
    for title, units, field, left in columns:
        chart = figure.add_axes((left, 0.557, 0.342, 0.180))
        chart.set_title(title, loc="left", fontsize=10.6, weight="bold", pad=7)
        chart.set_ylabel(units, fontsize=9.8, labelpad=5)
        chart.spines[["top", "right"]].set_visible(False)
        chart.set_axisbelow(True)
        chart.tick_params(labelsize=9, color=EDGE, pad=3)
        chart.grid(axis="y", color=EDGE, linewidth=0.55, alpha=0.65)
        chart.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
        chart.yaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:,.0f}"))
        chart.set_xticks((0, 1), labels=ticks)
        maximum = 0.0
        for arm, offset, face, edge in (
            ("pointer", -0.22, ACCENT, ACCENT),
            ("fallback", 0.22, WHITE, DARK),
        ):
            if field == "wall_ns":
                values = [row["summary"][arm][field]["median"] / 1_000 for row in scales]
                values_text = [f"{value:,.1f}" for value in values]
            else:
                values = [row["summary"][arm][field] for row in scales]
                values_text = [f"{value:,}" for value in values]
            bars = chart.bar(
                [offset, 1 + offset],
                values,
                width=0.34,
                facecolor=face,
                edgecolor=edge,
                linewidth=1.0,
            )
            maximum = max(maximum, *values)
            chart.bar_label(bars, labels=values_text, padding=3, fontsize=8.9)
        chart.set_ylim(0, 1.24 * maximum)
        chart.set_xlim(-0.49, 1.49)
    figure.text(
        0.548,
        0.492,
        "Indexed declarations across snapshots",
        ha="center",
        va="center",
        fontsize=10.2,
    )


def _local_timing(figure: Figure, axis: Axes) -> None:
    receipt = json.loads((BENCHMARKS / "folio.json").read_bytes())
    samples = receipt["protocol"]["samples_per_series"]
    panels = (
        ("live_search_hit", "Search with hits", 0.142),
        ("live_search_miss", "Search without hits", 0.612),
    )
    states: tuple[str, str] = ("cold", "warm")
    series = {
        (workload, state): sorted(
            (
                row
                for row in receipt["measurements"]
                if row["workload"] == workload and row["cache_state"] == state
            ),
            key=lambda row: row["documents"],
        )
        for workload, _title, _left in panels
        for state in states
    }
    lower = min(row["median_ns"] for points in series.values() for row in points) / 1e9
    upper = max(row["p90_ns"] for points in series.values() for row in points) / 1e9
    label(axis, 0.045, 0.450, "FOLIO exact search", size=15.2, weight="bold")
    label(
        axis,
        0.045,
        0.419,
        f"{samples} complete searches per series · points mark medians · caps mark empirical p90",
        size=9.9,
        color=MUTED,
    )
    figure.legend(
        handles=(
            Line2D(
                [],
                [],
                color=DARK,
                linestyle="dashed",
                marker="o",
                markerfacecolor=WHITE,
                label="Cold · process cache cleared",
            ),
            Line2D(
                [], [], color=ACCENT, linestyle="solid", marker="s", label="Warm · cache reused"
            ),
        ),
        loc="lower right",
        bbox_to_anchor=(0.962, 0.443),
        frameon=False,
        ncol=2,
        fontsize=9.2,
        columnspacing=0.70,
        handletextpad=0.40,
    )
    for workload, title, left in panels:
        cold, warm = (series[workload, state] for state in states)
        if (
            not cold
            or len(cold) != len(warm)
            or any(
                a["documents"] != b["documents"]
                or a["outcome_sha256"] != b["outcome_sha256"]
                or a["samples"] != samples
                or b["samples"] != samples
                or any(
                    not 0 < row["min_ns"] <= row["median_ns"] <= row["p90_ns"] <= row["max_ns"]
                    for row in (a, b)
                )
                for a, b in zip(cold, warm, strict=True)
            )
        ):
            message = f"The exact search timings do not describe matched results for {workload}."
            raise ValueError(message)
        chart = figure.add_axes((left, 0.189, 0.342, 0.183))
        chart.set_title(title, loc="left", fontsize=10.6, weight="bold", pad=7)
        chart.set_yscale("log")
        chart.set_ylim(lower / 1.3, upper * 1.6)
        chart.yaxis.set_major_locator(LogLocator(numticks=5))
        chart.yaxis.set_major_formatter(FuncFormatter(lambda seconds, _position: f"{seconds:g}"))
        chart.yaxis.set_minor_locator(NullLocator())
        if workload == "live_search_hit":
            chart.set_ylabel("Elapsed time (s, log scale)", fontsize=9.8, labelpad=5)
        chart.spines[["top", "right"]].set_visible(False)
        chart.tick_params(labelsize=9, color=EDGE, pad=3)
        chart.grid(axis="y", color=EDGE, linewidth=0.55, alpha=0.65)
        sizes = [row["documents"] for row in cold]
        chart.set_xticks(sizes, labels=[str(size) for size in sizes])
        chart.margins(x=0.11)
        for rows, color, marker, face, line in (
            (cold, DARK, "o", WHITE, "dashed"),
            (warm, ACCENT, "s", ACCENT, "solid"),
        ):
            medians = [row["median_ns"] / 1e9 for row in rows]
            p90 = [row["p90_ns"] / 1e9 for row in rows]
            chart.vlines(sizes, medians, p90, color=color, linewidth=0.92, alpha=0.85)
            chart.plot(
                sizes,
                p90,
                color=color,
                marker="_",
                markersize=10.7,
                markeredgewidth=0.85,
                linestyle="none",
                zorder=3,
            )
            chart.plot(
                sizes,
                medians,
                color=color,
                marker=marker,
                markerfacecolor=face,
                markersize=4.6,
                linestyle=line,
                linewidth=1.1,
                zorder=4,
            )
            last = medians[-1]
            duration = f"{last:.1f} s" if last >= 1 else f"{last:.3f} s"
            chart.annotate(
                duration,
                (sizes[-1], last),
                xytext=(-7, 4),
                textcoords="offset points",
                ha="right",
                va="bottom",
                fontsize=9,
                fontweight="bold",
                color=color,
            )
    figure.supxlabel("Workspace documents searched", x=0.548, y=0.140, fontsize=10.2)


def _replay(axis: Axes) -> None:
    receipt = json.loads((BENCHMARKS / "p3if-replay.json").read_bytes())
    totals = receipt["totals"]
    cases = totals["cases"]
    sides = totals["citation_sides"]
    present, absent = totals["present_sides"], totals["absent_sides"]
    rounds = receipt["protocol"]["samples_per_case"]
    if (
        present + absent != sides
        or min(present, absent, rounds) < 1
        or cases != len(receipt["cases"])
        or sides != sum(case["citation_sides"] for case in receipt["cases"])
        or any(
            len(case["phases"]["replay_citations"]["samples_ns"]) != rounds
            for case in receipt["cases"]
        )
    ):
        message = "The citation totals in the workspace replay receipt disagree."
        raise ValueError(message)
    axis.hlines(0.116, 0.045, 0.955, color=EDGE, linewidth=0.9)
    label(
        axis,
        0.045,
        0.085,
        f"{sides * rounds:,} exact citation sides in {cases * rounds:,} fresh workspaces",
        size=13,
        weight="bold",
    )
    left = 0.045
    for count, wording, fill, ink in (
        (present, "{:,} present", DARK, WHITE),
        (absent, "{:,}\nverified absent", PALE_RED, ACCENT),
    ):
        width = 0.910 * count / sides
        axis.add_patch(Rectangle((left, 0.020), width, 0.039, facecolor=fill, edgecolor="none"))
        axis.text(
            left + width / 2,
            0.039,
            wording.format(count * rounds),
            ha="center",
            va="center",
            color=ink,
            weight="bold",
            fontsize=9.5,
            linespacing=1.0,
        )
        left += width


def _verification() -> Figure:
    figure, axis = _page(
        "Exact replay at scale",
        "VERIFICATION AND EVALUATION",
        "Prepared-source lookup and complete local search",
        title_y=0.916,
    )
    _navigation_comparison(figure, axis)
    _local_timing(figure, axis)
    _replay(axis)
    return figure


def main() -> None:
    """Write the portrait PNG previews and matching vector PDFs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    facts = {key: entry["value"] for key, entry in json.loads(FACTS.read_bytes())["facts"].items()}
    args.output.mkdir(parents=True, exist_ok=True)
    save(_inquiry(facts), args.output, "graphical-inquiry")
    save(_verification(), args.output, "graphical-verification")


if __name__ == "__main__":
    main()
