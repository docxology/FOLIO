# ruff: noqa: INP001
"""Regenerate FOLIO manuscript diagrams with Matplotlib."""

from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib as mpl

mpl.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent
WORKED_INQUIRY_SOURCE = ROOT.parents[1] / "examples/worked-inquiry.txt"
WORKED_INQUIRY_SPANS = ((0, 51), (52, 114))
P3IF_COMMIT = "9c7df292e68c8593c9ac7595936fa6afbeff7c89"
INK = "#161616"
DARK = "#292929"
MUTED = "#525252"
ACCENT = "#A71930"
PALE_RED = "#F8E8EB"
NEUTRAL = "#F3F3F3"
EDGE = "#C4C4C4"
WHITE = "#FFFFFF"

# Keep the plotting interface used by the companion generators.
NAVY, TEAL, ORANGE = DARK, ACCENT, ACCENT
PALE_BLUE, PALE_GREEN, PALE_ORANGE, FAINT = NEUTRAL, PALE_RED, PALE_RED, NEUTRAL

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "text.color": INK,
        "axes.labelcolor": INK,
        "axes.edgecolor": EDGE,
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.titlecolor": INK,
        "axes.grid": False,
        "pdf.fonttype": 42,
    }
)


def make_canvas(height: float, *, width: float = 8.3) -> tuple[Figure, Axes]:
    """Create a page-width canvas for normalized diagrams."""
    figure = plt.figure(figsize=(width, height), facecolor=WHITE)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set(xlim=(0, 1), ylim=(0, 1))
    axis.set_axis_off()
    return figure, axis


def rounded_box(
    axis: Axes, bounds: tuple[float, float, float, float], color: str, edge: str = EDGE
) -> None:
    """Draw a solid vector box behind the labeled objects."""
    x, y, width, height = bounds
    axis.add_patch(
        FancyBboxPatch(
            (x, y),
            width,
            height,
            boxstyle="round,pad=0.008,rounding_size=0.018",
            facecolor=color,
            edgecolor=edge,
            linewidth=0.85,
            zorder=1,
        )
    )


def label(  # noqa: PLR0913
    axis: Axes,
    x: float,
    y: float,
    content: str,
    *,
    size: float = 11,
    color: str = INK,
    weight: str = "normal",
    mono: bool = False,
) -> None:
    """Draw a readable left-aligned label."""
    axis.text(
        x,
        y,
        content,
        fontsize=size,
        color=color,
        fontweight=weight,
        fontfamily="DejaVu Sans Mono" if mono else "DejaVu Sans",
        ha="left",
        va="center",
        linespacing=1.35,
        zorder=3,
    )


def arrow(axis: Axes, start: tuple[float, float], end: tuple[float, float]) -> None:
    """Draw a directional dependency or processing step."""
    axis.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=12,
            shrinkA=0,
            shrinkB=0,
            linewidth=1.05,
            edgecolor=MUTED,
            facecolor=MUTED,
            zorder=2,
        )
    )


def card(  # noqa: PLR0913
    axis: Axes,
    bounds: tuple[float, float, float, float],
    title: str,
    detail: str,
    color: str,
    *,
    dark: bool = False,
) -> None:
    """Place an annotated record group with consistent typographic hierarchy."""
    x, y, _width, height = bounds
    rounded_box(axis, bounds, color, color if dark else EDGE)
    label(
        axis,
        x + 0.016,
        y + height * 0.73,
        title,
        size=11.5,
        color=WHITE if dark else INK,
        weight="bold",
    )
    label(axis, x + 0.016, y + height * 0.34, detail, size=10.4, color=WHITE if dark else MUTED)


DECISION_STYLES = {
    "approved": (ACCENT, WHITE, ACCENT),
    "changes_requested": (PALE_RED, ACCENT, ACCENT),
    "unreviewed": (WHITE, DARK, MUTED),
}


def badge(  # noqa: PLR0913
    axis: Axes,
    x: float,
    y: float,
    content: str,
    style: str,
    *,
    size: float = 9.0,
) -> None:
    """Draw a reviewer decision or evidence state as a compact vector pill."""
    face, ink, edge = DECISION_STYLES[style]
    axis.text(
        x,
        y,
        content,
        fontsize=size,
        color=ink,
        fontweight="bold",
        fontfamily="DejaVu Sans",
        ha="left",
        va="center",
        zorder=4,
        bbox={
            "boxstyle": "round,pad=0.28",
            "facecolor": face,
            "edgecolor": edge,
            "linewidth": 0.85,
        },
    )


