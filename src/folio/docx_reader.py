"""Deterministic DOCX body/table extraction without rendering or external content."""

import pyexpat
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Final
from xml.etree.ElementTree import Element

from folio.contracts import FolioError
from folio.extraction_models import ExtractedSource, IngestLimits, SourceRegion
from folio.source_docx_package import read_docx_package
from folio.source_models import ParserProvenance

DOCX_PARSER: Final = ParserProvenance(
    name="folio.docx.expat", version=f"{pyexpat.EXPAT_VERSION}-policy3"
)
DOCX_POLICY2_PARSER: Final = ParserProvenance(
    name="folio.docx.expat", version=f"{pyexpat.EXPAT_VERSION}-policy2"
)
DOCX_POLICY1_PARSER: Final = ParserProvenance(
    name="folio.docx.expat", version=f"{pyexpat.EXPAT_VERSION}-policy1"
)
_WORD: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_SKIPPED: Final = frozenset({"ins", "del", "moveFrom", "moveTo", "drawing", "pict", "object"})


@dataclass(frozen=True, slots=True)
class _Body:
    """Mutable extraction buffers held by one deterministic traversal."""

    limits: IngestLimits
    preserve_paragraph_properties: bool
    pieces: list[str] = field(default_factory=list)
    regions: list[SourceRegion] = field(default_factory=list)
    limitations: set[str] = field(default_factory=set)
    lengths: list[int] = field(default_factory=lambda: [0, 0, 0])

    def admit(self, locator: str, reason: str = "") -> None:
        """Reserve emitted metadata before a region or reason is retained."""
        if len(self.regions) >= self.limits.max_regions:
            msg = "DOCX structural region budget exceeded"
            raise FolioError(msg)
        size = len(locator) + len(reason)
        if size <= self.limits.max_structure_metadata_bytes:
            size = len(locator.encode("utf-8")) + len(reason.encode("utf-8"))
        self.lengths[2] += size
        if self.lengths[2] > self.limits.max_structure_metadata_bytes:
            msg = "DOCX structural metadata budget exceeded"
            raise FolioError(msg)

    def unavailable(self, locator: str, reason: str) -> None:
        self.admit(locator, reason)
        self.regions.append(SourceRegion(locator=locator, available=False, reason=reason))
        self.limitations.add(reason)

    def _paragraph_children(self, node: Element) -> Iterator[Element]:
        return (
            child
            for child in node
            if self.preserve_paragraph_properties or child.tag != f"{_WORD}pPr"
        )

    def paragraph(self, node: Element, locator: str) -> None:
        parts: list[str] = []

        def visit(element: Element) -> None:
            local = element.tag.removeprefix(_WORD)
            if local in _SKIPPED:
                self.unavailable(f"{locator}/unsupported/{len(self.regions)}", local)
                return
            if local == "t":
                parts.append(element.text or "")
                return
            if local == "tab":
                parts.append("\t")
                return
            if local in {"br", "cr"}:
                parts.append("\n")
                return
            if local in {"instrText", "fldChar", "fldSimple"}:
                self.limitations.add("fields_not_evaluated")
                return
            for child in element:
                visit(child)

        for child in self._paragraph_children(node):
            visit(child)
        value = "".join(parts)
        separator = "\n" if self.pieces else ""
        start = self.lengths[0] + len(separator)
        self.lengths[0] = start + len(value)
        self.lengths[1] += len((separator + value).encode("utf-8"))
        if self.lengths[1] > self.limits.max_text_bytes:
            msg = "DOCX extracted text budget exceeded"
            raise FolioError(msg)
        self.pieces.append(separator + value)
        self.admit(locator)
        self.regions.append(
            SourceRegion(locator=locator, available=True, start=start, end=self.lengths[0])
        )

    def blocks(self, node: Element, locator: str) -> None:
        counts: dict[str, int] = {}
        for child in node:
            local = child.tag.removeprefix(_WORD)
            counts[local] = counts.get(local, 0) + 1
            if len(locator.encode("utf-8")) + len(local.encode("utf-8")) + len(
                str(counts[local])
            ) + 2 > (self.limits.max_structure_metadata_bytes - self.lengths[2]):
                msg = "DOCX structural metadata budget exceeded"
                raise FolioError(msg)
            path = f"{locator}/{local}/{counts[local]}"
            if local == "p":
                self.paragraph(child, path)
                continue
            if local in {"tbl", "tr", "tc"}:
                self.blocks(child, path)
                continue
            if local in {"sectPr", "tblPr", "tblGrid", "trPr", "tcPr"}:
                continue
            self.unavailable(path, f"unsupported_body_element:{local}")


def extract_docx(
    data: bytes, limits: IngestLimits, *, preserve_paragraph_properties: bool = False
) -> ExtractedSource:
    """Read an OOXML package, preserving older extraction only for replay."""
    package = read_docx_package(data, limits)
    result = _Body(limits, preserve_paragraph_properties=preserve_paragraph_properties)
    result.limitations.update({"layout_and_pagination_unavailable", "numbering_not_rendered"})
    result.blocks(package.body, "/word/document.xml/body")
    for name, index in package.external_relations:
        result.unavailable(f"/{name}/relationship/{index}", "external_reference_not_followed")
    for name in package.stories:
        result.unavailable("/" + name, "unsupported_story")
    return ExtractedSource(
        text="".join(result.pieces),
        parser=DOCX_POLICY2_PARSER if preserve_paragraph_properties else DOCX_PARSER,
        regions=tuple(result.regions),
        limitations=tuple(sorted(result.limitations)),
    )
