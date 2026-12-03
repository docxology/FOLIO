"""Deterministically project a verified P3IF graph into overlapping FOLIO frames."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from folio._vendor.p3if_interchange import (
    Interchange,
    InterchangeError,
    InterchangePerspective,
    InterchangeProcess,
    InterchangeProperty,
    interchange_sha256,
    load_interchange,
)
from folio.contracts import FolioError, Hash, Record, record_id
from folio.extraction_models import SourceStructure
from folio.ontology import Frame, Position, Scope
from folio.p3if_models import P3IFAxis, P3IFCounts, P3IFFrameBinding, P3IFImport, P3IFPreview
from folio.source_models import Document

MAX_P3IF_BYTES: Final = 4 * 1024 * 1024
MAX_P3IF_FRAME_POSITIONS: Final = 3000
type P3IFPattern = InterchangeProperty | InterchangeProcess | InterchangePerspective


@dataclass(frozen=True, slots=True)
class P3IFProjection:
    """One validated interchange with its bounded, deterministic FOLIO projection."""

    graph: Interchange
    summary: P3IFPreview
    frames: tuple[Frame, ...]


def _project_axis(
    axis: P3IFAxis,
    patterns: tuple[P3IFPattern, ...],
    graph: Interchange,
    identity: Hash,
) -> Frame:
    return Frame(
        key=f"p3if:{identity}:{axis}",
        version=1,
        question=f"Which declared P3IF {axis} positions apply?",
        definition=f"{graph.framework.name} · imported {axis} dimension",
        scope=Scope(
            domain=f"P3IF framework {graph.framework.id}",
            scale="one declared dimension",
            time="imported snapshot",
            population="positions declared in the P3IF interchange",
            purpose="Select positions for an explicitly scoped FOLIO inquiry.",
        ),
        applicability="Evaluate each position against the inquiry's retained passages.",
        rubric_version="p3if-interchange-1",
        positions=tuple(
            Position(
                key=item.id,
                label=item.name,
                definition=item.description or "The P3IF source supplies no description.",
                scope=item.domain,
                kind="model",
            )
            for item in sorted(patterns, key=lambda item: item.id)
        ),
        mode="overlapping",
        sources=(f"p3if-interchange:sha256:{identity}",),
    )


def project_p3if(data: bytes) -> P3IFProjection:
    """Validate the public format and keep sparse relations separate from FOLIO logic."""
    if len(data) > MAX_P3IF_BYTES:
        message = "P3IF interchange exceeds the local byte budget"
        raise FolioError(message)
    try:
        graph = load_interchange(data)
    except InterchangeError as error:
        message = f"Invalid P3IF interchange: {error}"
        raise FolioError(message) from error
    properties = tuple(graph.properties)
    processes = tuple(graph.processes)
    perspectives = tuple(graph.perspectives)
    if len(properties) + len(processes) + len(perspectives) > MAX_P3IF_FRAME_POSITIONS:
        message = "P3IF dimensions exceed the local frame projection position budget"
        raise FolioError(message)
    try:
        identity = interchange_sha256(graph)
    except InterchangeError as error:
        message = f"P3IF canonical encoding failed: {error}"
        raise FolioError(message) from error
    dimensions: tuple[tuple[P3IFAxis, tuple[P3IFPattern, ...]], ...] = (
        ("property", properties),
        ("process", processes),
        ("perspective", perspectives),
    )
    frames: tuple[tuple[P3IFAxis, Frame], ...] = tuple(
        (axis, _project_axis(axis, patterns, graph, identity))
        for axis, patterns in dimensions
        if patterns
    )
    return P3IFProjection(
        graph=graph,
        summary=P3IFPreview(
            framework_id=graph.framework.id,
            name=graph.framework.name,
            description=graph.framework.description,
            semantic_sha256=identity,
            source_sha256=hashlib.sha256(data).hexdigest(),
            counts=P3IFCounts(
                properties=len(properties),
                processes=len(processes),
                perspectives=len(perspectives),
                relationships=len(graph.relationships),
            ),
            frames=tuple(
                P3IFFrameBinding(
                    axis=axis, frame_id=record_id(frame), position_count=len(frame.positions)
                )
                for axis, frame in frames
            ),
        ),
        frames=tuple(frame for _, frame in frames),
    )


def check_p3if_projection(
    item: P3IFImport,
    records: Mapping[Hash, Record],
    document: Document,
    data: bytes,
) -> P3IFProjection:
    """Reject source substitution and fabricated import summaries or derived frames."""
    structure = records.get(item.structure_id)
    if (
        document.source_sha256 != item.source_sha256
        or document.text_sha256 != item.source_sha256
        or document.parser.name != "folio.utf8"
        or document.revision_of is not None
        or not isinstance(structure, SourceStructure)
        or structure.document_id != item.document_id
    ):
        message = "P3IF import requires its exact original UTF-8 source and structure"
        raise FolioError(message)
    projection = project_p3if(data)
    expected = P3IFImport.model_validate(
        {
            **projection.summary.model_dump(),
            "document_id": item.document_id,
            "structure_id": item.structure_id,
        }
    )
    if expected != item or any(
        records.get(record_id(frame)) != frame for frame in projection.frames
    ):
        message = "P3IF import does not match its verified graph and frame projection"
        raise FolioError(message)
    return projection
