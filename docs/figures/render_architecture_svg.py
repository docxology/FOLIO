# ruff: noqa: INP001
"""Write and check the source-grounded FOLIO architecture overview SVG.

The diagram is plain SVG text and shapes, so it stays crisp in Markdown previews. Text widths
are measured with DejaVu Sans and DejaVu Sans Mono, the widest faces in the declared font
stacks, and ``--check`` re-reads the written file to prove that it is valid XML, that no two
text boxes collide, that every label sits inside its container, and that its 19 record kinds
match the registry in ``src/folio/record_types.py``.
"""

from __future__ import annotations

import argparse
import ast
import itertools
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

from matplotlib.font_manager import FontProperties, findfont
from matplotlib.textpath import TextToPath

ROOT: Final = Path(__file__).resolve().parent
REPOSITORY: Final = ROOT.parents[1]
OUTPUT: Final = ROOT / "folio-architecture-overview.svg"
SVG_NS: Final = "http://www.w3.org/2000/svg"
WIDTH: Final = 1160
HEIGHT: Final = 716
MARGIN: Final = 24
STAGE_WIDTH: Final = 254
STAGE_GAP: Final = 32
STAGE_TOP: Final = 102
STAGE_HEIGHT: Final = 227
BAND_HEIGHT: Final = 46
TEXT_INSET: Final = 4.0
TEXT_X: Final = 16
TITLE_SIZE: Final = 17
BODY_SIZE: Final = 16
BODY_PITCH: Final = 20
KIND_SIZE: Final = 16
KIND_PITCH: Final = 23

SANS_MEASURE: Final = "DejaVu Sans"
MONO_MEASURE: Final = "DejaVu Sans Mono"
SANS_STACK: Final = "'Helvetica Neue', Helvetica, Arial, 'DejaVu Sans', sans-serif"
MONO_STACK: Final = "Menlo, 'DejaVu Sans Mono', Consolas, monospace"
ASCENT: Final = 0.93
DESCENT: Final = 0.24

INK: Final = "#161616"
MUTED: Final = "#525252"
EDGE: Final = "#c4c4c4"
WHITE: Final = "#ffffff"
GRAPHITE: Final = "#292929"
ACCENT: Final = "#a71930"
PALE: Final = {
    INK: "#f3f3f3",
    GRAPHITE: "#eeeeee",
    ACCENT: "#f8e8eb",
}

TITLE: Final = "Trace a quotation from intake to review"
SUBTITLE: Final = "Exact quotations stay fixed as judgments acquire a review history."
DESCRIPTION: Final = (
    "FOLIO parses local sources and cites exact spans from the retained text. "
    "The verified store keeps source bytes, extracted text and immutable records. "
    "Inquiry records bind selected passages, frames, assessments and reviews. "
    "The CLI, loopback dashboard, verified bundles and offline viewers make these records "
    "usable. Local writes and imports return through the validated store. "
    "The registry below lists the source and citation, inquiry and review, and P3IF "
    "interchange record kinds."
)

type Segment = tuple[str, bool]
type Rect = tuple[float, float, float, float]

KIND_GROUPS: Final = (
    (
        "Source and citation",
        INK,
        255,
        (("document", "source_structure", "anchor", "reanchor_proposal", "reanchor_review"),),
        "",
    ),
    (
        "Frames, judgments and inquiry actions",
        ACCENT,
        563,
        (
            (
                "frame",
                "configuration",
                "frame_operation",
                "frame_operation_review",
                "claim",
                "evidence",
                "run",
            ),
            (
                "assessment",
                "policy",
                "inquiry",
                "inquiry_action",
                "inquiry_action_review",
                "inquiry_action_outcome",
            ),
        ),
        "",
    ),
    (
        "P3IF interchange",
        GRAPHITE,
        254,
        (("p3if_import",),),
        "Retains the exact snapshot, its graph identity and the projected frames.",
    ),
)

