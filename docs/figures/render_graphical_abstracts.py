# ruff: noqa: INP001
"""Render the FOLIO cover diagram and the three supplementary overview plates."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib as mpl

mpl.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.offsetbox import AnnotationBbox, HPacker, TextArea
from matplotlib.patches import FancyArrowPatch, Rectangle

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent
INK = "#161616"
DARK = "#292929"
MUTED = "#525252"
RED = "#A71930"
PALE_RED = "#F8E8EB"
PALE = "#F3F3F3"
LINE = "#C4C4C4"
WHITE = "#FFFFFF"
MONO = "DejaVu Sans Mono"
type Box = tuple[float, float, float, float]

mpl.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "pdf.fonttype": 42,
        "text.color": INK,
        "figure.facecolor": WHITE,
    }
)


def _canvas(height: float) -> tuple[Figure, Axes]:
    figure, axes = plt.subplots(figsize=(8, height))
    figure.subplots_adjust(left=0, right=1, bottom=0, top=1)
    axes.set(xlim=(0, 100), ylim=(0, 100))
    axes.set_axis_off()
    return figure, axes


def _panel(
    axes: Axes,
    bounds: Box,
    face: str,
    *,
    edge: str = "none",
) -> None:
    x, y, width, height = bounds
    axes.add_patch(
        Rectangle(
            (x, y),
            width,
            height,
            facecolor=face,
            edgecolor=edge,
            linewidth=1,
        )
    )


def _text(axes: Axes, position: tuple[float, float], label: str, **style: str | float) -> None:
    attributes = {"fontsize": 14, "color": INK, "va": "center", "linespacing": 1.25}
    axes.text(*position, label, **{**attributes, **style})


def _label(axes: Axes, position: tuple[float, float], text: str, *, color: str = MUTED) -> None:
    _text(axes, position, text.upper(), fontsize=11, fontweight="bold", color=color)


def _arrow(
    axes: Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    color: str = MUTED,
) -> None:
    axes.add_patch(
        FancyArrowPatch(
            start, end, arrowstyle="-|>", mutation_scale=15, linewidth=1.35, color=color
        )
    )


def _heading(axes: Axes, title: str, detail: str) -> None:
    _text(axes, (4, 92), title, fontsize=26, fontweight="bold")
    _text(axes, (4, 83), detail, fontsize=13.2, color=MUTED)
    axes.plot([4, 96], [77, 77], color=INK, linewidth=1.0)


def _cover_snapshot(axes: Axes, x: float, *, changed: bool) -> None:
    """Sketch one relation with the same process and perspective in both stages."""
    center = (x, 65.1)
    property_end = (x - (6.6 if changed else 5.2), 61.8 if changed else 63.3)
    endpoints = (
        (property_end, "o", RED if changed else DARK),
        ((x, 69.0), "s", DARK),
        ((x + 5.2, 63.3), "D", DARK),
    )
    for endpoint, marker, color in endpoints:
        axes.plot([center[0], endpoint[0]], [center[1], endpoint[1]], color=color, linewidth=1.25)
        axes.scatter(*endpoint, s=23, color=color, marker=marker, zorder=3)
    axes.scatter(*center, s=26, facecolors=WHITE, edgecolors=DARK, linewidths=1.1, zorder=3)
    label = "After" if changed else "Before"
    _text(axes, (x, 58.5), label, fontsize=11.5, fontweight="bold", ha="center")


def _cover() -> Figure:
    figure, axes = _canvas(6.4)
    axes.plot([3, 97], [96.4, 96.4], color=RED, linewidth=2.7, solid_capstyle="butt")
    _label(axes, (3, 92), "Graphical abstract", color=RED)
    _text(
        axes,
        (3, 83.8),
        "FOLIO connects sources to review",
        fontsize=28,
        fontweight="bold",
    )

    axes.hlines(78.2, 3, 97, color=LINE, linewidth=0.85)
    _text(axes, (3, 74.8), "Local documents", fontsize=16.5, fontweight="bold")
    _text(axes, (51, 74.8), "P3IF graph snapshots", fontsize=16.5, fontweight="bold")
    axes.vlines(47.6, 40.7, 77, color=LINE, linewidth=0.85)

    _panel(axes, (4.2, 49.6, 10.9, 16.3), PALE, edge=LINE)
    _panel(axes, (3, 51.0, 10.9, 16.3), WHITE, edge=DARK)
    axes.hlines((63.5, 60.7, 54.5), 5, 11.9, color=LINE, linewidth=1.3)
    _panel(axes, (4.3, 56.6, 9.6, 2.8), PALE_RED)
    axes.hlines(58, 5, 13.9, color=RED, linewidth=1.3)
    _text(axes, (17, 64.4), "TXT · MD · DOCX · PDF", fontsize=12.2, fontweight="bold")
    _text(axes, (17, 55.7), "Extract text and select\nan exact codepoint range.", fontsize=12.6)
    _text(axes, (3, 44), "Replay the quote against its source.", fontsize=12.1, color=MUTED)

    _cover_snapshot(axes, 62, changed=False)
    _cover_snapshot(axes, 86, changed=True)
    _arrow(axes, (69.1, 65.1), (77.4, 65.1), color=RED)
    _text(
        axes,
        (51, 51),
        "Match stable IDs and compare property,\nprocess, and perspective endpoints.",
        fontsize=12.3,
    )
    _text(
        axes,
        (51, 43.5),
        "Cite original JSON declarations\nor verify absence.",
        fontsize=11.9,
        linespacing=1.0,
        color=RED,
    )

    _arrow(axes, (22, 40.5), (22, 35.2), color=MUTED)
    _arrow(axes, (74, 40.5), (74, 35.2), color=RED)
    _panel(axes, (3, 26.9, 94, 8.1), INK)
    _text(
        axes,
        (5.5, 31.0),
        "Retain the source and anchor each present quotation",
        fontsize=16.3,
        color=WHITE,
        fontweight="bold",
    )

    axes.vlines(4.4, 6.0, 26.9, color=RED, linewidth=1.35)
    for y, name, detail in (
        (
            22.2,
            "Scope the inquiry",
            (
                "Select passages and an interpretive frame.\n"
                "P3IF axes with entries yield local frames."
            ),
        ),
        (13.8, "Assess and review", "Attribute judgments, revisions, and review decisions."),
        (5.9, "Inspect or export", "Read the local record or export an offline viewer."),
    ):
        axes.scatter(4.4, y, s=23, color=RED, zorder=3)
        _text(axes, (7.4, y), name, fontsize=13.7, fontweight="bold")
        _text(axes, (35.6, y), detail, fontsize=12.4)
    axes.hlines((17.7, 9.8), 7.4, 97, color=LINE, linewidth=0.85)
    return figure


def _highlighted_json(axes: Axes, source: str, start: int, stop: int) -> float:
    parts = (
        (source[:start], INK, "normal"),
        (source[start:stop], RED, "bold"),
        (source[stop:], INK, "normal"),
    )
    texts = [
        TextArea(
            part,
            textprops={"fontfamily": MONO, "fontsize": 16, "color": color, "fontweight": weight},
        )
        for part, color, weight in parts
    ]
    row = HPacker(children=texts, align="baseline", pad=0, sep=0)
    axes.add_artist(
        AnnotationBbox(row, (7, 62.5), frameon=False, box_alignment=(0, 0.5), annotation_clip=False)
    )
    # Aim the leader at the selected value instead of the middle of the full JSON row.
    axes.get_figure(root=True).canvas.draw()
    bounds = axes.transData.inverted().transform(texts[1].get_window_extent().get_points())
    return float((bounds[0, 0] + bounds[1, 0]) / 2)


def _source_replay() -> Figure:
    figure, axes = _canvas(5.2)
    _heading(
        axes,
        "Two ranges for one JSON quotation",
        "Exact citation in a synthetic UTF-8 snapshot",
    )
    source = '{"note":"π","properties":[{"id":"p"}]}'
    quote = '{"id":"p"}'
    start = source.index(quote)
    stop = start + len(quote)
    byte_start = len(source[:start].encode())
    byte_stop = len(source[:stop].encode())
    digest = sha256(quote.encode()).hexdigest()

    _panel(axes, (4, 55, 92, 18), PALE)
    _label(axes, (7, 69), "Retained JSON")
    highlight = _highlighted_json(axes, source, start, stop)
    _arrow(axes, (highlight, 58.5), (highlight, 47), color=RED)

    _panel(axes, (4, 26, 35, 20.5), WHITE, edge=LINE)
    _label(axes, (7, 40.5), "JSON Pointer")
    _text(axes, (7, 32.8), "/properties/0", fontsize=16, fontfamily=MONO, fontweight="bold")
    _panel(axes, (43, 26, 53, 20.5), PALE_RED)
    axes.plot([46, 93], [36.2, 36.2], color=LINE, linewidth=0.8)
    for y, label, value in (
        (41, "Codepoints", f"[{start}, {stop})"),
        (31, "UTF-8 bytes", f"[{byte_start}, {byte_stop})"),
    ):
        _label(axes, (46, y), label)
        _text(
            axes,
            (93, y),
            value,
            fontsize=16,
            fontfamily=MONO,
            fontweight="bold",
            color=RED,
            ha="right",
        )
    _text(axes, (4, 20.5), f"Quotation SHA-256  {digest[:12]}…", fontsize=12, color=MUTED)
    axes.plot([4, 96], [16, 16], color=LINE, linewidth=0.85)
    _text(
        axes,
        (4, 11),
        "π makes each byte offset one greater than its codepoint offset.",
        fontsize=13.4,
        fontweight="bold",
    )
    _text(
        axes,
        (4, 5.4),
        "A verified absence binds a null quotation span to the source digest.",
        fontsize=12,
        color=MUTED,
    )
    return figure


def _review_lineage() -> Figure:
    figure, axes = _canvas(5.7)
    _heading(
        axes,
        "A review for each assessment",
        "A synthetic inquiry with symbolic record labels and a simulated reviewer",
    )
    columns = (4, 36, 68)
    for x, label in zip(columns, ("Inquiry scope", "Assessment", "Recorded review"), strict=True):
        _label(axes, (x, 70), label)
    for y, face, color, cards in (
        (
            46,
            WHITE,
            INK,
            (
                ("I1", "Selects q1"),
                ("A1", "Assesses q1 in I1"),
                ("R1", "Changes requested\nExamine the follow-up"),
            ),
        ),
        (
            17,
            PALE_RED,
            RED,
            (
                ("I2", "Selects q1 and q2"),
                ("A2", "Assesses q1 in I2\nCites follow-up q2"),
                ("R2", "Approved\nKeep the qualification"),
            ),
        ),
    ):
        for x, (identity, detail) in zip(columns, cards, strict=True):
            _panel(axes, (x, y, 28, 20), face, edge=color)
            _text(axes, (x + 2.2, y + 14.9), identity, fontsize=18, fontweight="bold", color=color)
            _text(axes, (x + 2.2, y + 6.8), detail, fontsize=12.5, linespacing=1.12)
        for x in (32, 64):
            _arrow(axes, (x, y + 10), (x + 4, y + 10), color=color)

    _arrow(axes, (12, 46), (12, 37), color=RED)
    _text(axes, (14, 41.3), "Adds q2", fontsize=11.8, color=MUTED)
    axes.plot([82, 82, 50], [46, 40.7, 40.7], color=RED, linewidth=1.35)
    _arrow(axes, (50, 40.7), (50, 37), color=RED)
    _text(axes, (66, 43.7), "A2 follows R1", fontsize=11.8, color=MUTED, ha="center")
    axes.plot([4, 96], [11.3, 11.3], color=LINE, linewidth=0.85)
    _text(
        axes,
        (4, 6.6),
        "Both assessments target q1. The revision cites follow-up q2 as evidence.",
        fontsize=12.5,
        color=MUTED,
    )
    return figure


def _evidence() -> Figure:
    benchmarks = ROOT.parent / "benchmark-data"
    replay = json.loads((benchmarks / "p3if-replay.json").read_bytes())
    navigation = json.loads((benchmarks / "p3if-navigation.json").read_bytes())
    folio = json.loads((benchmarks / "folio.json").read_bytes())
    cases = replay["totals"]["cases"]
    sides = replay["totals"]["citation_sides"]
    rounds = replay["protocol"]["samples_per_case"]
    sizes = ", ".join(str(size) for size in folio["protocol"]["sizes"])
    samples = folio["protocol"]["samples_per_series"]

    figure, axes = _canvas(4.75)
    _heading(
        axes,
        "Each check has a different unit",
        "Software reproduction and timing measurements",
    )
    for x, heading in ((4, "Check"), (43, "Unit and measurement boundary")):
        _label(axes, (x, 68), heading)
    for y, claim, unit, boundary, color in (
        (
            53,
            "FOLIO citation replay",
            f"{sides * rounds:,} citation checks in {cases * rounds:,} fresh workspaces",
            f"{rounds:,} rounds over the same {cases} public fixture pairs",
            INK,
        ),
        (
            32,
            "P3IF lookup benchmark",
            f"{len(navigation['cases'])} original pairs across {navigation['repeats']:,} rounds",
            "Timed lookups with source structures prepared",
            INK,
        ),
        (
            11,
            "FOLIO workload timing",
            f"{sizes} synthetic documents",
            f"{samples} observations per timed series",
            RED,
        ),
    ):
        axes.plot([4, 96], [y + 9, y + 9], color=LINE, linewidth=0.9)
        _text(axes, (4, y), claim, fontsize=14.1, fontweight="bold", color=color)
        _text(axes, (43, y + 1.2), unit, fontsize=12.75)
        _text(axes, (43, y - 4.3), boundary, fontsize=11.55, color=MUTED)
    return figure


def main() -> None:
    """Generate one PDF and one PNG for each graphical abstract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for name, draw in (
        ("graphical-cover", _cover),
        ("graphical-source-replay", _source_replay),
        ("graphical-review-lineage", _review_lineage),
        ("graphical-evidence", _evidence),
    ):
        figure = draw()
        figure.savefig(
            args.output / f"{name}.pdf",
            metadata={"Creator": "FOLIO", "CreationDate": None, "ModDate": None},
        )
        figure.savefig(args.output / f"{name}.png", dpi=200, metadata={"Software": "FOLIO"})
        plt.close(figure)


if __name__ == "__main__":
    main()
