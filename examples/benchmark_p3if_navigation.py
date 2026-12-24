# ruff: noqa: INP001
"""Compare exact citation navigation with and without supplied P3IF pointers.

Both arms share validated source bytes and a positional index of declaration spans.
A supplied pointer skips the stable-ID find. Without a pointer, the reader finds
the ID within its kind and cites the resulting pointer. Absence requires scanning
the whole kind. The timed workload begins after indexing and hint construction.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from contextlib import suppress
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from typing import TYPE_CHECKING, ClassVar, Literal

from p3if_workdir import resolved_temporary_directory
from pydantic import BaseModel, ConfigDict
from verify_p3if_citation import COLLECTIONS, _pointer_interval, element_intervals, verify

from folio.p3if_change_evidence import P3IFChangeKind, preview_p3if_change_citations
from folio.p3if_library import audit_p3if, import_p3if
from folio.storage import Store

if TYPE_CHECKING:
    from collections.abc import Mapping

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "tests" / "fixtures" / "p3if-public"
PUBLIC_REVISION = "9c7df292e68c8593c9ac7595936fa6afbeff7c89"
MANIFEST_SHA256 = {
    "4fb4289eba24307bcb78e01082a6732eedb2cfed8a337f2d056578d1401c017a": "full",
    "0781d2682c76a69d6b6c5d67f1126748af8c989f5b53118bc6267b12821f22d4": "bundled",
}
SCHEMA = "folio.p3if-navigation-benchmark.v1"
type Role = Literal["before", "after"]
type Arm = Literal["pointer", "fallback"]
type Distribution = dict[str, int | float]
ROLES: tuple[Role, Role] = ("before", "after")
ARMS: tuple[Arm, Arm] = ("pointer", "fallback")


class _KeyModel(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True, strict=True)


class _CitationKey(_KeyModel):
    kind: P3IFChangeKind
    id: str


class _Expected(_KeyModel):
    classification: Literal["identical_bytes", "encoding_only", "declared_change"]
    events: tuple[_CitationKey, ...]


class _CaseKey(_KeyModel):
    case_id: str
    domain: str
    before_sha256: str
    after_sha256: str
    citations: tuple[_CitationKey, ...]
    expected: _Expected


class _CaseManifest(_KeyModel):
    schema_version: Literal["p3if.citation-case-manifest.v1"]
    cases: tuple[_CaseKey, ...]


@dataclass(frozen=True, slots=True)
class _Declaration:
    pointer: str
    kind: str
    identity: str
    start: int
    end: int
    start_byte: int
    end_byte: int


@dataclass(frozen=True, slots=True)
class _Source:
    raw: bytes
    digest: str
    by_pointer: Mapping[str, _Declaration]
    by_kind: Mapping[str, tuple[_Declaration, ...]]


@dataclass(frozen=True, slots=True)
class _Query:
    role: Role
    kind: P3IFChangeKind
    identity: str
    hint: str | None


@dataclass(frozen=True, slots=True)
class _Span:
    pointer: str
    start: int
    end: int
    start_byte: int
    end_byte: int
    quote_sha256: str


@dataclass(frozen=True, slots=True)
class _Proof:
    source_sha256: str
    kind: P3IFChangeKind
    declaration_id: str
    span: _Span | None


@dataclass(frozen=True, slots=True)
class _Result:
    proofs: tuple[_Proof, ...]
    pointer_lookups: int
    stable_id_finds: int
    declarations_examined: int

    def counts(self) -> dict[str, int]:
        return {
            "correct_sides": len(self.proofs),
            "pointer_lookups": self.pointer_lookups,
            "stable_id_finds": self.stable_id_finds,
            "reader_operations": self.pointer_lookups + self.stable_id_finds,
            "declarations_examined": self.declarations_examined,
        }


@dataclass(frozen=True, slots=True)
class _Workload:
    key: _CaseKey
    sources: Mapping[Role, _Source]
    queries: tuple[_Query, ...]
    expected: Mapping[Arm, _Result]


@dataclass(frozen=True, slots=True)
class _Timing:
    wall_ns: float
    cpu_ns: float


@dataclass(frozen=True, slots=True)
class _PairTiming:
    first: Arm
    pointer: _Timing
    fallback: _Timing


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _index_source(raw: bytes) -> _Source:
    text = raw.decode("utf-8")
    document = json.loads(text)
    by_kind: dict[str, tuple[_Declaration, ...]] = {}
    for kind, member in COLLECTIONS.items():
        if kind == "framework":
            intervals = (_pointer_interval(text, kind, "/framework"),)
            ids = (document[member]["id"],)
        else:
            intervals = tuple(element_intervals(text, member))
            ids = tuple(item["id"] for item in document[member])
        by_kind[kind] = tuple(
            _Declaration(
                f"/{member}" if kind == "framework" else f"/{member}/{index}",
                kind,
                identity,
                start,
                end,
                len(text[:start].encode("utf-8")),
                len(text[:end].encode("utf-8")),
            )
            for index, ((start, end), identity) in enumerate(zip(intervals, ids, strict=True))
        )
    by_pointer = {item.pointer: item for group in by_kind.values() for item in group}
    return _Source(raw, sha256(raw).hexdigest(), by_pointer, by_kind)


def _find(source: _Source, query: _Query) -> tuple[str | None, int]:
    candidates = source.by_kind[query.kind]
    for examined, entry in enumerate(candidates, start=1):
        if entry.identity == query.identity:
            return entry.pointer, examined
    return None, len(candidates)


def _cite(source: _Source, query: _Query, pointer: str) -> _Span:
    entry = source.by_pointer[pointer]
    if (entry.kind, entry.identity) != (query.kind, query.identity):
        message = "Reader pointer identifies a different declaration."
        raise ValueError(message)
    quote = source.raw[entry.start_byte : entry.end_byte]
    return _Span(
        pointer, entry.start, entry.end, entry.start_byte, entry.end_byte, sha256(quote).hexdigest()
    )


def _replay(sources: Mapping[Role, _Source], queries: tuple[_Query, ...], arm: Arm) -> _Result:
    proofs = []
    cites = finds = examined = 0
    for query in queries:
        source = sources[query.role]
        pointer = query.hint if arm == "pointer" else None
        if pointer is None:
            finds += 1
            pointer, checked = _find(source, query)
            examined += checked
        span = None
        if pointer is not None:
            cites += 1
            examined += 1
            span = _cite(source, query, pointer)
        proofs.append(_Proof(source.digest, query.kind, query.identity, span))
    return _Result(tuple(proofs), cites, finds, examined)


def _package_hints(
    store: Store, key: _CaseKey, sources: Mapping[Role, _Source]
) -> dict[tuple[Role, str, str], str]:
    before, after = (import_p3if(store, sources[role].raw).import_id for role in ROLES)
    audited = audit_p3if(store, before, after)
    _expect(audited.audit.classification == key.expected.classification, "Case class changed.")
    seen: set[tuple[str, str]] = set()
    hints: dict[tuple[Role, str, str], str] = {}
    offset = 0
    while True:
        page = preview_p3if_change_citations(store, before, after, offset=offset)
        _expect(
            (page.before_source_sha256, page.after_source_sha256)
            == (key.before_sha256, key.after_sha256),
            "The package returned a citation page for different sources.",
        )
        for item in page.items:
            seen.add((item.kind, item.event_id))
            for role, span in zip(ROLES, (item.before, item.after), strict=True):
                if span is not None:
                    hints[role, item.kind, item.event_id] = span.pointer
        if page.next_offset is None:
            break
        offset = page.next_offset
    _expect(
        seen == {(event.kind, event.id) for event in key.expected.events},
        f"The package and the independent key disagree on {key.case_id} change identities.",
    )
    return hints


def _prepare(case_dir: Path, workspace: Path, manifest_raw: bytes) -> tuple[_Workload, ...]:
    key = _CaseManifest.model_validate_json(manifest_raw)
    independent_key = json.loads(manifest_raw)
    result = []
    for case in key.cases:
        raw = {role: (case_dir / case.case_id / f"{role}.json").read_bytes() for role in ROLES}
        _expect(
            tuple(sha256(raw[role]).hexdigest() for role in ROLES)
            == (case.before_sha256, case.after_sha256),
            f"{case.case_id} source bytes differ from the manifest.",
        )
        sources = {role: _index_source(raw[role]) for role in ROLES}
        hints = _package_hints(Store(workspace / case.case_id), case, sources)
        queries = tuple(
            _Query(role, citation.kind, citation.id, hints.get((role, citation.kind, citation.id)))
            for citation in case.citations
            for role in ROLES
        )
        expected = {arm: _replay(sources, queries, arm) for arm in ARMS}
        for replayed in expected.values():
            for query, proof in zip(queries, replayed.proofs, strict=True):
                verify(
                    independent_key,
                    sources[query.role].raw,
                    case_id=case.case_id,
                    kind=query.kind,
                    stable_id=query.identity,
                    side=query.role,
                    proof=asdict(proof),
                )
        _expect(expected["pointer"].proofs == expected["fallback"].proofs, "Arm proofs differ.")
        result.append(_Workload(case, sources, queries, expected))
    return tuple(result)


def _time_batch(workload: _Workload, arm: Arm, passes: int) -> _Timing:
    start_cpu, start_wall = process_time_ns(), perf_counter_ns()
    result = _replay(workload.sources, workload.queries, arm)
    for _ in range(passes - 1):
        result = _replay(workload.sources, workload.queries, arm)
    wall, cpu = perf_counter_ns() - start_wall, process_time_ns() - start_cpu
    _expect(result == workload.expected[arm], "A timed batch produced a different result.")
    return _Timing(wall / passes, cpu / passes)


def _measure(
    workloads: tuple[_Workload, ...], *, warmups: int, repeats: int, passes: int
) -> dict[str, list[_PairTiming]]:
    samples: dict[str, list[_PairTiming]] = {case.key.case_id: [] for case in workloads}
    positions = {case.key.case_id: index for index, case in enumerate(workloads)}
    for repeat in range(-warmups, repeats):
        rotation = repeat % len(workloads)
        rotated = workloads[rotation:] + workloads[:rotation]
        for case in rotated:
            order = ARMS if (repeat + positions[case.key.case_id]) % 2 == 0 else ARMS[::-1]
            times = {arm: _time_batch(case, arm, passes) for arm in order}
            if repeat >= 0:
                samples[case.key.case_id].append(
                    _PairTiming(order[0], times["pointer"], times["fallback"])
                )
    return samples


def _distribution(samples: list[float]) -> Distribution:
    return {
        "min": round(min(samples), 1),
        "median": round(median(samples), 1),
        "max": round(max(samples), 1),
    }


def _combine_samples(sources: tuple[list[_PairTiming], ...]) -> list[_PairTiming]:
    def total(timings: list[_Timing]) -> _Timing:
        return _Timing(sum(item.wall_ns for item in timings), sum(item.cpu_ns for item in timings))

    return [
        _PairTiming(
            batch[0].first,
            total([sample.pointer for sample in batch]),
            total([sample.fallback for sample in batch]),
        )
        for batch in zip(*sources, strict=True)
    ]


def _summarize(workloads: tuple[_Workload, ...], times: list[_PairTiming]) -> dict[str, object]:
    queries = tuple(query for case in workloads for query in case.queries)
    present = sum(
        proof.span is not None for case in workloads for proof in case.expected["fallback"].proofs
    )
    summary: dict[str, object] = {
        "source_bytes": sum(
            len(source.raw) for case in workloads for source in case.sources.values()
        ),
        "sides": len(queries),
        "present_sides": present,
        "absent_sides": len(queries) - present,
        "hinted_sides": sum(query.hint is not None for query in queries),
    }
    for arm in ARMS:
        counts = [case.expected[arm].counts() for case in workloads]
        arm_summary: dict[str, object] = {
            name: sum(count[name] for count in counts) for name in counts[0]
        }
        if times:
            samples = [sample.pointer if arm == "pointer" else sample.fallback for sample in times]
            arm_summary["wall_ns"] = _distribution([item.wall_ns for item in samples])
            arm_summary["cpu_ns"] = _distribution([item.cpu_ns for item in samples])
        summary[arm] = arm_summary
    if times:
        summary["paired_pointer_minus_fallback_wall_ns"] = _distribution(
            [sample.pointer.wall_ns - sample.fallback.wall_ns for sample in times]
        )
        summary["paired_pointer_minus_fallback_cpu_ns"] = _distribution(
            [sample.pointer.cpu_ns - sample.fallback.cpu_ns for sample in times]
        )
    return summary


def _runtime() -> dict[str, object]:
    affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None
    machine = platform.processor()
    with suppress(OSError):
        cpu_lines = Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
        machine = next(
            (line.partition(":")[2].strip() for line in cpu_lines if line.startswith("model name")),
            machine,
        )
    cpu_max = None
    with suppress(OSError):
        cpu_max = Path("/sys/fs/cgroup/cpu.max").read_text(encoding="utf-8").strip()
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "system": platform.system(),
        "machine": platform.machine(),
        "kernel_release": platform.release(),
        "logical_cpu_count": os.cpu_count(),
        "cpu_model": machine,
        "cpu_affinity": affinity,
        "linux_cgroup_cpu_max": cpu_max,
        "folio": version("folio-inquiry"),
        "uv_lock_sha256": sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "citation_verifier_sha256": sha256(
            Path(__file__).with_name("verify_p3if_citation.py").read_bytes()
        ).hexdigest(),
    }


def _report(
    workloads: tuple[_Workload, ...],
    timings: dict[str, list[_PairTiming]],
    args: argparse.Namespace,
    manifest_digest: str,
) -> dict[str, object]:
    return {
        "schema_version": SCHEMA,
        "manifest_sha256": manifest_digest,
        "public_input_revision": PUBLIC_REVISION,
        "input_suite": MANIFEST_SHA256[manifest_digest],
        "repeats": 0 if args.check else args.repeats,
        "warmups": 0 if args.check else args.warmups,
        "passes_per_batch": 0 if args.check else args.passes_per_batch,
        "timing_unit": "nanoseconds per complete case pass",
        "summary_timing_scope": "sum of case-pass times within each paired round",
        "runtime": _runtime(),
        "summary": _summarize(workloads, _combine_samples(tuple(timings.values()))),
        "cases": [
            {
                "case_id": case.key.case_id,
                "domain": case.key.domain,
                "classification": case.key.expected.classification,
                "source_sha256": {role: source.digest for role, source in case.sources.items()},
                **_summarize((case,), timings[case.key.case_id]),
            }
            for case in workloads
        ],
    }


def _write(path: Path, document: object) -> str:
    payload = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_bytes(payload)
    return sha256(payload).hexdigest()


def main() -> None:
    """Run the matched machine workload and export its auditable measurements."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=BUNDLED, help="Public fixture directory")
    parser.add_argument("--repeats", type=int, default=32, help="Number of measured paired rounds")
    parser.add_argument("--warmups", type=int, default=6, help="Number of unreported paired rounds")
    parser.add_argument(
        "--passes-per-batch", type=int, default=256, help="Case passes per arm sample"
    )
    parser.add_argument("--check", action="store_true", help="Verify correctness without timing")
    parser.add_argument(
        "--raw", type=Path, help="Write exact proof receipts and all timing samples"
    )
    parser.add_argument("--output", type=Path, help="Write the compact benchmark summary")
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0 or args.passes_per_batch < 1:
        parser.error("Repeats and passes must be positive and warmups cannot be negative.")
    if (
        args.raw is not None
        and args.output is not None
        and args.raw.resolve() == args.output.resolve()
    ):
        parser.error("Use distinct paths for the raw receipt and compact summary.")
    manifest_raw = (args.cases / "case-manifest.json").read_bytes()
    manifest_digest = sha256(manifest_raw).hexdigest()
    _expect(
        manifest_digest in MANIFEST_SHA256, "The case manifest is outside the pinned public suite."
    )
    with resolved_temporary_directory("folio-p3if-benchmark-") as temporary:
        workloads = _prepare(args.cases, temporary, manifest_raw)
    timings: dict[str, list[_PairTiming]] = {workload.key.case_id: [] for workload in workloads}
    if not args.check:
        timings = _measure(
            workloads, warmups=args.warmups, repeats=args.repeats, passes=args.passes_per_batch
        )
    report = _report(workloads, timings, args, manifest_digest)
    if args.raw is not None:
        raw = {
            **report,
            "receipts": {
                workload.key.case_id: {
                    "queries": [asdict(query) for query in workload.queries],
                    "pointer": asdict(workload.expected["pointer"]),
                    "fallback": asdict(workload.expected["fallback"]),
                    "paired_samples": [asdict(pair) for pair in timings[workload.key.case_id]],
                }
                for workload in workloads
            },
        }
        report["raw_sha256"] = _write(args.raw, raw)
    if args.output is None:
        _ = sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        _ = _write(args.output, report)


if __name__ == "__main__":
    main()