STAGES: Final = (
    (
        "Immutable sources",
        INK,
        (
            ("Parse locally", "UTF-8 text, DOCX and PDF text layers."),
            ("Cite exact spans", "Half-open Unicode codepoint ranges in the retained text."),
        ),
    ),
    (
        "Verified object store",
        GRAPHITE,
        (
            ("Retain by digest", "Store original bytes, text and records."),
            ("Verify references", "Check object bytes and required links."),
        ),
    ),
    (
        "Inquiry and review",
        ACCENT,
        (
            ("Scope and assess", "Select exact passages and apply a versioned frame."),
            ("Retain decisions", "Keep evidence, judgments and attributed reviews."),
        ),
    ),
    (
        "Reading and export",
        INK,
        (
            ("Read and author", "CLI and local dashboard with optional writes."),
            ("Share snapshots", "Verified ZIP bundles and self-contained HTML views."),
        ),
    ),
)
RETURN_LABEL: Final = "Authoring and imports pass through validated storage"

_TEXT_TO_PATH: Final = TextToPath()
_WIDTH_CACHE: dict[tuple[str, float, bool, bool], float] = {}


def _font(*, mono: bool, bold: bool, size: float) -> FontProperties:
    prop = FontProperties(
        family=MONO_MEASURE if mono else SANS_MEASURE,
        weight="bold" if bold else "normal",
        size=size,
    )
    resolved = Path(findfont(prop, fallback_to_default=False)).name
    if not resolved.startswith("DejaVuSans"):
        message = f"measurement font unavailable: {resolved}"
        raise RuntimeError(message)
    return prop


def measure(text: str, size: float, *, mono: bool, bold: bool) -> float:
    """Return the advance width of ``text`` in pixels, including trailing spaces."""
    key = (text, size, mono, bold)
    if key not in _WIDTH_CACHE:
        prop = _font(mono=mono, bold=bold, size=size)
        # Matplotlib trims trailing whitespace; measure it against a sentinel instead.
        probe = f"{text}|"
        width, _height, _descent = _TEXT_TO_PATH.get_text_width_height_descent(
            probe, prop, ismath=False
        )
        bar, _height, _descent = _TEXT_TO_PATH.get_text_width_height_descent(
            "|", prop, ismath=False
        )
        _WIDTH_CACHE[key] = width - bar
    return _WIDTH_CACHE[key]


def segments_of(text: str) -> list[Segment]:
    """Split inline Markdown-style code spans into (text, monospace) segments."""
    parts = text.split("`")
    if len(parts) % 2 == 0:
        message = f"unbalanced code span: {text}"
        raise ValueError(message)
    return [(part, index % 2 == 1) for index, part in enumerate(parts) if part]


def segments_width(segments: list[Segment], size: float, *, bold: bool) -> float:
    """Measure a run of mixed sans and monospace segments."""
    return sum(measure(text, size, mono=mono, bold=bold) for text, mono in segments)


def wrap(text: str, size: float, limit: float, *, bold: bool = False) -> list[list[Segment]]:
    """Greedily wrap mixed segments at spaces so that no line exceeds ``limit`` pixels."""
    words: list[list[Segment]] = []
    current: list[Segment] = []
    for chunk, mono in segments_of(text):
        pieces = chunk.split(" ")
        for index, piece in enumerate(pieces):
            if index > 0:
                words.append(current)
                current = []
            if piece:
                current.append((piece, mono))
    words.append(current)
    words = [word for word in words if word]
    lines: list[list[Segment]] = []
    line: list[Segment] = []
    for word in words:
        candidate = [*line, (" ", False), *word] if line else list(word)
        if line and segments_width(candidate, size, bold=bold) > limit:
            lines.append(line)
            line = list(word)
        else:
            line = candidate
    if line:
        lines.append(line)
    for item in lines:
        if segments_width(item, size, bold=bold) > limit:
            message = f"word wider than {limit}px: {item}"
            raise ValueError(message)
    return [_merge(item) for item in lines]


