# ruff: noqa: INP001
"""Render the four P3IF and FOLIO figures, with optional exact public-case verification."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

from render import (
    ACCENT,
    DARK,
    EDGE,
    INK,
    MUTED,
    NEUTRAL,
    P3IF_COMMIT,
    PALE_RED,
    ROOT,
    WHITE,
    WORKED_INQUIRY_SPANS,
    arrow,
    badge,
    footer,
    label,
    make_canvas,
    rounded_box,
    save,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

KEY_SHA256 = "4fb4289eba24307bcb78e01082a6732eedb2cfed8a337f2d056578d1401c017a"
DATA = ROOT / "p3if-a04-figure-data.json"
ROLES = ("before", "after")
A04_DATA_LINK = "docs/figures/p3if-a04-figure-data.json"
EVENT_ORDER = (
    ("rewired_relationship", "Rewired relationship"),
    ("removed_property", "Removed property"),
    ("added_property", "Added property"),
)


@dataclass(frozen=True)
class Side:
    """Exact quotation coordinates in one verified original snapshot."""

    pointer: str
    start_byte: int
    end_byte: int
    start_char: int
    end_char: int
    source_sha256: str
    quote_sha256: str


@dataclass(frozen=True)
class Event:
    """A stable typed declaration and its two source roles."""

    id: str
    kind: str
    label: str | None
    before: Side | None
    after: Side | None

    def citation(self, role: str) -> Side | None:
        """Return the source proof for the selected role."""
        return self.before if role == "before" else self.after


@dataclass(frozen=True)
class Member:
    """A stable axis identity and its display label."""

    id: str
    label: str


@dataclass(frozen=True)
class Case:
    """The display projection restricted to the exact A04 fixture pair."""

    events: dict[str, Event]
    fixed_axis_members: dict[str, Member]
    source_sha256: dict[str, str]


def _expect(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def read_case() -> Case:
    """Load the bundled subset of the pinned public A04 answer key."""
    raw = json.loads(DATA.read_bytes())
    _expect(
        raw["case_id"] == "A04"
        and raw["domain"] == "ScienceResearch"
        and raw["case_manifest_sha256"] == KEY_SHA256
        and raw["public_commit"] == P3IF_COMMIT,
        "Bundled case projection does not name the pinned public A04 source.",
    )
    events = {}
    for key, _ in EVENT_ORDER:
        row = raw["events"][key]
        events[key] = Event(
            id=row["id"],
            kind=row["kind"],
            label=row["label"],
            before=Side(**row["before"]) if row["before"] is not None else None,
            after=Side(**row["after"]) if row["after"] is not None else None,
        )
    return Case(
        events=events,
        fixed_axis_members={k: Member(**v) for k, v in raw["fixed_axis_members"].items()},
        source_sha256=raw["source_sha256"],
    )


def _verify_snapshot(raw: bytes, expected_hash: str, role: str, case: Case) -> None:
    _expect(sha256(raw).hexdigest() == expected_hash, f"A04 {role} source digest differs.")
    text = raw.decode("utf-8")
    document = json.loads(text)
    for event in case.events.values():
        members = document[f"{event.kind}s" if event.kind != "property" else "properties"]
        citation = event.citation(role)
        if citation is None:
            _expect(
                all(item["id"] != event.id for item in members),
                f"A04 {role} no longer proves the expected absence.",
            )
            continue
        exact = raw[citation.start_byte : citation.end_byte]
        quote = text[citation.start_char : citation.end_char]
        group, position = citation.pointer.strip("/").split("/")
        value = document[group][int(position)]
        _expect(
            quote.encode("utf-8") == exact
            and sha256(exact).hexdigest() == citation.quote_sha256
            and citation.source_sha256 == expected_hash
            and json.loads(quote) == value
            and value["id"] == event.id,
            f"A04 {role} quotation or declared identity differs.",
        )
        if event.kind == "relationship":
            prop_key = "removed_property" if role == "before" else "added_property"
            _expect(
                value["property_id"] == case.events[prop_key].id
                and all(
                    value[f"{key}_id"] == member.id
                    for key, member in case.fixed_axis_members.items()
                ),
                f"A04 {role} relationship coordinate differs.",
            )
        else:
            _expect(value["name"] == event.label, f"A04 {role} property label differs.")
    for kind, member in case.fixed_axis_members.items():
        group = "processes" if kind == "process" else "perspectives"
        _expect(
            any(
                item["id"] == member.id and item["name"] == member.label for item in document[group]
            ),
            f"A04 {role} fixed axis label differs.",
        )


def verify_public_case(manifest: Path, directory: Path, case: Case) -> None:
    """Independently check identity, scope, range and quote from the pinned public inputs."""
    key = manifest.read_bytes()
    _expect(sha256(key).hexdigest() == KEY_SHA256, "The public A04 case key digest differs.")
    reference = next(row for row in json.loads(key)["cases"] if row["case_id"] == "A04")
    rows = {(row["kind"], row["id"]): row for row in reference["citations"]}
    for event in case.events.values():
        line = rows[event.kind, event.id]
        for role in ROLES:
            source_side = line[role]
            expected = None if source_side is None else Side(**source_side)
            _expect(event.citation(role) == expected, f"A04 {role} answer-key fields differ.")
    for role in ROLES:
        source_hash = reference[f"{role}_sha256"]
        _expect(case.source_sha256[role] == source_hash, f"A04 {role} source binding differs.")
        _verify_snapshot((directory / f"{role}.json").read_bytes(), source_hash, role, case)


def _heading(axis: Axes, title: str, detail: str) -> None:
    label(axis, 0.044, 0.926, title, size=21, weight="bold")
    label(axis, 0.044, 0.847, detail, color=MUTED, size=12)


def boundary() -> Figure:
    """Separate P3IF graph declarations from FOLIO evidence and review."""
    figure, axis = make_canvas(4.28)
    _heading(
        axis,
        "From a graph comparison to a citable inquiry",
        "P3IF describes what changed. FOLIO preserves the evidence and review.",
    )
    for x, title, detail, fill, border in (
        (
            0.044,
            "P3IF graph",
            "Stable IDs link declared\nproperties, processes,\nand perspectives.",
            NEUTRAL,
            EDGE,
        ),
        (
            0.360,
            "Source proof",
            "Original JSON, graph\ndigest, pointer, span,\nand quotation hash.",
            PALE_RED,
            ACCENT,
        ),
        (
            0.676,
            "FOLIO inquiry",
            "Selected sources,\nanchors, frames, and\nattributed decisions.",
            WHITE,
            DARK,
        ),
    ):
        rounded_box(axis, (x, 0.270, 0.275, 0.430), fill, border)
        label(axis, x + 0.021, 0.603, title, size=16.3, weight="bold")
        label(axis, x + 0.021, 0.440, detail, size=12.4)
    for x in (0.044, 0.360):
        arrow(axis, (x + 0.283, 0.484), (x + 0.308, 0.484))
    label(
        axis,
        0.044,
        0.160,
        "A relationship may connect two or three axes. Its declaration stays linked to the source.",
        size=11.3,
        color=MUTED,
    )
    return figure


def _pointer_row(axis: Axes, y: float, title: str, event: Event) -> None:
    label(axis, 0.055, y, title, size=12.0, weight="bold")
    for role, x in zip(ROLES, (0.391, 0.680), strict=True):
        side = event.citation(role)
        if side is None:
            rounded_box(axis, (x - 0.009, y - 0.027, 0.230, 0.054), PALE_RED, ACCENT)
            label(axis, x, y, "null", size=11.4, mono=True, color=ACCENT)
            label(axis, x + 0.060, y, "Verified absent", size=11, weight="bold", color=ACCENT)
        else:
            label(axis, x, y, side.pointer, size=11.8, mono=True)
    axis.plot((0.044, 0.955), (y - 0.041, y - 0.041), color=EDGE, lw=0.65, zorder=2)


def snapshot_delta(case: Case) -> Figure:
    """Show the A04 rewire, fixed members, and original source pointers."""
    figure, axis = make_canvas(6.35)
    _heading(
        axis,
        "A04 rewires a stable relationship",
        "Both properties use the label Research Commercialization.",
    )
    relation = case.events["rewired_relationship"]
    old, new = (case.events[key] for key in ("removed_property", "added_property"))
    _expect(
        old.label == new.label == "Research Commercialization",
        "A04 replacement labels differ.",
    )
    label(axis, 0.044, 0.782, "Stable relationship ID", size=12.4, weight="bold")
    label(axis, 0.320, 0.782, relation.id, size=10.9, mono=True)
    for x, role, property_id, background, ink in (
        (0.044, "Before · removed property", old.id, NEUTRAL, DARK),
        (0.525, "After · added property", new.id.replace("/", "/\n", 1), PALE_RED, ACCENT),
    ):
        rounded_box(axis, (x, 0.575, 0.430, 0.158), background, ink)
        label(axis, x + 0.015, 0.693, role, size=13.3, weight="bold", color=ink)
        label(axis, x + 0.015, 0.624, property_id, size=10.4, mono=True)
    arrow(axis, (0.482, 0.655), (0.516, 0.655))
    for x, kind in ((0.044, "process"), (0.525, "perspective")):
        label(axis, x, 0.536, f"Fixed {kind} endpoint", size=10.7, weight="bold", color=MUTED)
        label(axis, x, 0.501, case.fixed_axis_members[kind].label, size=11.9)

    rounded_box(axis, (0.044, 0.402, 0.909, 0.061), NEUTRAL)
    for title, x in (
        ("Declaration", 0.055),
        ("Before source pointer", 0.391),
        ("After source pointer", 0.680),
    ):
        label(axis, x, 0.433, title, size=12.0, weight="bold")
    for y, (kind, title) in zip((0.350, 0.263, 0.176), EVENT_ORDER, strict=True):
        _pointer_row(axis, y, title, case.events[kind])
    before, _ = _rewire_pair(case)
    footer(
        axis,
        0.108,
        f"Before relationship  bytes [{before.start_byte}, {before.end_byte})  "
        f"codepoints [{before.start_char}, {before.end_char})",
    )
    before_digest, after_digest = (case.source_sha256[role][:12] for role in ROLES)
    footer(axis, 0.075, f"Source SHA-256  Before {before_digest}…  After {after_digest}…")
    footer(axis, 0.034, f"Data {A04_DATA_LINK} · docs/figures/render_p3if.py")
    return figure


def _rewire_pair(case: Case) -> tuple[Side, Side]:
    relation = case.events["rewired_relationship"]
    if relation.before is None or relation.after is None:
        message = "A04 rewire lacks a paired Before and After citation."
        raise ValueError(message)
    return relation.before, relation.after


def inquiry_handoff(case: Case) -> Figure:
    """Separate verified replay from authoring a scoped human judgment."""
    before, after = _rewire_pair(case)
    figure, axis = make_canvas(4.65)
    _heading(
        axis,
        "The same quotations support the review",
        "The software checks the sources. An author and reviewer assess the claim.",
    )
    details = (
        (
            "Replay both files",
            f"Before {before.pointer}\nAfter {after.pointer}\nCheck both quote hashes.",
            PALE_RED,
            ACCENT,
        ),
        (
            "Scope the inquiry",
            "Retain both anchors.\nSelect sources and frames.\nAuthor the assessment.",
            NEUTRAL,
            EDGE,
        ),
        (
            "Record the review",
            "Inspect the quotations.\nAttribute the decision to\nthe reviewer.",
            WHITE,
            DARK,
        ),
    )
    for x, (title, detail, background, border) in zip((0.044, 0.360, 0.676), details, strict=True):
        rounded_box(axis, (x, 0.345, 0.275, 0.371), background, border)
        label(axis, x + 0.017, 0.638, title, size=13.3, weight="bold")
        label(axis, x + 0.017, 0.468, detail, size=10.7)
    for x in (0.044, 0.360):
        arrow(axis, (x + 0.283, 0.518), (x + 0.308, 0.518))

    label(axis, 0.044, 0.254, "Assessment in the worked example", size=13.0, weight="bold")
    badge(axis, 0.045, 0.134, "Approved", "approved", size=11.0)
    label(axis, 0.197, 0.134, "Simulated reviewer decision", size=11.5, color=MUTED)
    label(
        axis,
        0.044,
        0.194,
        "The same relationship ID points to a different property with the same name.",
        size=11.8,
    )
    footer(axis, 0.035, f"Data {A04_DATA_LINK} · examples/p3if_handoff.py")
    return figure


def teaching_thread(case: Case) -> Figure:
    """Compare the records preserved in A04 and the synthetic trial-note workflow."""
    before, after = _rewire_pair(case)
    (q1_start, q1_end), (q2_start, q2_end) = WORKED_INQUIRY_SPANS
    figure, axis = make_canvas(5.88)
    _heading(
        axis,
        "Two paths from evidence to decision",
        "The A04 comparison and the synthetic trial note preserve different evidence.",
    )
    for x, heading, fill in (
        (0.200, "A04 snapshot pair", NEUTRAL),
        (0.585, "Synthetic trial note", WHITE),
    ):
        rounded_box(axis, (x, 0.724, 0.356, 0.067), fill, DARK)
        label(axis, x + 0.017, 0.756, heading, size=13.6, weight="bold")
    rows = (
        (
            "Evidence",
            f"Before {before.pointer}\nAfter {after.pointer}",
            f"q1 [{q1_start}, {q1_end}) and q2 [{q2_start}, {q2_end})\nin one source",
        ),
        (
            "Assessment",
            "Both quotes support the rewire.\nSame relationship ID.\nSame property label.",
            "I1 selects q1. I2 keeps q1\nand adds q2. A2 targets q1\nand cites q2 as context.",
        ),
        ("Review", "Approved", "Changes requested → Approved"),
    )
    for y, (name, a04, worked) in zip((0.648, 0.495, 0.365), rows, strict=True):
        label(axis, 0.044, y, name, weight="bold", size=11.5)
        label(axis, 0.217, y, a04, size=12.0)
        label(axis, 0.602, y, worked, size=12.0, color=ACCENT if name == "Review" else INK)
    for y in (0.587, 0.411, 0.322):
        axis.plot((0.044, 0.952), (y, y), color=EDGE, lw=0.65, zorder=2)
    label(
        axis,
        0.044,
        0.275,
        "The workspace retains each quotation and decision with its scope and wording.",
        size=11.5,
        color=MUTED,
    )
    for x, title, text, fill in (
        (
            0.044,
            "Snapshot order",
            "Before and After are selected stages.\nThey supply no acquisition time.",
            NEUTRAL,
        ),
        (0.520, "Recorded time", "FOLIO runs and decisions carry\nUTC timestamps.", WHITE),
    ):
        rounded_box(axis, (x, 0.081, 0.434, 0.136), fill)
        label(axis, x + 0.014, 0.188, title, weight="bold", size=11.6)
        label(axis, x + 0.014, 0.131, text, size=10.9)
    footer(axis, 0.033, f"Simulated roles · {A04_DATA_LINK} · examples/worked-inquiry.txt")
    return figure


def main() -> None:
    """Build the four figure pairs from the bundled public case projection."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--case-manifest", type=Path, help="Pinned public navigation case key")
    parser.add_argument(
        "--a04-dir", type=Path, help="Directory with exact before.json and after.json"
    )
    options = parser.parse_args()
    if (options.case_manifest is None) != (options.a04_dir is None):
        parser.error("Supply --case-manifest and --a04-dir together.")
    case = read_case()
    if options.case_manifest is not None:
        verify_public_case(options.case_manifest, options.a04_dir, case)
    options.output.mkdir(parents=True, exist_ok=True)
    save(boundary(), options.output, "p3if-folio-boundary")
    save(snapshot_delta(case), options.output, "p3if-snapshot-delta")
    save(inquiry_handoff(case), options.output, "p3if-inquiry-handoff")
    save(teaching_thread(case), options.output, "teaching-thread")


if __name__ == "__main__":
    main()
