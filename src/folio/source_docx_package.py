"""Guarded OOXML package identity and bounded XML-part admission."""

from dataclasses import dataclass
from io import BytesIO
from typing import Final
from xml.etree.ElementTree import Element
from zipfile import BadZipFile, ZipFile

from folio.archive_safety import ArchiveLimits, inspect_archive, read_member_bounded
from folio.contracts import FolioError
from folio.docx_xml import XmlMetadataBudget, parse_xml
from folio.extraction_models import IngestLimits

_WORD: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_TYPES: Final = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_RELS: Final = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_MAIN_TYPE: Final = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
)
_OFFICE_REL: Final = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
)
_STORY_TYPES: Final = frozenset(
    f"application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"
    for kind in ("header", "footer", "footnotes", "endnotes", "comments")
)


@dataclass(frozen=True, slots=True)
class DocxPackage:
    """Identified main body with unavailable external references and stories."""

    body: Element
    stories: tuple[str, ...]
    external_relations: tuple[tuple[str, int], ...]


def _read_members(data: bytes, limits: IngestLimits) -> tuple[tuple[str, bytes], ...]:
    """Admit every ZIP member and enforce the cumulative actual-byte budget."""
    if len(data) > limits.max_input_bytes:
        msg = "DOCX source exceeds input budget"
        raise FolioError(msg)
    archive_limits = ArchiveLimits(
        max_archive_bytes=limits.max_input_bytes,
        max_members=limits.max_archive_members,
        max_member_bytes=limits.max_member_bytes,
        max_total_bytes=limits.max_archive_total_bytes,
        max_ratio=limits.max_compression_ratio,
    )
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = inspect_archive(archive, limits=archive_limits)
            payloads: dict[str, bytes] = {}
            remaining = limits.max_archive_total_bytes
            for member in members:
                if member.is_directory:
                    continue
                payload = read_member_bounded(archive, member, max_bytes=remaining)
                remaining -= len(payload)
                payloads[member.name] = payload
    except (BadZipFile, OSError) as error:
        msg = "Source is not a valid DOCX package"
        raise FolioError(msg) from error
    return tuple(payloads.items())


def _part_types(types: Element, names: tuple[str, ...]) -> dict[str, str]:
    """Resolve declared part roles independently of conventional ZIP filenames."""
    overrides = {
        item.get("PartName", "").removeprefix("/"): item.get("ContentType", "")
        for item in types
        if item.tag == _TYPES + "Override"
    }
    defaults = {
        item.get("Extension", ""): item.get("ContentType", "")
        for item in types
        if item.tag == _TYPES + "Default"
    }
    return {name: overrides.get(name, defaults.get(name.rsplit(".", 1)[-1], "")) for name in names}


def read_docx_package(data: bytes, limits: IngestLimits) -> DocxPackage:
    """Identify the main document and parse package XML without following references."""
    payloads = dict(_read_members(data, limits))
    required = {"[Content_Types].xml", "_rels/.rels", "word/document.xml"}
    if not required.issubset(payloads):
        msg = "Source is not a recognized DOCX package"
        raise FolioError(msg)
    metadata = XmlMetadataBudget(limits)
    types = parse_xml(payloads["[Content_Types].xml"], limits, metadata=metadata)
    content_types = _part_types(types, tuple(payloads))
    xml: dict[str, Element] = {"[Content_Types].xml": types}
    external_relations: list[tuple[str, int]] = []
    for name, payload in payloads.items():
        if name == "[Content_Types].xml":
            continue
        content_type = content_types[name]
        if not (
            name.endswith((".xml", ".rels"))
            or content_type.endswith("+xml")
            or content_type in {"application/xml", "text/xml"}
        ):
            continue
        parsed = parse_xml(payload, limits, metadata=metadata)
        if name in required:
            xml[name] = parsed
        if name.endswith(".rels"):
            external_relations.extend(
                (name, index)
                for index, relation in enumerate(parsed, start=1)
                if relation.tag == _RELS + "Relationship"
                and relation.get("TargetMode") == "External"
            )
    relations = xml["_rels/.rels"]
    if not any(
        item.tag == _TYPES + "Override"
        and item.get("PartName") == "/word/document.xml"
        and item.get("ContentType") == _MAIN_TYPE
        for item in types
    ) or not any(
        item.tag == _RELS + "Relationship"
        and item.get("Type") == _OFFICE_REL
        and item.get("Target") == "word/document.xml"
        and item.get("TargetMode", "Internal") == "Internal"
        for item in relations
    ):
        msg = "DOCX package lacks a supported main document relationship"
        raise FolioError(msg)
    root = xml["word/document.xml"]
    body = root.find(_WORD + "body")
    if root.tag != _WORD + "document" or body is None:
        msg = "DOCX main document has no supported body"
        raise FolioError(msg)
    stories = tuple(
        name
        for name in sorted(payloads)
        if content_types[name] in _STORY_TYPES
        or (
            name.startswith("word/")
            and name.endswith(".xml")
            and any(
                marker in name for marker in ("header", "footer", "footnote", "endnote", "comment")
            )
        )
    )
    return DocxPackage(body=body, stories=stories, external_relations=tuple(external_relations))