def _merge(line: list[Segment]) -> list[Segment]:
    merged: list[Segment] = []
    for text, mono in line:
        if merged and merged[-1][1] == mono:
            merged[-1] = (merged[-1][0] + text, mono)
        else:
            merged.append((text, mono))
    return merged


@dataclass
class Canvas:
    """Accumulate SVG elements in drawing order."""

    parts: list[str] = field(default_factory=list[str])

    def rect(self, box: Rect, *, fill: str, stroke: str | None, role: str, radius: float) -> None:
        """Draw a rounded container rectangle."""
        x, y, width, height = box
        stroke_attrs = f' stroke="{stroke}" stroke-width="1"' if stroke else ""
        self.parts.append(
            f'<rect class="{role}" x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
            f'rx="{radius:g}" fill="{fill}"{stroke_attrs}/>'
        )

    def text(  # noqa: PLR0913
        self,
        x: float,
        y: float,
        segments: list[Segment],
        *,
        size: float,
        fill: str,
        bold: bool = False,
        anchor: str = "start",
        role: str = "label",
    ) -> None:
        """Draw one line of text with optional monospace spans."""
        body = "".join(
            f'<tspan font-family="{MONO_STACK}">{escape(text)}</tspan>' if mono else escape(text)
            for text, mono in segments
        )
        weight = ' font-weight="700"' if bold else ""
        anchor_attr = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.parts.append(
            f'<text class="{role}" x="{x:g}" y="{y:g}" font-size="{size:g}" fill="{fill}"'
            f"{weight}{anchor_attr}>{body}</text>"
        )

    def raw(self, element: str) -> None:
        """Append a prepared element."""
        self.parts.append(element)


def _draw_stage(
    canvas: Canvas, x: float, heading: str, color: str, sections: tuple[tuple[str, str], ...]
) -> None:
    canvas.rect(
        (x, STAGE_TOP, STAGE_WIDTH, STAGE_HEIGHT),
        fill=PALE[color],
        stroke=EDGE,
        role="box",
        radius=12,
    )
    canvas.rect(
        (x, STAGE_TOP, STAGE_WIDTH, BAND_HEIGHT),
        fill=color,
        stroke=None,
        role="band",
        radius=12,
    )
    canvas.rect(
        (x, STAGE_TOP + BAND_HEIGHT / 2, STAGE_WIDTH, BAND_HEIGHT / 2),
        fill=color,
        stroke=None,
        role="band-base",
        radius=0,
    )
    left = x + TEXT_X
    canvas.text(
        left,
        STAGE_TOP + 30,
        [(heading, False)],
        size=TITLE_SIZE,
        fill=WHITE,
        bold=True,
        role="head",
    )
    for row, (title, paragraph) in enumerate(sections):
        baseline = STAGE_TOP + BAND_HEIGHT + 35 + 72 * row
        canvas.text(
            left,
            baseline,
            [(title, False)],
            size=TITLE_SIZE,
            fill=color,
            bold=True,
            role="box-title",
        )
        baseline += 23
        for line in wrap(paragraph, BODY_SIZE, STAGE_WIDTH - 2 * TEXT_X):
            canvas.text(left, baseline, line, size=BODY_SIZE, fill=INK, role="body")
            baseline += BODY_PITCH