def footer(axis: Axes, y: float, content: str) -> None:
    """Name the inputs and generator that let a reader rebuild the figure."""
    label(axis, 0.044, y, content, size=7.9, color=MUTED, mono=True)


def architecture() -> Figure:
    """Draw the repository's retained record and projection layers."""
    figure, axis = make_canvas(4.9)
    label(axis, 0.044, 0.941, "Exact citations anchor the inquiry record", size=19, weight="bold")
    label(
        axis,
        0.044,
        0.882,
        "Source replay follows retained bytes. Review follows the recorded judgment.",
        color=MUTED,
    )
    groups = (
        (
            0.605,
            "SOURCE AND CITATION",
            DARK,
            (
                ("Original source", "UTF-8, DOCX, PDF\nP3IF interchange JSON", NEUTRAL),
                ("Source and text", "Original and extracted text\nwith separate digests", NEUTRAL),
                (
                    "Document and anchor",
                    "Parser, revision, quotation\nand surrounding context",
                    NEUTRAL,
                ),
            ),
        ),
        (
            0.317,
            "INQUIRY AND REVIEW",
            ACCENT,
            (
                ("Frame and choices", "Alternative positions,\nrelations and constraints", NEUTRAL),
                ("Inquiry scope", "Selected documents,\nanchors and frames", NEUTRAL),
                (
                    "Judgment and review",
                    "Evidence, run provenance\nand attributed successors",
                    PALE_RED,
                ),
            ),
        ),
    )
    columns = (0.044, 0.372, 0.700)
    width, height = 0.253, 0.162
    for bottom, category, color, entries in groups:
        label(axis, columns[0], bottom + 0.212, category, size=9.6, color=color, weight="bold")
        for left, (heading, detail, fill) in zip(columns, entries, strict=True):
            card(axis, (left, bottom, width, height), heading, detail, fill)
        middle = bottom + height / 2
        for left, following in pairwise(columns):
            arrow(axis, (left + width + 0.013, middle), (following - 0.013, middle))
    axis.plot((0.826, 0.826, 0.498), (0.592, 0.555, 0.555), color=MUTED, lw=1.05, zorder=2)
    arrow(axis, (0.498, 0.555), (0.498, 0.492))
    rounded_box(axis, (0.044, 0.084, 0.909, 0.137), DARK, DARK)
    label(axis, 0.060, 0.169, "READ AND INSPECT", weight="bold", size=9.6, color=WHITE)
    label(
        axis,
        0.060,
        0.120,
        "CLI   ·   Loopback dashboard   ·   Offline viewer",
        size=12,
        color=WHITE,
    )
    for x in (0.498, 0.826):
        arrow(axis, (x, 0.304), (x, 0.235))
    label(axis, 0.044, 0.034, "Arrows follow data dependencies.", color=MUTED, size=9.5)
    return figure


