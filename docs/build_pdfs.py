# ruff: noqa: INP001
"""Render the FOLIO manuscript and its supplements with the pinned Template paper engine."""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, unquote, urlsplit

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "docs"
REPOSITORY_URL = "https://github.com/docxology/FOLIO"
MARKDOWN = "gfm+implicit_figures"
SOURCE_DATE_EPOCH = "1796299200"
TEMPLATE_COMMIT = "3c5a577b568e005406ff9521e8af1f55b557a7af"
TEMPLATE_MARKDOWN = "markdown+raw_tex+header_attributes"
type JsonObject = dict[str, Any]
REVISION_FIELD = "FOLIO_REVISION"
FRONT_MATTER_FIELD = "FOLIO_FRONT_MATTER"


@dataclass(frozen=True)
class Supplement:
    """A titled part of the manuscript with ordered source chapters."""

    identifier: str
    title: str
    introduction: str
    chapters: tuple[str, ...]


@dataclass(frozen=True)
class PrintSources:
    """Committed repository targets and in-document link destinations."""

    revision: str
    paths: frozenset[PurePosixPath]
    anchors: dict[str, dict[str, str]]


MANUSCRIPT_PDF = "FOLIO-Manuscript.pdf"
CONFIG = "manuscript/config.yaml"
PREAMBLE = "template-preamble.md"
COVER = "figures/graphical-cover.pdf"
FRONT_MATTER = ("p3if-cube", "p3if", "inquiry", "verification")
SUPPLEMENTS = (
    Supplement(
        "supplement-operator",
        "Local Inquiry and Review",
        "Prepare a local workspace, ingest and cite sources, retain inquiry reviews, "
        "inspect P3IF transitions, and verify or move a collection.",
        (
            "workflows",
            "sources",
            "live",
            "live-authoring",
            "p3if",
            "operator",
            "actions",
            "privacy",
        ),
    ),
    Supplement(
        "supplement-reference",
        "Records, Methods, and Reproduction",
        "Replay the examples, verify the evidence, and rebuild the edition. "
        "Consult the architecture, contracts, interfaces, and evaluation methods.",
        (
            "reproducibility",
            "architecture",
            "contracts",
            "api",
            "foundations",
            "evaluation",
            "research-handoff",
            "roadmap",
        ),
    ),
)
CHAPTERS = ("manuscript", *(name for part in SUPPLEMENTS for name in part.chapters))


def _run(
    *arguments: str,
    source: bytes | None = None,
    environment: dict[str, str] | None = None,
) -> bytes:
    # Local executable and arguments are passed directly, without a shell.
    result = subprocess.run(  # noqa: S603
        arguments,
        cwd=ROOT,
        input=source,
        stdin=subprocess.DEVNULL if source is None else None,
        capture_output=True,
        check=False,
        timeout=1200,
        env={
            **(os.environ if environment is None else environment),
            "SOURCE_DATE_EPOCH": SOURCE_DATE_EPOCH,
            "FORCE_SOURCE_DATE": "1",
        },
    )
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip()
        message = f"{arguments[0]} exited with {result.returncode}\n{detail}"
        raise SystemExit(message)
    if result.stderr:
        sys.stderr.write(result.stderr.decode(errors="replace"))
    return result.stdout


def _revision() -> str:
    """Name the commit the edition is built from, so printed links stay immutable."""
    if _run("git", "status", "--porcelain", "--untracked-files=no").strip():
        message = "Commit the sources first: printed links name the built revision"
        raise SystemExit(message)
    return _run("git", "rev-parse", "--verify", "HEAD").decode().strip()