def _draw_stages(canvas: Canvas) -> None:
    for index, (heading, color, sections) in enumerate(STAGES):
        x = MARGIN + index * (STAGE_WIDTH + STAGE_GAP)
        _draw_stage(canvas, x, heading, color, sections)
        if index < len(STAGES) - 1:
            x1, x2 = x + STAGE_WIDTH + 6, x + STAGE_WIDTH + STAGE_GAP - 6
            y = STAGE_TOP + BAND_HEIGHT / 2
            canvas.raw(
                f'<path class="arrow" d="M{x1:g} {y:g}H{x2 - 7:g}" stroke="{INK}" '
                f'stroke-width="2" fill="none"/><path class="arrow" d="M{x2 - 8:g} {y - 5:g}'
                f'L{x2:g} {y:g}L{x2 - 8:g} {y + 5:g}Z" fill="{INK}"/>'
            )
    left = MARGIN + STAGE_WIDTH * 1.5 + STAGE_GAP
    right = WIDTH - MARGIN - STAGE_WIDTH / 2
    top = STAGE_TOP + STAGE_HEIGHT + 6
    bottom = top + 29
    canvas.raw(
        f'<path class="arrow" d="M{right:g} {top:g}V{bottom:g}H{left:g}V{top + 8:g}"'
        f' stroke="{ACCENT}" stroke-width="1.8" fill="none" stroke-dasharray="5 4"/>'
        f'<path class="arrow" d="M{left - 5:g} {top + 9:g}L{left:g} {top:g}'
        f'L{left + 5:g} {top + 9:g}Z" fill="{ACCENT}"/>'
    )
    canvas.text(
        (left + right) / 2,
        bottom + 25,
        [(RETURN_LABEL, False)],
        size=BODY_SIZE,
        fill=ACCENT,
        anchor="middle",
        role="note",
    )


def _draw_registry(canvas: Canvas) -> None:
    count = sum(len(column) for _, _, _, columns, _ in KIND_GROUPS for column in columns)
    canvas.text(
        MARGIN,
        438,
        [(f"{count} immutable record kinds", False)],
        size=22,
        fill=INK,
        bold=True,
        role="section-title",
    )
    canvas.text(
        WIDTH - MARGIN,
        438,
        [("src/folio/record_types.py", True)],
        size=14,
        fill=MUTED,
        anchor="end",
        role="source",
    )
    x = MARGIN
    for heading, color, width, columns, detail in KIND_GROUPS:
        canvas.rect((x, 455, width, 237), fill=PALE[color], stroke=EDGE, role="box", radius=12)
        canvas.text(
            x + TEXT_X,
            485,
            [(heading, False)],
            size=TITLE_SIZE,
            fill=color,
            bold=True,
            role="box-title",
        )
        column_width = (width - 2 * TEXT_X) / len(columns)
        for index, kinds in enumerate(columns):
            left = x + TEXT_X + index * column_width
            for row, kind in enumerate(kinds):
                y = 523 + row * KIND_PITCH
                canvas.raw(
                    f'<circle class="dot" cx="{left + 3:g}" cy="{y - 5:g}" r="3" fill="{color}"/>'
                )
                canvas.text(left + 13, y, [(kind, True)], size=KIND_SIZE, fill=INK, role="kind")
        detail_y = 533 + max(map(len, columns)) * KIND_PITCH
        for row, line in enumerate(wrap(detail, BODY_SIZE, width - 2 * TEXT_X)):
            canvas.text(
                x + TEXT_X,
                detail_y + row * BODY_PITCH,
                line,
                size=BODY_SIZE,
                fill=MUTED,
                role="body",
            )
        x += width + 20


def build() -> str:
    """Lay out the workflow and the record registry in the SVG."""
    canvas = Canvas()
    canvas.rect((0, 0, WIDTH, HEIGHT), fill=WHITE, stroke=None, role="background", radius=0)
    canvas.text(MARGIN, 47, [(TITLE, False)], size=31, fill=INK, bold=True, role="title")
    canvas.text(MARGIN, 76, [(SUBTITLE, False)], size=18, fill=MUTED, role="subtitle")
    _draw_stages(canvas)
    _draw_registry(canvas)
    header = (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" '
        f'height="{HEIGHT}" role="img" aria-labelledby="folio-arch-title folio-arch-desc" '
        f"font-family={quoteattr(SANS_STACK)}>"
    )
    return "\n".join(
        [
            header,
            f'<title id="folio-arch-title">{escape(TITLE)}</title>',
            f'<desc id="folio-arch-desc">{escape(DESCRIPTION)}</desc>',
            *canvas.parts,
            "</svg>",
            "",
        ]
    )


# --- Independent check of the written file -------------------------------------------------


