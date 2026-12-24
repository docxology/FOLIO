# ruff: noqa: INP001
"""Time verified P3IF import, transition, citation replay, and retention."""

from __future__ import annotations

import argparse
import json
import os
import platform
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import TYPE_CHECKING, ClassVar, Literal, TypedDict

from p3if_workdir import resolved_temporary_directory
from pydantic import BaseModel, ConfigDict

from folio.p3if_change_evidence import (
    P3IFChangeEvidenceRequest,
    P3IFChangeKind,
    preview_p3if_source_citation,
    retain_p3if_change,
)
from folio.p3if_library import audit_p3if, export_p3if, import_p3if, transition_p3if
from folio.records import verify_workspace
from folio.source import resolve_anchor
from folio.storage import Store

if TYPE_CHECKING:
    from folio.p3if_change_evidence import P3IFSourceCitation

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "p3if-public"
ROLES: tuple[Literal["before", "after"], ...] = ("before", "after")


class ExpectedSpan(BaseModel):
    """Reference location of a complete declaration in the original source."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    pointer: str
    start_char: int
    end_char: int
    start_byte: int
    end_byte: int
    quote_sha256: str


class Question(BaseModel):
    """One declaration requested on both sides of a pair."""

    id: str
    kind: P3IFChangeKind
    before: ExpectedSpan | None
    after: ExpectedSpan | None


class Event(BaseModel):
    """Graph event identity and changed fields in the fixture key."""

    id: str
    kind: P3IFChangeKind
    change: str
    fields: tuple[str, ...]
    rewired: bool


class ExpectedTransition(BaseModel):
    """Expected comparison classification and events."""

    classification: str
    events: tuple[Event, ...]


class Case(BaseModel):
    """Manifest record for one snapshot pair."""

    case_id: str
    before_sha256: str
    after_sha256: str
    citations: tuple[Question, ...]
    expected: ExpectedTransition


class Manifest(BaseModel):
    """The bundled public reference cases."""

    cases: tuple[Case, ...]


class CaseReceipt(TypedDict):
    """Validated case denominators and phase samples."""

    case_id: str
    classification: str
    bytes: int
    events: int
    citation_sides: int
    present_sides: int
    absent_sides: int
    phases: dict[str, dict[str, object]]


def _require(condition: bool, context: str) -> None:
    if not condition:
        raise RuntimeError(context)


def _check_citation(
    actual: P3IFSourceCitation, expected: ExpectedSpan | None, source: bytes, digest: str
) -> None:
    _require(actual.source_sha256 == digest, "Citation has the wrong source digest")
    span = actual.span
    if expected is None or span is None:
        _require(expected is None and span is None, "Citation presence disagrees with the key")
        return
    _require(
        (span.pointer, span.start, span.end, span.start_byte, span.end_byte, span.quote_sha256)
        == (
            expected.pointer,
            expected.start_char,
            expected.end_char,
            expected.start_byte,
            expected.end_byte,
            expected.quote_sha256,
        ),
        "Citation offsets or quotation digest disagree with the key",
    )
    quote = source[span.start_byte : span.end_byte]
    _require(quote == source.decode()[span.start : span.end].encode(), "Offsets disagree")
    _require(sha256(quote).hexdigest() == span.quote_sha256, "Quotation digest disagrees")


def _sample(workspace: Path, case: Case, before: bytes, after: bytes) -> dict[str, int]:
    store = Store(workspace)
    start = perf_counter_ns()
    entries = import_p3if(store, before), import_p3if(store, after)
    imported = perf_counter_ns()
    report = transition_p3if(store, entries[0].import_id, entries[1].import_id, offset=0)
    transitioned = perf_counter_ns()
    citations = tuple(
        tuple(
            preview_p3if_source_citation(store, entry.import_id, q.kind, q.id)
            for q in case.citations
        )
        for entry in entries
    )
    cited = perf_counter_ns()
    phases = {
        "import_pair": imported - start,
        "transition_page": transitioned - imported,
        "replay_citations": cited - transitioned,
    }

    _require(
        report.next_offset is None and report.total == len(case.expected.events),
        "Transition page has the wrong event count",
    )
    _require(
        {(e.kind, e.id, e.change, e.fields, e.rewired) for e in report.transition.events}
        == {(e.kind, e.id, e.change, e.fields, e.rewired) for e in case.expected.events},
        "Transition events disagree with the key",
    )
    digests = case.before_sha256, case.after_sha256
    sources = before, after
    expected_by_role = dict(zip(ROLES, sources, strict=True))
    for entry, source in zip(entries, sources, strict=True):
        _require(export_p3if(store, entry.import_id) == source, "Export changed original bytes")
    for role, matches, source, digest in zip(ROLES, citations, sources, digests, strict=True):
        for actual, question in zip(matches, case.citations, strict=True):
            expected = question.before if role == "before" else question.after
            _check_citation(actual, expected, source, digest)
    audit = audit_p3if(store, entries[0].import_id, entries[1].import_id)
    _require(audit.audit.classification == case.expected.classification, "Audit disagrees")

    if case.expected.events:
        requests = [
            P3IFChangeEvidenceRequest(
                before_import_id=entries[0].import_id,
                after_import_id=entries[1].import_id,
                kind=event.kind,
                event_id=event.id,
            )
            .model_dump_json()
            .encode()
            for event in case.expected.events
        ]
        start = perf_counter_ns()
        drafts = [retain_p3if_change(store, body) for body in requests]
        phases["retain_changes"] = perf_counter_ns() - start
        questions = {(q.kind, q.id): q for q in case.citations}
        for draft in drafts:
            evidence = draft.evidence
            question = questions[evidence.kind, evidence.event_id]
            for side, expected, binding in (
                ("before", question.before, evidence.before),
                ("after", question.after, evidence.after),
            ):
                anchors = [
                    anchor for anchor in draft.anchors if anchor.document_id == binding.document_id
                ]
                _require(len(anchors) == int(expected is not None), "Anchor presence disagrees")
                if expected is not None:
                    (anchor,) = anchors
                    resolved = resolve_anchor(store, anchor.anchor_id).encode()
                    source = expected_by_role[side]
                    _require(
                        resolved == source[expected.start_byte : expected.end_byte],
                        "Retained anchor resolves to a different quotation",
                    )

    start = perf_counter_ns()
    errors = verify_workspace(store)
    phases["verify_workspace"] = perf_counter_ns() - start
    _require(not errors, "Workspace verification failed")
    return phases


def _summarize(samples: list[int]) -> dict[str, object]:
    return {
        "samples_ns": samples,
        "median_ns": median(samples),
        "p90_ns": sorted(samples)[ceil(0.9 * len(samples)) - 1],
    }


def _benchmark(fixtures: Path, repetitions: int) -> dict[str, object]:
    raw = (fixtures / "case-manifest.json").read_bytes()
    cases = Manifest.model_validate_json(raw).cases
    sources = {
        case.case_id: (
            (fixtures / case.case_id / "before.json").read_bytes(),
            (fixtures / case.case_id / "after.json").read_bytes(),
        )
        for case in cases
    }
    samples: dict[str, dict[str, list[int]]] = {case.case_id: {} for case in cases}
    for index in range(repetitions + 1):
        ordered = cases[index % len(cases) :] + cases[: index % len(cases)]
        for case in ordered:
            before, after = sources[case.case_id]
            with resolved_temporary_directory("folio-replay-benchmark-") as workspace:
                timings = _sample(workspace, case, before, after)
            if index:
                for phase, nanoseconds in timings.items():
                    samples[case.case_id].setdefault(phase, []).append(nanoseconds)

    rows: list[CaseReceipt] = []
    for case in cases:
        sides = [side for q in case.citations for side in (q.before, q.after)]
        rows.append(
            {
                "case_id": case.case_id,
                "classification": case.expected.classification,
                "bytes": sum(map(len, sources[case.case_id])),
                "events": len(case.expected.events),
                "citation_sides": len(sides),
                "present_sides": sum(side is not None for side in sides),
                "absent_sides": sum(side is None for side in sides),
                "phases": {
                    phase: _summarize(values) for phase, values in samples[case.case_id].items()
                },
            }
        )
    return {
        "schema_version": "folio.benchmark.p3if-replay.v1",
        "fixture_manifest_sha256": sha256(raw).hexdigest(),
        "environment": {
            "folio": version("folio-inquiry"),
            "python": platform.python_version(),
            "system": platform.system(),
            "architecture": platform.machine(),
            "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "cpu_affinity": sorted(os.sched_getaffinity(0))
            if hasattr(os, "sched_getaffinity")
            else None,
        },
        "measured_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "protocol": {
            "samples_per_case": repetitions,
            "warmups_per_case": 1,
            "case_order": "Rotate case order each round, with a fresh workspace per case.",
            "timing": (
                "Wall nanoseconds by phase. Fixture reads, export checks, audit, "
                "and harness assertions are outside timed phases."
            ),
        },
        "totals": {
            "cases": len(cases),
            "events": sum(row["events"] for row in rows),
            "citation_sides": sum(row["citation_sides"] for row in rows),
            "present_sides": sum(row["present_sides"] for row in rows),
            "absent_sides": sum(row["absent_sides"] for row in rows),
        },
        "cases": rows,
    }


def main() -> None:
    """Run the replay on local fixtures and write a benchmark receipt."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument("--samples", type=int, default=21)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    receipt = _benchmark(args.fixtures, args.samples)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    _ = args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