def _walk(value: object) -> Iterator[JsonObject]:
    if isinstance(value, dict):
        if "t" in value:
            yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _bind_separators(value: object) -> None:
    """Keep each `` · `` link separator on the line of the link before it.

    A no-break space replaces the ordinary space before the middle dot, so a line
    can still break after the separator but never begins with it.
    """
    if isinstance(value, dict):
        for child in value.values():
            _bind_separators(child)
    elif isinstance(value, list):
        for index, child in enumerate(value[:-1]):
            following = value[index + 1]
            if (
                isinstance(child, dict)
                and child.get("t") == "Space"
                and isinstance(following, dict)
                and following.get("t") == "Str"
                and str(following.get("c", "")).startswith("\N{MIDDLE DOT}")
            ):
                value[index] = {"t": "Str", "c": "\N{NO-BREAK SPACE}"}
        for child in value:
            _bind_separators(child)


def _raw_tex(text: str) -> JsonObject:
    return {"t": "RawBlock", "c": ["latex", text]}


def _identifier(chapter: str, fragment: str) -> str:
    return f"{chapter}--{fragment}" if fragment else chapter


def _asset_path(path: str) -> PurePosixPath:
    target = PurePosixPath(posixpath.normpath(str(PurePosixPath("docs") / unquote(path))))
    if not (ROOT / target).resolve().is_relative_to(ROOT):
        message = f"Document resource escapes the repository: {path}"
        raise ValueError(message)
    return target


def _committed_file(target: PurePosixPath, sources: PrintSources) -> bool:
    path = ROOT / target
    if target not in sources.paths or not path.is_file():
        return False
    resolved = path.resolve()
    return resolved.is_relative_to(ROOT) and resolved.relative_to(ROOT) in sources.paths


def _print_link(
    url: str,
    chapter: str,
    sources: PrintSources,
    *,
    image: bool,
) -> str:
    link = urlsplit(url)
    if link.scheme or link.netloc:
        if image:
            message = f"Expected a local image in {chapter}.md: {url}"
            raise ValueError(message)
        if url.rstrip("/") == REPOSITORY_URL:
            return f"{REPOSITORY_URL}/tree/{sources.revision}"
        return url
    target = _asset_path(link.path) if link.path else None
    if image:
        if target is None or not _committed_file(target, sources):
            message = f"Missing committed image in {chapter}.md: {link.path}"
            raise ValueError(message)
        vector = target.with_suffix(".pdf")
        return str(vector if _committed_file(vector, sources) else target)
    name = chapter if target is None else _document_name(target)
    fragment = unquote(link.fragment)
    if name in sources.anchors and (target is None or target.suffix == ".md"):
        destination = sources.anchors[name].get(fragment)
        if destination is None:
            message = f"Missing section {fragment!r} in {name}.md from {chapter}.md"
            raise ValueError(message)
        return f"#{destination}"
    if target is None or target not in sources.paths:
        message = f"Missing committed link target {target} from {chapter}.md"
        raise ValueError(message)
    destination = f"{REPOSITORY_URL}/blob/{sources.revision}/" + quote(str(target), safe="/")
    if link.query:
        destination += f"?{link.query}"
    return f"{destination}#{quote(fragment)}" if fragment else destination


def _document_name(target: PurePosixPath) -> str:
    if target.is_relative_to("docs"):
        return target.with_suffix("").relative_to("docs").as_posix()
    return ""


def _prepare_chapter(
    blocks: list[JsonObject],
    chapter: str,
    sources: PrintSources,
) -> list[JsonObject]:
    if not blocks or blocks[0]["t"] != "Header" or blocks[0]["c"][0] != 1:
        message = f"Expected an opening level-one heading in {chapter}.md"
        raise ValueError(message)
    for node in _walk(blocks):
        if node["t"] == "Header":
            value = node["c"]
            level, attrs, _ = value
            attrs[0] = sources.anchors[chapter][attrs[0]]
            value[0] = max(level - 1, 1) if chapter == "manuscript" else level + 1
        elif node["t"] in {"Link", "Image"}:
            target = node["c"][-1]
            target[0] = _print_link(target[0], chapter, sources, image=node["t"] == "Image")
            if node["t"] == "Link":
                _wrap_doi_label(node)
        elif node["t"] == "Table":
            _wrap_table(node["c"][2], chapter)
    _bind_separators(blocks)
    return _page_headings(blocks, chapter)


