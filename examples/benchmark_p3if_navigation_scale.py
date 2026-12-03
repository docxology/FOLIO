# ruff: noqa: INP001
"""Run the same P3IF citation tasks on original and expanded declaration arrays.

The expanded fixtures insert unchanged, uniquely identified synthetic objects at
both stages of each public pair. Every original declaration keeps its exact UTF-8
bytes. The original answer key supplies the quote hashes and the insertion log
translates the old offsets. The independent verifier checks the resulting key
against both reader arms and the original suite remains independently checked.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from benchmark_p3if_navigation import (
    MANIFEST_SHA256,
    PUBLIC_REVISION,
    ROLES,
    _combine_samples,
    _expect,
    _measure,
    _prepare,
    _runtime,
    _summarize,
    _write,
)
from verify_p3if_citation import COLLECTIONS, element_intervals

if TYPE_CHECKING:
    from benchmark_p3if_navigation import _PairTiming, _Workload


SCHEMA = "folio.p3if-navigation-input-scale.v1"
BASE, EXPANDED = 1, 10
ADDED_PER_POSITION = EXPANDED - BASE
ARRAYS = {kind: member for kind, member in COLLECTIONS.items() if kind != "framework"}
type _JSON = dict[str, Any]
type _Intervals = dict[str, list[tuple[int, int]]]


@dataclass(frozen=True, slots=True)
class _Insertion:
    at: int
    text: str


@dataclass(frozen=True, slots=True)
class _ExpandedSource:
    raw: bytes
    insertions: tuple[_Insertion, ...]

    def span(self, original: _JSON) -> _JSON:
        """Translate both half-open intervals while retaining the original quote digest."""
        start, end = original["start_char"], original["end_char"]
        left = sum(len(item.text) for item in self.insertions if item.at <= start)
        right = sum(len(item.text) for item in self.insertions if item.at < end)
        _expect(left == right, "An insertion splits a cited original declaration.")
        pointer = original["pointer"]
        if pointer != "/framework":
            member, _, index = pointer.rpartition("/")
            pointer = f"{member}/{int(index) * EXPANDED + ADDED_PER_POSITION}"
        # Every inserted object and separator is emitted as ASCII.
        start_byte = original["start_byte"] + left
        end_byte = original["end_byte"] + right
        _expect(
            sha256(self.raw[start_byte:end_byte]).hexdigest() == original["quote_sha256"],
            "Original quotation bytes changed during expansion.",
        )
        return {
            **original,
            "pointer": pointer,
            "start_char": start + left,
            "end_char": end + right,
            "start_byte": start_byte,
            "end_byte": end_byte,
            "source_sha256": sha256(self.raw).hexdigest(),
        }


def _identity(case_id: str, kind: str, ordinal: int) -> str:
    return f"folio.navigation-scale.{case_id}.{kind}.{ordinal:04d}"


def _distractor(case_id: str, kind: str, ordinal: int) -> _JSON:
    item = {"id": _identity(case_id, kind, ordinal), "metadata": {"benchmark_padding": ""}}
    if kind == "relationship":
        return {
            **item,
            "property_id": _identity(case_id, "property", 0),
            "process_id": _identity(case_id, "process", 0),
            "perspective_id": _identity(case_id, "perspective", 0),
        }
    return {**item, "name": f"Synthetic {kind} {ordinal:04d}", "domain": "Navigation benchmark"}


def _mean_declaration_bytes(
    texts: tuple[str, str], positions: tuple[_Intervals, _Intervals], kind: str
) -> int:
    lengths = [
        len(text[start:end].encode("utf-8"))
        for text, index in zip(texts, positions, strict=True)
        for start, end in index[kind]
    ]
    return sum(lengths) // len(lengths)


def _distractors(
    case_id: str, texts: tuple[str, str], positions: tuple[_Intervals, _Intervals]
) -> dict[str, tuple[str, ...]]:
    pools = {}
    for kind in ARRAYS:
        target = _mean_declaration_bytes(texts, positions, kind)
        count = ADDED_PER_POSITION * max(len(index[kind]) for index in positions)
        records = []
        for ordinal in range(count):
            item = _distractor(case_id, kind, ordinal)
            minimal = json.dumps(item, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            item["metadata"]["benchmark_padding"] = "x" * max(0, target - len(minimal))
            records.append(
                json.dumps(item, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            )
        pools[kind] = tuple(records)
    return pools


def _expand(text: str, positions: _Intervals, pools: dict[str, tuple[str, ...]]) -> _ExpandedSource:
    inserts = []
    for kind, spans in positions.items():
        _expect(bool(spans), "The public scale suite requires nonempty declaration collections.")
        pool = pools[kind]
        for index, (start, _) in enumerate(spans):
            first = index * ADDED_PER_POSITION
            group = pool[first : first + ADDED_PER_POSITION]
            inserts.append(_Insertion(start, ",".join(group) + ","))
        remaining = pool[len(spans) * ADDED_PER_POSITION :]
        if remaining:
            inserts.append(_Insertion(spans[-1][1], "," + ",".join(remaining)))
    ordered = tuple(sorted(inserts, key=lambda item: item.at))
    chunks = []
    cursor = 0
    for item in ordered:
        chunks.extend((text[cursor : item.at], item.text))
        cursor = item.at
    chunks.append(text[cursor:])
    return _ExpandedSource("".join(chunks).encode("utf-8"), ordered)


def _write_expansion(case_dir: Path, expanded_dir: Path, manifest_raw: bytes) -> bytes:
    manifest = json.loads(manifest_raw)
    expanded_dir.mkdir(parents=True, exist_ok=False)
    for case in manifest["cases"]:
        case_id = case["case_id"]
        raw = tuple((case_dir / case_id / f"{role}.json").read_bytes() for role in ROLES)
        _expect(
            tuple(sha256(data).hexdigest() for data in raw)
            == tuple(case[f"{role}_sha256"] for role in ROLES),
            f"The original {case_id} bytes differ from the public key.",
        )
        before, after = (data.decode("utf-8") for data in raw)
        texts = before, after
        positions = (
            {kind: element_intervals(before, member) for kind, member in ARRAYS.items()},
            {kind: element_intervals(after, member) for kind, member in ARRAYS.items()},
        )
        pools = _distractors(case_id, texts, positions)
        out = expanded_dir / case_id
        out.mkdir()
        for role, text, index in zip(ROLES, texts, positions, strict=True):
            expanded = _expand(text, index, pools)
            _ = (out / f"{role}.json").write_bytes(expanded.raw)
            case[f"{role}_sha256"] = sha256(expanded.raw).hexdigest()
            for citation in case["citations"]:
                if citation[role] is not None:
                    citation[role] = expanded.span(citation[role])
    payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    _ = (expanded_dir / "case-manifest.json").write_bytes(payload)
    return payload


def _check_matched(base: tuple[_Workload, ...], expanded: tuple[_Workload, ...]) -> None:
    for source, scaled in zip(base, expanded, strict=True):
        _expect(source.key.case_id == scaled.key.case_id, "A scaled case has a different ID.")
        for left, right in zip(source.queries, scaled.queries, strict=True):
            _expect(
                (left.role, left.kind, left.identity, left.hint is not None)
                == (right.role, right.kind, right.identity, right.hint is not None),
                "A scaled query or hint availability differs.",
            )
        for left_proof, right_proof in zip(
            source.expected["fallback"].proofs, scaled.expected["fallback"].proofs, strict=True
        ):
            original_quote = left_proof.span.quote_sha256 if left_proof.span else None
            expanded_quote = right_proof.span.quote_sha256 if right_proof.span else None
            _expect(original_quote == expanded_quote, "A scaled quote hash or absence differs.")


def _scale_summary(
    factor: int,
    workloads: tuple[_Workload, ...],
    manifest: bytes,
    timings: dict[str, list[_PairTiming]],
) -> _JSON:
    case_times = [timings[f"{factor}x:{case.key.case_id}"] for case in workloads]
    return {
        "factor": factor,
        "case_manifest_sha256": sha256(manifest).hexdigest(),
        "declarations": sum(
            len(source.by_pointer) for case in workloads for source in case.sources.values()
        ),
        "summary": _summarize(workloads, _combine_samples(tuple(case_times))),
        "cases": [
            {
                "case_id": case.key.case_id,
                "domain": case.key.domain,
                "classification": case.key.expected.classification,
                **_summarize((case,), times),
            }
            for case, times in zip(workloads, case_times, strict=True)
        ],
    }


def _scale_receipts(
    factor: int, workloads: tuple[_Workload, ...], timings: dict[str, list[_PairTiming]]
) -> dict[str, object]:
    return {
        case.key.case_id: {
            "queries": [asdict(query) for query in case.queries],
            "pointer": asdict(case.expected["pointer"]),
            "fallback": asdict(case.expected["fallback"]),
            "paired_samples": [asdict(pair) for pair in timings[f"{factor}x:{case.key.case_id}"]],
        }
        for case in workloads
    }


def main() -> None:
    """Generate, verify, and measure two declaration-array sizes on the same tasks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True, help="Full public fixture directory")
    parser.add_argument(
        "--generated-cases", type=Path, help="New directory to retain expanded inputs"
    )
    parser.add_argument("--check", action="store_true", help="Generate and verify without timing")
    parser.add_argument("--repeats", type=int, default=32)
    parser.add_argument("--warmups", type=int, default=6)
    parser.add_argument("--passes-per-batch", type=int, default=128)
    parser.add_argument("--raw", type=Path, help="Write proof receipts and all paired samples")
    parser.add_argument("--output", type=Path, help="Write the compact scale summary")
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0 or args.passes_per_batch < 1:
        parser.error("Repeats and passes must be positive and warmups cannot be negative.")
    if (
        args.raw is not None
        and args.output is not None
        and args.raw.resolve() == args.output.resolve()
    ):
        parser.error("Use distinct paths for the raw receipt and compact summary.")
    original = (args.cases / "case-manifest.json").read_bytes()
    _expect(
        MANIFEST_SHA256.get(sha256(original).hexdigest()) == "full",
        "Use the complete pinned public case directory for the input-scale benchmark.",
    )
    with TemporaryDirectory(prefix="folio-p3if-scale-") as temporary:
        scratch = Path(temporary)
        derived = args.generated_cases or (scratch / "expanded")
        scaled_manifest = _write_expansion(args.cases, derived, original)
        base = _prepare(args.cases, scratch / "baseline-workspaces", original)
        expanded = _prepare(derived, scratch / "expanded-workspaces", scaled_manifest)
    _check_matched(base, expanded)
    cases = tuple(
        replace(case, key=case.key.model_copy(update={"case_id": f"{factor}x:{case.key.case_id}"}))
        for left, right in zip(base, expanded, strict=True)
        for factor, case in ((BASE, left), (EXPANDED, right))
    )
    timings: dict[str, list[_PairTiming]] = {case.key.case_id: [] for case in cases}
    if not args.check:
        timings = _measure(
            cases, warmups=args.warmups, repeats=args.repeats, passes=args.passes_per_batch
        )
    small = _scale_summary(BASE, base, original, timings)
    large = _scale_summary(EXPANDED, expanded, scaled_manifest, timings)
    report = {
        "schema_version": SCHEMA,
        "public_input_revision": PUBLIC_REVISION,
        "source_case_count": len(base),
        "repeats": 0 if args.check else args.repeats,
        "warmups": 0 if args.check else args.warmups,
        "passes_per_batch": 0 if args.check else args.passes_per_batch,
        "timing_unit": "nanoseconds per complete case pass",
        "summary_timing_scope": "sum of case-pass times within each paired round",
        "scope": "same public pairs and query IDs, with deterministic unchanged distractors",
        "runtime": {
            **_runtime(),
            "scale_runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "ratios": {
            "declarations": large["declarations"] / small["declarations"],
            "source_bytes": large["summary"]["source_bytes"] / small["summary"]["source_bytes"],
        },
        "scales": [small, large],
    }
    if args.raw is not None:
        raw = {
            **report,
            "expanded_manifest": json.loads(scaled_manifest),
            "receipts": {
                "1x": _scale_receipts(BASE, base, timings),
                "10x": _scale_receipts(EXPANDED, expanded, timings),
            },
        }
        report["raw_sha256"] = _write(args.raw, raw)
    if args.output is None:
        _ = sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        _ = _write(args.output, report)


if __name__ == "__main__":
    main()