def provenance_replay() -> Figure:
    """Distinguish codepoint ranges, byte ranges, and verified absence."""
    before = '{"note":"π","properties":[{"id":"p"}]}'
    after = '{"note":"π","properties":[]}'
    quote = '{"id":"p"}'
    start = before.index(quote)
    end = start + len(quote)
    start_byte = len(before[:start].encode())
    end_byte = len(before[:end].encode())
    before_hash = sha256(before.encode()).hexdigest()[:12]
    after_hash = sha256(after.encode()).hexdigest()[:12]
    quote_hash = sha256(quote.encode()).hexdigest()[:12]
    figure, axis = make_canvas(5.15)
    label(
        axis,
        0.044,
        0.937,
        "An exact quotation or a verified absence",
        size=19,
        weight="bold",
    )
    label(
        axis,
        0.044,
        0.871,
        "Property p in two synthetic UTF-8 JSON fragments",
        size=11.2,
        color=MUTED,
    )
    insets = (
        (0.044, "Before", "Declaration present", before, before_hash, PALE_RED, ACCENT),
        (0.516, "After", "Verified absence", after, after_hash, NEUTRAL, DARK),
    )
    for x, role, state, fragment, source_hash, tint, ink in insets:
        rounded_box(axis, (x, 0.244, 0.439, 0.540), WHITE)
        rounded_box(axis, (x, 0.712, 0.439, 0.072), tint)
        label(axis, x + 0.014, 0.750, role, size=12.3, weight="bold", color=INK)
        label(axis, x + 0.133, 0.750, state, size=11.4, weight="bold", color=ink)
        label(axis, x + 0.014, 0.655, fragment, mono=True, size=10.15)
        label(
            axis,
            x + 0.014,
            0.597,
            f"Source SHA-256  {source_hash}…",
            mono=True,
            color=MUTED,
            size=9.8,
        )
        axis.plot((x + 0.014, x + 0.425), (0.55, 0.55), color=EDGE, lw=0.7, zorder=2)
    proof = (
        (0.506, "JSON Pointer", "/properties/0"),
        (0.451, "Codepoint span", f"[{start}, {end})"),
        (0.396, "UTF-8 byte span", f"[{start_byte}, {end_byte})"),
        (0.341, "Exact quote", quote),
        (0.286, "Quote SHA-256", f"{quote_hash}…"),
    )
    for y, field, value in proof:
        label(axis, 0.058, y, field, size=10.0, weight="bold")
        label(axis, 0.222, y, value, size=10.1, color=ACCENT, mono=True)
    label(axis, 0.530, 0.508, "span = null", mono=True, size=12.5, weight="bold", color=DARK)
    label(
        axis,
        0.530,
        0.419,
        "The verified source contains no\nproperty with ID p.",
        size=11.3,
        color=MUTED,
    )
    label(
        axis,
        0.044,
        0.158,
        "Why the start offsets differ",
        size=11.8,
        weight="bold",
    )
    label(
        axis,
        0.044,
        0.105,
        "The preceding π uses one codepoint and two UTF-8 bytes.",
        size=10.8,
    )
    footer(axis, 0.039, "Synthetic UTF-8 examples · Half-open ranges · SHA-256 prefixes")
    return figure


def _figure_title(axis: Axes, title: str, subtitle: str) -> None:
    label(axis, 0.044, 0.940, title, size=17, weight="bold")
    label(axis, 0.044, 0.875, subtitle, color=MUTED)


def assessment_lineage() -> Figure:
    """Draw the synthetic worked example as two linked publication histories."""
    figure, axis = make_canvas(5.1)
    _figure_title(
        axis,
        "Two histories survive the same correction",
        "The inquiry adds evidence. Each review remains attached to its assessment.",
    )
    label(axis, 0.044, 0.795, "INQUIRY MEMBERSHIP", color=DARK, weight="bold", size=9.7)
    card(
        axis,
        (0.044, 0.599, 0.416, 0.165),
        "I1 · Initial inquiry",
        "Selects q1 [0, 51)\nIncludes the causal frame",
        NEUTRAL,
    )
    card(
        axis,
        (0.544, 0.599, 0.409, 0.165),
        "I2 · successor inquiry",
        "Retains q1 and adds q2 [52, 114)\nKeeps the same frame",
        PALE_RED,
    )
    arrow(axis, (0.473, 0.681), (0.532, 0.681))
    label(
        axis,
        0.044,
        0.541,
        "ASSESSMENT PUBLICATION AND REVIEW",
        color=ACCENT,
        weight="bold",
        size=9.7,
    )
    stages = (
        (0.044, "A1 · authored", "Run r1 targets q1", NEUTRAL, "Unreviewed", "unreviewed"),
        (
            0.282,
            "R1 · reviews A1",
            "Asks to check q2",
            WHITE,
            "Changes requested",
            "changes_requested",
        ),
        (0.520, "A2 · revised", "Run r2 cites q2", NEUTRAL, "Unreviewed", "unreviewed"),
        (0.758, "R2 · reviews A2", "Checks fresh wording", PALE_RED, "Approved", "approved"),
    )
    for x, title, detail, color, decision, style in stages:
        rounded_box(axis, (x, 0.274, 0.195, 0.222), color)
        label(axis, x + 0.015, 0.454, title, size=11.4, weight="bold")
        label(axis, x + 0.015, 0.397, detail, size=10, color=MUTED)
        badge(axis, x + 0.017, 0.328, decision, style, size=9)
    for x, *_ in stages[:-1]:
        arrow(axis, (x + 0.206, 0.385), (x + 0.226, 0.385))
    rounded_box(axis, (0.044, 0.090, 0.909, 0.116), NEUTRAL)
    label(axis, 0.061, 0.165, "Every successor names its predecessor.", weight="bold")
    label(
        axis,
        0.061,
        0.124,
        "The target and frame stay fixed. Review records preserve their own UTC times.",
        color=MUTED,
        size=10.3,
    )
    footer(axis, 0.037, "Synthetic trial-note fixture · simulated assessor and reviewer")
    return figure