def _wrap_doi_label(link: JsonObject) -> None:
    """Let xurl break a printed DOI without changing its destination or text."""
    _, label, (url, _) = link["c"]
    if len(label) != 1 or label[0]["t"] != "Str":
        return
    text = label[0]["c"]
    if re.fullmatch(r"doi:10\.[0-9]+/[A-Za-z0-9._+:/-]+", text) and url == (
        f"https://doi.org/{text.removeprefix('doi:')}"
    ):
        label[0] = {"t": "RawInline", "c": ["latex", rf"\nolinkurl{{{text}}}"]}


def _page_headings(blocks: list[JsonObject], chapter: str) -> list[JsonObject]:
    prepared = []
    if chapter == "manuscript":
        prepared.append(_raw_tex(r"\folioanchor{folio-pdf-manuscript}"))
        blocks = blocks[1:]
    for index, block in enumerate(blocks):
        heading = block["t"] == "Header"
        if heading and (not index or blocks[index - 1]["t"] != "Header"):
            lines = 6 if block["c"][0] == 1 else 5
            if index + 1 < len(blocks) and blocks[index + 1]["t"] == "Header":
                lines += 3
            prepared.append(_raw_tex(rf"\Needspace{{{lines}\baselineskip}}"))
        prepared.append(block)
        if heading:
            anchor = block["c"][1][0]
            prepared.append(_raw_tex(rf"\folioanchor{{folio-pdf-{anchor}}}"))
    return prepared


def _wrap_table(columns: list[list[JsonObject]], chapter: str) -> None:
    if any(width["t"] != "ColWidthDefault" for _, width in columns):
        return
    widths = {
        2: (0.34, 0.66),
        3: (0.40, 0.30, 0.30) if chapter == "api" else (0.25, 0.35, 0.40),
        5: (0.25, 0.15, 0.20, 0.20, 0.20),
    }.get(len(columns), (1 / len(columns),) * len(columns))
    for column, fraction in zip(columns, widths, strict=True):
        column[1] = {"t": "ColWidth", "c": fraction}


def _manuscript_parts(blocks: list[JsonObject]) -> Iterator[list[JsonObject]]:
    part = []
    numbered = False
    for block in blocks:
        if block["t"] == "Header":
            level, attrs, inlines = block["c"]
            if level == 1:
                if part:
                    yield part
                part = []
                # Template assigns the ordinal and the Markdown slug stays stable.
                numbered = bool(inlines and re.fullmatch(r"[0-9]+\.", inlines[0].get("c", "")))
                if numbered:
                    del inlines[:2]
            if not numbered:
                attrs[1].append("unnumbered")
        part.append(block)
    if part:
        yield part


def _supplement_parts(
    documents: dict[str, JsonObject],
    sources: PrintSources,
) -> Iterator[list[JsonObject]]:
    for index, supplement in enumerate(SUPPLEMENTS):
        transition = r"\clearpage"
        if index == 0:
            transition += (
                r"\appendix"
                r"\addtocontents{toc}{\protect\clearpage\protect\section*{Supplements}}"
            )
        raw = f"{transition}\n\n# {supplement.title} {{#{supplement.identifier}}}\n\n"
        raw += supplement.introduction + "\n"
        intro = json.loads(
            _run("pandoc", f"--from={TEMPLATE_MARKDOWN}", "--to=json", source=raw.encode())
        )
        yield _page_headings(intro["blocks"], supplement.identifier)
        for chapter in supplement.chapters:
            blocks = _prepare_chapter(documents[chapter]["blocks"], chapter, sources)
            if chapter == "reproducibility":
                # The procedures are useful entry points in the printed supplement contents.
                blocks.insert(0, _raw_tex(r"\addtocontents{toc}{\protect\setcounter{tocdepth}{3}}"))
                blocks.append(_raw_tex(r"\addtocontents{toc}{\protect\setcounter{tocdepth}{2}}"))
            yield blocks


