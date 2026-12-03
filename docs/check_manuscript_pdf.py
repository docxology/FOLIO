# ruff: noqa: INP001
"""Check navigation and source revision in a rendered FOLIO manuscript."""

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from pypdf import PdfReader
from pypdf.generic import ArrayObject, Destination, IndirectObject

_FRONT_PLATES = ("p3if-cube", "p3if", "inquiry", "verification")
_STARTS = (
    "folio-pdf-manuscript--abstract",
    "folio-pdf-supplement-operator",
    "folio-pdf-supplement-reference",
    "folio-pdf-reproducibility",
)


def _check_destination(
    destination: object,
    names: dict[str, int],
    page_refs: set[IndirectObject],
    page: int,
) -> None:
    if isinstance(destination, str) and (destination in names or destination.lstrip("/") in names):
        return
    if isinstance(destination, ArrayObject) and destination:
        target = destination[0]
        if isinstance(target, IndirectObject) and target in page_refs:
            return
    message = f"Page {page} has an unresolved internal link: {destination}"
    raise ValueError(message)


def _check_bookmarks(reader: PdfReader) -> None:
    pending = list(reader.outline)
    if not pending:
        message = "The PDF has no bookmarks"
        raise ValueError(message)
    while pending:
        entry = pending.pop()
        if isinstance(entry, list):
            pending.extend(entry)
        elif isinstance(entry, Destination) and reader.get_destination_page_number(entry) < 0:
            message = f"Bookmark has no page: {entry.title}"
            raise ValueError(message)


def _check_front_matter(reader: PdfReader) -> None:
    headings = {
        entry.title: reader.get_destination_page_number(entry)
        for entry in reader.outline
        if isinstance(entry, Destination)
    }
    directory = Path(__file__).resolve().parent / "frontmatter"
    for index, name in enumerate(_FRONT_PLATES, 1):
        first_line = (directory / f"{name}.md").read_text(encoding="utf-8").splitlines()[0]
        title = first_line.removeprefix("# ")
        if headings.get(title) != index or title not in reader.pages[index].extract_text():
            message = f"Expected the graphical abstract {title!r} on PDF page {index + 1}"
            raise ValueError(message)


def _is_revision_link(uri: str, revision: str, page: int) -> bool:
    link = urlsplit(uri)
    parts = link.path.strip("/").split("/")
    repository = link.hostname, *(part.lower() for part in parts[:2])
    if repository != ("github.com", "docxology", "folio"):
        return False
    if parts[2:4] not in (["blob", revision], ["tree", revision]):
        message = f"Page {page} has a FOLIO link that does not name {revision}: {uri}"
        raise ValueError(message)
    return True


def _check_links(reader: PdfReader, names: dict[str, int], revision: str) -> tuple[int, int]:
    page_refs = {p.indirect_reference for p in reader.pages if p.indirect_reference is not None}
    internal = pinned = 0
    for number, page in enumerate(reader.pages, 1):
        for annotation in page.get("/Annots", []):
            link = annotation.get_object()
            if link.get("/Subtype") != "/Link":
                continue
            action = link.get("/A", {})
            if "/Dest" in link or action.get("/S") == "/GoTo":
                _check_destination(link.get("/Dest", action.get("/D")), names, page_refs, number)
                internal += 1
            if action.get("/S") == "/URI":
                pinned += _is_revision_link(str(action["/URI"]), revision, number)
    if not internal or not pinned:
        message = "Expected both internal navigation and revision-pinned FOLIO links"
        raise ValueError(message)
    return internal, pinned


def check_manuscript(path: Path, revision: str) -> tuple[int, int, int]:
    """Check the cover, edition order, internal targets, and commit-specific links."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        message = "The expected source revision must be a full Git commit SHA"
        raise ValueError(message)
    reader = PdfReader(path, strict=True)
    title = reader.metadata.title if reader.metadata else None
    if not reader.pages or not title or ":" in title:
        message = "Expected a cover page and a manuscript title without a colon"
        raise ValueError(message)
    cover = " ".join(reader.pages[0].extract_text().split())
    if title not in cover or "GRAPHICAL ABSTRACT" not in cover:
        message = "The cover lacks its title or graphical abstract"
        raise ValueError(message)
    names = {
        name: reader.get_destination_page_number(destination)
        for name, destination in reader.named_destinations.items()
    }
    _check_front_matter(reader)
    abstract, operator, technical, reproduction = (names.get(name, -1) for name in _STARTS)
    if not len(_FRONT_PLATES) < abstract < operator < technical <= reproduction < len(reader.pages):
        message = "The abstract, guides, or reproduction chapter are missing or out of order"
        raise ValueError(message)
    missing = [name for name, page in names.items() if not 0 <= page < len(reader.pages)]
    if missing:
        message = f"Named destinations have no page: {', '.join(missing)}"
        raise ValueError(message)
    _check_bookmarks(reader)
    internal, pinned = _check_links(reader, names, revision)
    return len(reader.pages), internal, pinned


def main() -> None:
    """Check an existing PDF against the source commit independently of rendering."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    try:
        pages, links, pinned = check_manuscript(args.pdf, args.revision)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    sys.stdout.write(f"{pages} pages, {links} internal links, {pinned} revision-pinned links\n")


if __name__ == "__main__":
    main()