@dataclass(frozen=True)
class TextBox:
    """A measured text extent read back from the SVG."""

    role: str
    content: str
    box: Rect


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _float(element: ET.Element, name: str) -> float:
    value = element.get(name)
    if value is None:
        message = f"<{_local(element.tag)}> lacks {name}"
        raise ValueError(message)
    return float(value)


def _read_text(element: ET.Element) -> TextBox:
    size = _float(element, "font-size")
    bold = element.get("font-weight") == "700"
    segments: list[Segment] = []
    if element.text:
        segments.append((element.text, False))
    for child in element:
        if _local(child.tag) != "tspan":
            message = "unexpected text child"
            raise ValueError(message)
        segments.append((child.text or "", "Mono" in (child.get("font-family") or "")))
        if child.tail:
            segments.append((child.tail, False))
    width = segments_width(segments, size, bold=bold)
    x, y = _float(element, "x"), _float(element, "y")
    anchor = element.get("text-anchor", "start")
    left = {"start": x, "middle": x - width / 2, "end": x - width}[anchor]
    return TextBox(
        element.get("class", ""),
        "".join(text for text, _mono in segments),
        (left, y - ASCENT * size, width, (ASCENT + DESCENT) * size),
    )


def _overlap(first: Rect, second: Rect, slack: float = 0.0) -> bool:
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    return (
        ax < bx + bw - slack
        and bx < ax + aw - slack
        and ay < by + bh - slack
        and by < ay + ah - slack
    )


def _inside(inner: Rect, outer: Rect, inset: float) -> bool:
    ix, iy, iw, ih = inner
    ox, oy, ow, oh = outer
    return (
        ix >= ox + inset
        and iy >= oy + inset / 2
        and ix + iw <= ox + ow - inset
        and iy + ih <= oy + oh - inset / 2
    )


def _path_bounds(data: str) -> Rect:
    """Bound an absolute M/L/H/V/Z path, padded by half its stroke."""
    tokens: list[str] = re.findall(r"[MLHVZ]|-?[0-9.]+", data)
    x = y = 0.0
    points: list[tuple[float, float]] = []
    command = ""
    index = 0
    while index < len(tokens):
        part = tokens[index]
        if part in "MLHVZ":
            command = part
            index += 1
            continue
        if command in "ML":
            x, y = float(part), float(tokens[index + 1])
            index += 2
        elif command == "H":
            x = float(part)
            index += 1
        elif command == "V":
            y = float(part)
            index += 1
        else:
            message = f"unsupported path data: {data}"
            raise ValueError(message)
        points.append((x, y))
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs) - 1, min(ys) - 1, max(xs) - min(xs) + 2, max(ys) - min(ys) + 2)


