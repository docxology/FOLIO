"""Bounded XML tree construction with parser-level DTD and entity refusal."""

import pyexpat
from typing import Final, Never
from xml.etree.ElementTree import Element, TreeBuilder

from folio.contracts import FolioError
from folio.extraction_models import IngestLimits


def _forbidden(*_values: str | int | bool | None) -> Never:
    msg = "DOCX XML DTDs, entities and external references are forbidden"
    raise FolioError(msg)


class XmlMetadataBudget:
    """Accumulate expanded XML metadata across every part in one package."""

    def __init__(self, limits: IngestLimits) -> None:
        """Start a package-owned, mutable metadata accumulator."""
        self.limits: IngestLimits = limits
        self.used: int = 0

    def name(self, value: str) -> int:
        """Check individual names before constructing a retained expanded name."""
        if len(value) > self.limits.max_xml_name_bytes:
            msg = "DOCX XML namespace or expanded-name budget exceeded"
            raise FolioError(msg)
        size = len(value.encode("utf-8")) + (1 if "}" in value else 0)
        if size > self.limits.max_xml_name_bytes:
            msg = "DOCX XML namespace or expanded-name budget exceeded"
            raise FolioError(msg)
        return size

    def add(self, size: int) -> None:
        """Refuse excess metadata before the tree builder retains it."""
        self.used += size
        if self.used > self.limits.max_xml_metadata_bytes:
            msg = "DOCX XML metadata budget exceeded"
            raise FolioError(msg)

    def element(self, name: str, attributes: dict[str, str]) -> None:
        """Admit all expanded names and attribute values before retaining a node."""
        self.add(self.name(name))
        for key, value in attributes.items():
            self.add(self.name(key))
            if len(value) > self.limits.max_xml_metadata_bytes:
                msg = "DOCX XML attribute metadata budget exceeded"
                raise FolioError(msg)
            self.add(len(value.encode("utf-8")))

    def namespace(self, _prefix: str | None, uri: str | None) -> None:
        """Bound namespace declarations before expanded element names are emitted."""
        if uri is not None:
            self.add(self.name(uri))


def parse_xml(
    data: bytes, limits: IngestLimits, *, metadata: XmlMetadataBudget | None = None
) -> Element:
    """Parse encoded XML under finite depth, node and decoded-text budgets."""
    if pyexpat.version_info < (2, 7, 2):
        msg = "DOCX XML requires Expat >= 2.7.2"
        raise FolioError(msg)
    builder = TreeBuilder()
    budget = metadata if metadata is not None else XmlMetadataBudget(limits)
    parser = pyexpat.ParserCreate(namespace_separator="}")
    depth = 0
    nodes = 0
    text_bytes = 0

    def qualified(name: str) -> str:
        return "{" + name if "}" in name else name

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal depth, nodes
        depth += 1
        nodes += 1
        if depth > limits.max_xml_depth or nodes > limits.max_xml_nodes:
            msg = "DOCX XML depth or node budget exceeded"
            raise FolioError(msg)
        budget.element(name, attributes)
        _ = builder.start(qualified(name), attributes)

    def end(name: str) -> None:
        nonlocal depth
        _ = builder.end(qualified(name))
        depth -= 1

    def text(value: str) -> None:
        nonlocal text_bytes
        text_bytes += len(value.encode("utf-8"))
        if text_bytes > limits.max_xml_text_bytes:
            msg = "DOCX XML text budget exceeded"
            raise FolioError(msg)
        builder.data(value)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    parser.StartNamespaceDeclHandler = budget.namespace
    parser.StartDoctypeDeclHandler = _forbidden
    parser.EntityDeclHandler = _forbidden
    parser.ExternalEntityRefHandler = _forbidden
    _ = parser.SetParamEntityParsing(pyexpat.XML_PARAM_ENTITY_PARSING_NEVER)
    final: Final = True
    try:
        _ = parser.Parse(data, final)
        return builder.close()
    except (pyexpat.ExpatError, LookupError) as error:
        msg = "DOCX contains malformed or unsupported XML"
        raise FolioError(msg) from error