def _stage_front_matter(manuscript: Path, figures: Path, sources: PrintSources) -> tuple[str, ...]:
    """Prepare the authored plates in the pinned renderer's single-figure format."""
    (manuscript / "frontmatter").mkdir()
    files = []
    for name in FRONT_MATTER:
        document = f"frontmatter/{name}.md"
        source = (SUPPORT / document).read_text(encoding="utf-8")
        image = f"graphical-{name}"
        plate = re.fullmatch(
            rf"# (?P<title>[^\n]+)\n\n!\[(?P<caption>[^\n]+)\]\(\.\./figures/{image}\.png\)\s*",
            source,
        )
        if plate is None:
            message = f"Expected one heading and one captioned figure in docs/{document}"
            raise ValueError(message)
        vector = PurePosixPath("docs", "figures", f"{image}.pdf")
        for asset in (vector, vector.with_suffix(".png")):
            if not _committed_file(asset, sources):
                message = f"Missing committed front-matter figure: {asset}"
                raise ValueError(message)
        shutil.copyfile(ROOT / vector, figures / vector.name)
        anchor = f"front-{name}"
        (manuscript / document).write_text(
            f"# {plate['title']} {{#{anchor} .unnumbered}}\n\n"
            f"![{plate['caption']}](../figures/{vector.name}){{#fig:{anchor}}}\n",
            encoding="utf-8",
        )
        files.append(document)
    return tuple(files)


def _stage_manuscript(
    documents: dict[str, JsonObject],
    sources: PrintSources,
    temporary: Path,
) -> Path:
    project = temporary / "paper"
    manuscript_dir = project / "manuscript"
    manuscript_dir.mkdir(parents=True)
    figures = project / "output" / "figures"
    figures.mkdir(parents=True)
    shutil.copyfile(SUPPORT / PREAMBLE, manuscript_dir / "preamble.md")
    config = (SUPPORT / CONFIG).read_text(encoding="utf-8")
    if REVISION_FIELD not in config or FRONT_MATTER_FIELD not in config:
        message = f"{CONFIG} must carry the repository revision and front-matter placeholders"
        raise ValueError(message)
    front_matter = _stage_front_matter(manuscript_dir, figures, sources)
    (manuscript_dir / "config.yaml").write_text(
        config.replace(REVISION_FIELD, sources.revision).replace(
            FRONT_MATTER_FIELD, json.dumps(front_matter)
        ),
        encoding="utf-8",
    )
    shutil.copyfile(SUPPORT / COVER, figures / Path(COVER).name)
    manuscript = documents["manuscript"]
    body = _prepare_chapter(manuscript["blocks"], "manuscript", sources)
    article_parts = tuple(_manuscript_parts(body))
    parts = (*article_parts, *_supplement_parts(documents, sources))
    for number, blocks in enumerate(parts):
        for node in _walk(blocks):
            if node["t"] == "Image":
                target = node["c"][-1]
                source = ROOT / target[0]
                shutil.copyfile(source, figures / source.name)
                target[0] = f"../figures/{source.name}"
        section = {**manuscript, "meta": {}, "blocks": blocks}
        # Preserve table column proportions across the native renderer's Markdown read
        # by allowing Pandoc to wrap the cells.
        wrap = ("--wrap=auto", "--columns=100")
        rendered = _run(
            "pandoc",
            "--from=json",
            f"--to={TEMPLATE_MARKDOWN}",
            *wrap,
            source=json.dumps(section).encode(),
        )
        (manuscript_dir / f"{number:02}.md").write_bytes(rendered)
    return project


def _export_template(template_root: Path, temporary: Path) -> Path:
    upstream = temporary / "template"
    upstream.mkdir()
    archive = _run(
        "git",
        "-C",
        str(template_root),
        "archive",
        "--format=tar",
        TEMPLATE_COMMIT,
        "infrastructure",
        "pyproject.toml",
        "uv.lock",
    )
    with tarfile.open(fileobj=BytesIO(archive), mode="r:") as snapshot:
        snapshot.extractall(upstream, filter="data")
    return upstream