def _worked_quotations() -> tuple[str, ...]:
    source = WORKED_INQUIRY_SOURCE.read_bytes().decode("utf-8")
    quotes = tuple(source[start:stop] for start, stop in WORKED_INQUIRY_SPANS)
    if source != "\n".join((*quotes, "")) or any("\n" in quote for quote in quotes):
        message = "The synthetic inquiry fixture no longer matches its retained spans."
        raise ValueError(message)
    return quotes


def _reasoning_panel(  # noqa: PLR0913
    axis: Axes,
    left: float,
    heading: tuple[str, str],
    observation: str,
    background: str,
    *,
    decision: tuple[str, str, str],
) -> None:
    title, scope = heading
    verdict, style, explanation = decision
    rounded_box(axis, (left, 0.212, 0.427, 0.393), background)
    text_left = left + 0.019
    label(axis, text_left, 0.559, title, weight="bold", size=13)
    label(axis, text_left, 0.518, scope, color=MUTED, size=10.7)
    label(axis, text_left, 0.456, "ASSESSMENT", color=DARK, weight="bold", size=9.7)
    label(axis, text_left, 0.406, observation, size=10.9)
    badge(axis, text_left + 0.003, 0.326, verdict, style, size=9.7)
    label(axis, text_left, 0.266, explanation, size=10.6)


def worked_inquiry() -> Figure:
    """Show how two exact passages support an approved but bounded assessment."""
    figure, axis = make_canvas(6.05)
    _figure_title(
        axis,
        "One added passage changes the judgment",
        "A synthetic trial note with simulated reviewers. The causal question remains open.",
    )
    label(
        axis,
        0.044,
        0.812,
        "EXACT QUOTATIONS AND CODEPOINT SPANS",
        color=DARK,
        weight="bold",
        size=9.9,
    )
    styles = ((0.725, NEUTRAL, DARK), (0.648, PALE_RED, ACCENT))
    rows = zip(styles, WORKED_INQUIRY_SPANS, _worked_quotations(), strict=True)
    for number, ((y, fill, ink), (start, stop), quote) in enumerate(rows, start=1):
        rounded_box(axis, (0.044, y, 0.909, 0.049), fill)
        text_y = y + 0.0245
        label(
            axis,
            0.061,
            text_y,
            f"q{number} [{start}, {stop})",
            mono=True,
            size=9.9,
            color=ink,
            weight="bold",
        )
        label(axis, 0.238, text_y, quote, mono=True, size=10.3)

    _reasoning_panel(
        axis,
        0.044,
        ("I1 · initial inquiry", "Selects q1. A1 assesses q1."),
        "q1 reports improvement after treatment.\nNatural recovery is unmentioned in q1.",
        WHITE,
        decision=(
            "R1 · Changes requested",
            "changes_requested",
            "The reviewer asks the author to\nexamine the follow-up.",
        ),
    )
    _reasoning_panel(
        axis,
        0.526,
        ("I2 · expanded inquiry", "Selects q1 and q2. A2 still assesses q1."),
        "q2 names natural recovery as a possible\ncause. A2 cites q2 for that possibility.",
        PALE_RED,
        decision=(
            "R2 · Approved",
            "approved",
            "The reviewer accepts the wording\nwithin the larger inquiry scope.",
        ),
    )
    arrow(axis, (0.482, 0.559), (0.514, 0.559))
    rounded_box(axis, (0.044, 0.061, 0.909, 0.106), NEUTRAL)
    label(axis, 0.061, 0.128, "What the approved wording establishes", weight="bold", size=11.4)
    label(
        axis,
        0.061,
        0.088,
        "The note reports improvement. The follow-up names natural recovery as a possibility.",
        size=10.3,
    )
    footer(axis, 0.024, "Fixture examples/worked-inquiry.txt · replay examples/worked_inquiry.py")
    return figure