def _registry_kinds() -> set[str]:
    source = REPOSITORY / "src" / "folio"
    tree = ast.parse((source / "record_types.py").read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "MODELS":
            value = node.value
            if isinstance(value, ast.Tuple):
                names = {item.id for item in value.elts if isinstance(item, ast.Name)}
    kinds: dict[str, str] = {}
    for path in sorted(source.glob("*.py")):
        module = ast.parse(path.read_text(encoding="utf-8"))
        for node in module.body:
            if not isinstance(node, ast.ClassDef) or node.name not in names:
                continue
            for statement in node.body:
                if (
                    isinstance(statement, ast.AnnAssign)
                    and getattr(statement.target, "id", "") == "kind"
                    and isinstance(statement.value, ast.Constant)
                ):
                    kinds[node.name] = str(statement.value.value)
    if set(kinds) != names:
        message = f"registry models without a kind literal: {sorted(names - set(kinds))}"
        raise ValueError(message)
    return set(kinds.values())


def check(path: Path) -> dict[str, int]:  # noqa: C901, PLR0912
    """Validate XML, geometry and registry agreement; raise ``ValueError`` on any defect."""
    try:
        root = ET.parse(path).getroot()  # noqa: S314 - the checked file is generated locally.
    except ET.ParseError as error:
        message = f"invalid XML: {error}"
        raise ValueError(message) from None
    problems: list[str] = []
    if _local(root.tag) != "svg" or root.get("viewBox") != f"0 0 {WIDTH} {HEIGHT}":
        problems.append(f"root must be <svg viewBox='0 0 {WIDTH} {HEIGHT}'>")
    canvas: Rect = (0, 0, WIDTH, HEIGHT)
    rects: dict[str, list[Rect]] = {}
    texts: list[TextBox] = []
    shapes: list[Rect] = []
    for element in root.iter():
        tag = _local(element.tag)
        if tag == "rect":
            box = tuple(_float(element, key) for key in ("x", "y", "width", "height"))
            rects.setdefault(element.get("class", ""), []).append(box)  # pyright: ignore[reportArgumentType]
        elif tag == "text":
            texts.append(_read_text(element))
        elif tag == "path" and element.get("class") == "arrow":
            shapes.append(_path_bounds(element.get("d", "")))
        elif tag == "circle":
            cx, cy, r = (_float(element, key) for key in ("cx", "cy", "r"))
            shapes.append((cx - r, cy - r, 2 * r, 2 * r))
    problems.extend(
        f"text leaves the canvas: {text.content!r}"
        for text in texts
        if not _inside(text.box, canvas, 2)
    )
    for first, second in itertools.combinations(texts, 2):
        if _overlap(first.box, second.box):
            problems.append(f"text collision: {first.content!r} / {second.content!r}")
    for shape in shapes:
        problems.extend(
            f"marker or arrow overlaps text: {text.content!r}"
            for text in texts
            if _overlap(shape, text.box)
        )
    boxes = rects.get("box", [])
    for first, second in itertools.combinations(boxes, 2):
        if _overlap(first, second):
            problems.append(f"box collision: {first} / {second}")
    problems.extend(f"box leaves the canvas: {box}" for box in boxes if not _inside(box, canvas, 2))
    contained = {"box-title", "body", "kind"}
    for text in texts:
        if text.role in contained:
            if not any(_inside(text.box, box, TEXT_INSET) for box in boxes):
                problems.append(f"text escapes its box: {text.content!r}")
        elif text.role == "head":
            if not any(_inside(text.box, band, TEXT_INSET) for band in rects.get("band", [])):
                problems.append(f"heading escapes its band: {text.content!r}")
        elif any(_overlap(text.box, box) for box in boxes):
            problems.append(f"free text overlaps a container: {text.content!r}")
    names = [text.content for text in texts if text.role == "kind"]
    kinds = set(names)
    registry = _registry_kinds()
    if len(names) != len(kinds) or kinds != registry:
        problems.append(
            f"kinds differ from registry: missing {sorted(registry - kinds)}, "
            f"extra {sorted(kinds - registry)}, duplicates {len(names) - len(kinds)}"
        )
    if problems:
        raise ValueError("\n".join(problems))
    return {
        "texts": len(texts),
        "boxes": len(boxes),
        "pairs_checked": len(texts) * (len(texts) - 1) // 2,
        "record_kinds": len(kinds),
    }


def main() -> None:
    """Write the SVG (unless ``--check-only``) and validate the result."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--output", type=Path, default=OUTPUT)
    _ = parser.add_argument("--check-only", action="store_true")
    arguments = parser.parse_args()
    output = cast("Path", arguments.output)
    if not cast("bool", arguments.check_only):
        _ = output.write_text(build(), encoding="utf-8")
    try:
        summary = check(output)
    except ValueError as error:
        _ = sys.stderr.write(f"{output}: {error}\n")
        raise SystemExit(1) from None
    _ = sys.stdout.write(
        f"{output.name}: valid XML; {summary['texts']} text runs, "
        f"{summary['pairs_checked']} pairs, 0 collisions; {summary['boxes']} boxes; "
        f"{summary['record_kinds']} record kinds match the registry\n"
    )


if __name__ == "__main__":
    main()