def _build_manuscript(
    template_root: Path,
    interpreter: Path,
    documents: dict[str, JsonObject],
    sources: PrintSources,
    temporary: Path,
) -> None:
    template = _export_template(template_root, temporary)
    project = _stage_manuscript(documents, sources, temporary)
    runtime = {
        key: os.environ[key]
        for key in ("HOME", "PATH", "LANG", "LC_ALL", "TMPDIR", "SystemRoot")
        if key in os.environ
    }
    runtime.update(XDG_CACHE_HOME=str(temporary / "cache"), TZ="UTC")
    _run(
        str(interpreter),
        "-I",
        "-B",
        str(SUPPORT / "template_paper.py"),
        str(template),
        str(project),
        str(temporary),
        sources.revision,
        environment=runtime,
    )


def _print_sources(revision: str, documents: dict[str, JsonObject]) -> PrintSources:
    tracked = _run("git", "ls-tree", "-rtz", "--name-only", revision).split(b"\0")
    paths = frozenset(PurePosixPath(os.fsdecode(path)) for path in tracked if path)
    anchors = {f"frontmatter/{name}": {"": f"front-{name}"} for name in FRONT_MATTER}
    for chapter, document in documents.items():
        # The manuscript title goes on the cover. Article links open at the abstract.
        opening = _identifier(chapter, "abstract") if chapter == "manuscript" else chapter
        destinations = {"": opening}
        for node in _walk(document["blocks"]):
            if node["t"] == "Header":
                level, (fragment, _, _), _ = node["c"]
                destinations[fragment] = opening if level == 1 else _identifier(chapter, fragment)
        anchors[chapter] = destinations
    sources = PrintSources(revision, paths, anchors)
    inputs = (
        *(f"{chapter}.md" for chapter in CHAPTERS),
        *(f"frontmatter/{name}.md" for name in FRONT_MATTER),
        "manuscript.src.md",
        "manuscript-facts.json",
        "reproducibility.src.md",
        "build_pdfs.py",
        "template_paper.py",
        "check_manuscript_pdf.py",
        "hydrate_manuscript.py",
        CONFIG,
        PREAMBLE,
        COVER,
    )
    for name in inputs:
        if not _committed_file(PurePosixPath("docs", name), sources):
            message = f"Missing committed manuscript input: docs/{name}"
            raise ValueError(message)
    return sources


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory for the integrated manuscript PDF")
    parser.add_argument(
        "--template-root",
        type=Path,
        required=True,
        help="Local docxology/template Git checkout containing the pinned commit",
    )
    parser.add_argument(
        "--template-python",
        type=Path,
        help="Python environment synced to the pinned Template lock (default: checkout .venv)",
    )
    args = parser.parse_args()
    template_root = args.template_root.resolve()
    interpreter = (args.template_python or template_root / ".venv/bin/python").absolute()
    if not interpreter.is_file():
        parser.error("Prepare the pinned Template Python environment before rendering")
    for executable in ("git", "pandoc", "xelatex"):
        if shutil.which(executable) is None:
            parser.error(f"{executable} is required")
    revision = _revision()
    _run(sys.executable, str(SUPPORT / "hydrate_manuscript.py"), "--check")
    documents = {
        name: json.loads(_run("pandoc", "--from", MARKDOWN, "--to", "json", f"docs/{name}.md"))
        for name in CHAPTERS
    }
    sources = _print_sources(revision, documents)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="folio-print-", dir=output) as scratch:
        temporary = Path(scratch)
        _build_manuscript(template_root, interpreter, documents, sources, temporary)
        (temporary / MANUSCRIPT_PDF).replace(output / MANUSCRIPT_PDF)
    sys.stdout.write(f"{output / MANUSCRIPT_PDF}\n")


if __name__ == "__main__":
    _main()