EVIDENCE_STATES = (
    (
        "Source replay",
        "One requested citation side",
        (
            ("verified presence", "The source contains\nthe requested object.", NEUTRAL),
            ("verified absence", "The source lacks the\nrequested kind and ID.", NEUTRAL),
            ("unavailable", "The required source cannot\nbe read.", PALE_RED),
            ("mismatch", "The replay differs from\nthe expected identity.", PALE_RED),
        ),
    ),
    (
        "Assessment position",
        "One anchor, frame and position",
        (
            ("not_assessed", "No judgment was recorded\nfor the position.", WHITE),
            ("not_observed", "The assessor reports no\ninstance in the span.", NEUTRAL),
            ("abstained", "The assessor declined\nto judge the position.", WHITE),
        ),
    ),
    (
        "P3IF relationship score",
        "One value from the producer",
        (
            ("omitted", "The score field is absent.", WHITE),
            ("null", "The field explicitly has\nno numeric value.", WHITE),
            ("reported zero", "The field declares the\nnumeric value zero.", NEUTRAL),
        ),
    ),
)


def evidence_states() -> Figure:
    """Separate unavailable, unassessed and unreported evidence."""
    figure, axis = make_canvas(5.95)
    _figure_title(
        axis,
        "Replay, judgment and score answer different questions",
        "Read each column independently. A status in one column carries no verdict in another.",
    )
    for column, (heading, scope, states) in enumerate(EVIDENCE_STATES):
        left = 0.044 + 0.312 * column
        rounded_box(axis, (left, 0.139, 0.285, 0.681), WHITE)
        label(axis, left + 0.015, 0.775, heading, weight="bold", size=11.7)
        label(axis, left + 0.015, 0.737, scope, color=MUTED, size=9.6)
        for row, (name, detail, fill) in enumerate(states):
            bottom = 0.588 - 0.139 * row
            rounded_box(axis, (left + 0.012, bottom, 0.261, 0.118), fill)
            label(
                axis,
                left + 0.024,
                bottom + 0.090,
                name,
                weight="bold",
                size=10.7,
                color=ACCENT if fill == PALE_RED else INK,
                mono=True,
            )
            label(axis, left + 0.024, bottom + 0.030, detail, size=10.2, color=MUTED)
    label(
        axis,
        0.044,
        0.091,
        "Only a verified source supports an absence verdict.",
        weight="bold",
        size=11.4,
    )
    footer(axis, 0.041, "Record contracts src/folio/assessment.py · Replay criteria docs/p3if.md")
    return figure


SCOPE_VIEWS = (
    (
        "I1 · Initial inquiry",
        "q1",
        "projected",
        "Outside selection",
        "1 of 1 · 0 excluded",
        "Undefined",
    ),
    (
        "I2 · Successor inquiry",
        "q1 and q2",
        "authored_here",
        "Selected",
        "1 of 1 · 1 excluded",
        "1 of 1 · q2 credited",
    ),
)


def scope_projection() -> Figure:
    """Show how each inquiry version reports the same reviewed assessment."""
    figure, axis = make_canvas(4.65, width=7.45)
    _figure_title(
        axis,
        "Both inquiry versions show the same approval",
        "R2 assesses q1 under the same causal frame and cites q2 as a witness.",
    )
    rounded_box(axis, (0.044, 0.706, 0.909, 0.105), NEUTRAL)
    badge(axis, 0.068, 0.757, "R2 · Approved", "approved", size=10.9)
    label(axis, 0.315, 0.777, "Natural recovery · observed", weight="bold", size=13)
    label(axis, 0.315, 0.725, "Authored in I2", color=MUTED, size=11)
    columns = (0.062, 0.365, 0.661)
    headings = ("Scope and coverage", *(view[0] for view in SCOPE_VIEWS))
    for x, title in zip(columns, headings, strict=True):
        label(axis, x, 0.646, title, weight="bold", size=11.3)
    axis.hlines(0.612, 0.044, 0.952, color=DARK, linewidth=0.9)
    names = ("Selected anchors", "Scope label", "Witness q2", "Target coverage", "Passage coverage")
    initial = SCOPE_VIEWS[0][1:]
    successor = SCOPE_VIEWS[1][1:]
    for row, values in enumerate(zip(names, initial, successor, strict=True)):
        y = 0.567 - 0.076 * row
        if row % 2 == 0:
            axis.axhspan(y - 0.031, y + 0.031, 0.044, 0.952, color=NEUTRAL, zorder=0)
        for column, (x, value) in enumerate(zip(columns, values, strict=True)):
            label(
                axis,
                x,
                y,
                value,
                size=11.2,
                mono=row == 1 and column != 0,
                color=ACCENT if column == len(columns) - 1 and row in {1, 4} else INK,
                weight="bold" if column != 0 else "normal",
            )
    axis.hlines(0.218, 0.044, 0.952, color=EDGE, linewidth=0.85)
    label(
        axis,
        0.044,
        0.151,
        "q2 carries the observation in the I2 passage count.",
        weight="bold",
        size=11.7,
    )
    label(
        axis,
        0.044,
        0.098,
        "I2 excludes q2 from target coverage because it has no assessment of its own.",
        size=10.4,
        color=MUTED,
    )
    footer(axis, 0.035, "Values checked by examples/worked_inquiry.py · simulated roles")
    return figure


def ordinal_transition() -> Figure:
    """Show the endpoints of one synthetic stable relationship in two snapshots."""
    figure, axis = make_canvas(4.05, width=7.45)
    _figure_title(
        axis,
        "One relationship keeps its ID across a rewire",
        "Property and process change endpoints. The perspective stays fixed.",
    )
    rounded_box(axis, (0.044, 0.724, 0.908, 0.080), NEUTRAL)
    label(
        axis, 0.063, 0.763, "R17 · same relationship ID in both snapshots", weight="bold", size=12.5
    )
    for x, title in (
        (0.065, "Endpoint"),
        (0.322, "Before · stage 1"),
        (0.624, "After · stage 2"),
    ):
        label(axis, x, 0.642, title, weight="bold", size=11.7)
    axis.hlines(0.597, 0.044, 0.952, color=DARK, linewidth=0.9)
    endpoints = (
        ("Property", "P1", "P2", "Changed"),
        ("Process", "Q2", "Q1", "Changed"),
        ("Perspective", "V2", "V2", "Retained"),
    )
    for row, (name, before, after, status) in enumerate(endpoints):
        middle = 0.517 - 0.131 * row
        changed = before != after
        fill, ink = (PALE_RED, ACCENT) if changed else (NEUTRAL, DARK)
        axis.axhspan(middle - 0.053, middle + 0.053, 0.044, 0.952, color=fill, zorder=0)
        label(axis, 0.065, middle, name, weight="bold", size=12)
        label(axis, 0.359, middle, before, weight="bold", size=14.5, mono=True)
        arrow(axis, (0.462, middle), (0.580, middle))
        label(axis, 0.650, middle, after, color=ink, weight="bold", size=14.5, mono=True)
        label(axis, 0.782, middle, status, color=ink, size=10.6, weight="bold")
    label(
        axis,
        0.044,
        0.092,
        "Stages show comparison order. Endpoint codes identify categories.",
        size=10.9,
        color=MUTED,
    )
    return figure


def save(figure: Figure, destination: Path, name: str) -> None:
    """Write matching raster and vector figures without generated PDF dates."""
    figure.savefig(
        destination / f"{name}.pdf",
        metadata={"Creator": "FOLIO manuscript figures", "CreationDate": None, "ModDate": None},
    )
    figure.savefig(destination / f"{name}.png", dpi=240)
    plt.close(figure)


def main() -> None:
    """Regenerate the static manuscript diagrams."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    save(architecture(), arguments.output, "architecture")
    save(provenance_replay(), arguments.output, "provenance-replay")
    save(ordinal_transition(), arguments.output, "ordinal-transition")
    save(assessment_lineage(), arguments.output, "assessment-lineage")
    save(evidence_states(), arguments.output, "evidence-states")
    save(worked_inquiry(), arguments.output, "worked-inquiry")
    save(scope_projection(), arguments.output, "scope-projection")


if __name__ == "__main__":
    main()
