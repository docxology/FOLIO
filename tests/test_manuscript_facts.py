"""Numbers printed in the manuscript are recomputed where the repository holds their source."""

import re
import subprocess
import sys
import tomllib
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from typing import ClassVar

import pytest
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from folio.record_types import MODELS

_ROOT = Path(__file__).resolve().parents[1]
_DOCS = _ROOT / "docs"
_DATA = _DOCS / "benchmark-data"


class _SeriesKey(BaseModel):
    workload: str
    cache_state: str
    documents: int | None
    source_format: str | None
    outcome_sha256: str

    @property
    def key(self) -> str:
        if self.documents is not None:
            return f"bench.folio.{self.documents}.{self.workload}.{self.cache_state}"
        if self.source_format is not None:
            return f"bench.folio.ingest.{self.source_format.lstrip('.')}"
        return f"bench.folio.{self.workload.removesuffix('_inquiry')}"


class _FolioMeasurement(_SeriesKey):
    samples: int
    min_ns: int
    median_ns: float
    p90_ns: int
    max_ns: int
    max_search_pages: int | None = None


class _FolioSamples(_SeriesKey):
    durations_ns: tuple[int, ...]
    search_pages: tuple[int, ...] = ()


class _Corpus(BaseModel):
    documents: int
    selected_anchors: int


class _FolioProtocol(BaseModel):
    samples_per_series: int


class _FolioBenchmark(BaseModel):
    protocol: _FolioProtocol
    corpora: tuple[_Corpus, ...]
    measurements: tuple[_FolioMeasurement, ...]
    raw_samples: tuple[_FolioSamples, ...] = ()


class _ReplayTiming(BaseModel):
    samples_ns: tuple[int, ...]
    median_ns: float
    p90_ns: int


class _ReplayCounts(BaseModel):
    events: int
    citation_sides: int
    present_sides: int
    absent_sides: int


class _ReplayCase(_ReplayCounts):
    case_id: str
    phases: dict[str, _ReplayTiming]


class _ReplayProtocol(BaseModel):
    samples_per_case: int


class _ReplayBenchmark(BaseModel):
    fixture_manifest_sha256: str
    protocol: _ReplayProtocol
    cases: tuple[_ReplayCase, ...]
    totals: _ReplayCounts


class _Median(BaseModel):
    median: float


class _NavWork(BaseModel):
    declarations_examined: int
    stable_id_finds: int
    pointer_lookups: int


class _NavPath(_NavWork):
    correct_sides: int
    reader_operations: int
    wall_ns: _Median


class _NavSummary(BaseModel):
    sides: int
    present_sides: int
    absent_sides: int
    pointer: _NavPath
    fallback: _NavPath
    paired_pointer_minus_fallback_wall_ns: _Median


class _NavCase(_NavSummary):
    case_id: str


class _NavBenchmark(BaseModel):
    raw_sha256: str
    repeats: int
    passes_per_batch: int
    cases: tuple[_NavCase, ...]
    summary: _NavSummary


class _NavScalePoint(BaseModel):
    factor: int
    declarations: int
    cases: tuple[_NavCase, ...]
    summary: _NavSummary


class _NavScaleBenchmark(BaseModel):
    raw_sha256: str
    repeats: int
    scales: tuple[_NavScalePoint, ...]


class _NavProofs(_NavWork):
    proofs: tuple[dict[str, JsonValue], ...]


class _NavTime(BaseModel):
    wall_ns: float


class _NavPair(BaseModel):
    first: str
    pointer: _NavTime
    fallback: _NavTime


class _NavObservation(BaseModel):
    pointer: _NavProofs
    fallback: _NavProofs
    paired_samples: tuple[_NavPair, ...]


class _NavSamples(BaseModel):
    receipts: dict[str, _NavObservation]


def _bench_values() -> dict[str, str]:
    folio = _FolioBenchmark.model_validate_json((_DATA / "folio.json").read_bytes())
    small, medium, large = folio.corpora
    values = {
        "bench.folio.small": str(small.documents),
        "bench.folio.medium": str(medium.documents),
        "bench.folio.large": str(large.documents),
        "bench.folio.scope": str(large.selected_anchors),
        "bench.folio.samples": str(folio.protocol.samples_per_series),
    }
    for entry in folio.measurements:
        values[entry.key] = f"{entry.median_ns / 1e6:,.2f} / {entry.p90_ns / 1e6:,.2f}"
        if entry.workload == "live_search_hit" and entry.documents == large.documents:
            if entry.cache_state == "cold":
                values["bench.folio.large.hit_cold_s"] = f"{entry.median_ns / 1e9:.2f}"
            if entry.cache_state == "warm":
                values["bench.folio.large.hit_warm_ms"] = f"{entry.median_ns / 1e6:.2f}"
            assert entry.max_search_pages is not None
            values[f"bench.folio.large.hit_{entry.cache_state}_pages"] = str(entry.max_search_pages)

    replay = _ReplayBenchmark.model_validate_json((_DATA / "p3if-replay.json").read_bytes())
    values.update(
        {
            "bench.replay.events": str(replay.totals.events),
            "bench.replay.citation_sides": str(replay.totals.citation_sides),
            "bench.replay.present_sides": str(replay.totals.present_sides),
            "bench.replay.absent_sides": str(replay.totals.absent_sides),
            "bench.replay.samples": str(replay.protocol.samples_per_case),
            "bench.replay.workspaces": f"{len(replay.cases) * replay.protocol.samples_per_case:,}",
            "bench.replay.checks": (
                f"{replay.totals.citation_sides * replay.protocol.samples_per_case:,}"
            ),
        }
    )
    for case in replay.cases:
        for phase, timing in case.phases.items():
            values[f"bench.replay.{case.case_id.lower()}.{phase}"] = f"{timing.median_ns / 1e6:.2f}"

    nav = _NavBenchmark.model_validate_json((_DATA / "p3if-navigation.json").read_bytes())
    summary = nav.summary
    wall_saving_us = -summary.paired_pointer_minus_fallback_wall_ns.median / 1e3
    values.update(
        {
            "bench.nav.cases": str(len(nav.cases)),
            "bench.nav.sides": str(summary.sides),
            "bench.nav.present": str(summary.present_sides),
            "bench.nav.absent": str(summary.absent_sides),
            "bench.nav.lookups": str(summary.pointer.pointer_lookups),
            "bench.nav.saved": str(
                summary.fallback.stable_id_finds - summary.pointer.stable_id_finds
            ),
            "bench.nav.paired_wall": f"{wall_saving_us:.1f}",
            "bench.nav.samples": str(nav.repeats),
            "bench.nav.passes": str(nav.passes_per_batch),
            "bench.nav.case_rounds": f"{len(nav.cases) * nav.repeats:,}",
        }
    )
    for name, path in (("pointer", summary.pointer), ("fallback", summary.fallback)):
        values[f"bench.nav.{name}.operations"] = str(path.reader_operations)
        values[f"bench.nav.{name}.examined"] = str(path.declarations_examined)
        values[f"bench.nav.{name}.wall"] = f"{path.wall_ns.median / 1e3:.1f}"

    scale = _NavScaleBenchmark.model_validate_json(
        (_DATA / "p3if-navigation-scale.json").read_bytes()
    )
    small_arrays, _ = scale.scales
    values["bench.scale.sides"] = str(small_arrays.summary.sides)
    values["bench.scale.repeats"] = str(scale.repeats)
    for point in scale.scales:
        prefix = f"bench.scale.{point.factor}"
        values[f"{prefix}.declarations"] = f"{point.declarations:,}"
        for name, path in (
            ("pointer", point.summary.pointer),
            ("fallback", point.summary.fallback),
        ):
            values[f"{prefix}.{name}.examined"] = f"{path.declarations_examined:,}"
            values[f"{prefix}.{name}.wall"] = f"{path.wall_ns.median / 1e3:,.1f}"
    return values


def test_workspace_benchmark_receipts_match_all_timing_summaries_and_paired_outputs() -> None:
    summary = _FolioBenchmark.model_validate_json((_DATA / "folio.json").read_bytes())
    raw = _FolioBenchmark.model_validate_json((_DATA / "folio-samples.json").read_bytes())
    assert raw.measurements == summary.measurements
    by_key = {entry.key: entry for entry in raw.raw_samples}
    assert set(by_key) == {entry.key for entry in summary.measurements}
    for entry in summary.measurements:
        samples = by_key[entry.key]
        ordered = sorted(samples.durations_ns)
        assert len(ordered) == entry.samples == summary.protocol.samples_per_series
        assert (
            ordered[0],
            median(ordered),
            ordered[ceil(0.9 * len(ordered)) - 1],
            ordered[-1],
        ) == (
            entry.min_ns,
            entry.median_ns,
            entry.p90_ns,
            entry.max_ns,
        )
        assert samples.outcome_sha256 == entry.outcome_sha256
        assert entry.max_search_pages == max(samples.search_pages, default=None)
        if samples.search_pages:
            assert len(samples.search_pages) == entry.samples
            assert all(page_count > 0 for page_count in samples.search_pages)
        if entry.cache_state == "cold":
            warm_key = entry.key.removesuffix(".cold") + ".warm"
            assert by_key[warm_key].outcome_sha256 == entry.outcome_sha256


def _assert_navigation_samples(
    cases: tuple[_NavCase, ...],
    totals: _NavSummary,
    repeats: int,
    observations: dict[str, _NavObservation],
) -> None:
    assert set(observations) == {case.case_id for case in cases}
    suite_pointer = [0.0] * repeats
    suite_fallback = [0.0] * repeats
    for case in cases:
        receipt = observations[case.case_id]
        assert receipt.pointer.proofs == receipt.fallback.proofs
        assert len(receipt.pointer.proofs) == case.sides == case.pointer.correct_sides
        assert sum(proof["span"] is None for proof in receipt.pointer.proofs) == case.absent_sides
        if case.case_id in {"A01", "A09"}:
            assert receipt.pointer == receipt.fallback
        for receipt_path, case_path in (
            (receipt.pointer, case.pointer),
            (receipt.fallback, case.fallback),
        ):
            assert receipt_path.stable_id_finds + receipt_path.pointer_lookups == (
                case_path.reader_operations
            )
            assert receipt_path.declarations_examined == case_path.declarations_examined
            assert receipt_path.stable_id_finds == case_path.stable_id_finds
            assert receipt_path.pointer_lookups == case_path.pointer_lookups
        samples = receipt.paired_samples
        assert len(samples) == repeats
        assert sum(pair.first == "pointer" for pair in samples) == repeats // 2
        differences = [pair.pointer.wall_ns - pair.fallback.wall_ns for pair in samples]
        assert round(median(differences), 1) == case.paired_pointer_minus_fallback_wall_ns.median
        for index, pair in enumerate(samples):
            suite_pointer[index] += pair.pointer.wall_ns
            suite_fallback[index] += pair.fallback.wall_ns
    for path_name, samples in (("pointer", suite_pointer), ("fallback", suite_fallback)):
        pooled = totals.pointer if path_name == "pointer" else totals.fallback
        paths = [case.pointer if path_name == "pointer" else case.fallback for case in cases]
        assert pooled.reader_operations == sum(path.reader_operations for path in paths)
        assert pooled.declarations_examined == sum(path.declarations_examined for path in paths)
        assert pooled.stable_id_finds == sum(path.stable_id_finds for path in paths)
        assert pooled.pointer_lookups == sum(path.pointer_lookups for path in paths)
        assert pooled.correct_sides == sum(path.correct_sides for path in paths) == totals.sides
        assert pooled.wall_ns.median == round(median(samples), 1)
    paired = [
        pointer - fallback for pointer, fallback in zip(suite_pointer, suite_fallback, strict=True)
    ]
    assert round(median(paired), 1) == totals.paired_pointer_minus_fallback_wall_ns.median


def test_navigation_benchmark_recomputes_paired_work_and_wall_times() -> None:
    summary = _NavBenchmark.model_validate_json((_DATA / "p3if-navigation.json").read_bytes())
    raw = (_DATA / "p3if-navigation-samples.json").read_bytes()
    assert sha256(raw).hexdigest() == summary.raw_sha256
    observations = _NavSamples.model_validate_json(raw).receipts
    _assert_navigation_samples(summary.cases, summary.summary, summary.repeats, observations)


class _NavScaleSamples(BaseModel):
    receipts: dict[str, dict[str, _NavObservation]]


def _quote_hashes(observation: _NavObservation) -> tuple[JsonValue, ...]:
    spans = (proof["span"] for proof in observation.pointer.proofs)
    return tuple(span["quote_sha256"] if isinstance(span, dict) else None for span in spans)


def test_navigation_scale_preserves_queries_and_matches_the_measured_samples() -> None:
    report = _NavScaleBenchmark.model_validate_json(
        (_DATA / "p3if-navigation-scale.json").read_bytes()
    )
    raw = (_DATA / "p3if-navigation-scale-samples.json").read_bytes()
    assert sha256(raw).hexdigest() == report.raw_sha256
    baseline, expanded = report.scales
    assert (baseline.factor, expanded.factor) == (1, 10)
    assert expanded.declarations / baseline.declarations == pytest.approx(expanded.factor, rel=0.01)
    observations = _NavScaleSamples.model_validate_json(raw).receipts
    for point in report.scales:
        _assert_navigation_samples(
            point.cases, point.summary, report.repeats, observations[f"{point.factor}x"]
        )
    assert set(observations["1x"]) == set(observations["10x"])
    for identity, before in observations["1x"].items():
        after = observations["10x"][identity]
        before_ids = tuple(
            (proof["kind"], proof["declaration_id"]) for proof in before.pointer.proofs
        )
        after_ids = tuple(
            (proof["kind"], proof["declaration_id"]) for proof in after.pointer.proofs
        )
        assert before_ids == after_ids
        assert _quote_hashes(before) == _quote_hashes(after)


def test_replay_benchmark_matches_reference_counts_and_raw_timing_samples() -> None:
    report = _ReplayBenchmark.model_validate_json((_DATA / "p3if-replay.json").read_bytes())
    reference = (_ROOT / "tests/fixtures/p3if-public/case-manifest.json").read_bytes()
    assert sha256(reference).hexdigest() == report.fixture_manifest_sha256
    reference_by_id = {
        case.case_id: case for case in _Manifest.model_validate_json(reference).cases
    }
    assert {case.case_id for case in report.cases} == set(reference_by_id)
    for case in report.cases:
        expected = reference_by_id[case.case_id]
        sides = _sides(expected)
        assert case.events == len(expected.expected.events)
        assert case.citation_sides == len(sides)
        assert case.present_sides == sum(side is not None for side in sides)
        assert case.absent_sides == sum(side is None for side in sides)
        assert ("retain_changes" in case.phases) == (case.events > 0)
        for timing in case.phases.values():
            ordered = sorted(timing.samples_ns)
            assert len(ordered) == report.protocol.samples_per_case
            assert median(ordered) == timing.median_ns
            assert ordered[ceil(0.9 * len(ordered)) - 1] == timing.p90_ns
    assert report.totals.events == sum(case.events for case in report.cases)
    assert report.totals.citation_sides == sum(case.citation_sides for case in report.cases)
    assert report.totals.present_sides == sum(case.present_sides for case in report.cases)
    assert report.totals.absent_sides == sum(case.absent_sides for case in report.cases)


class _Fact(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    value: str
    kind: str
    source: str


class _Ledger(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    schema_name: str = Field(alias="schema")
    note: str
    facts: dict[str, _Fact]


class _Span(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    start_char: int
    end_char: int
    start_byte: int
    end_byte: int
    pointer: str


class _Citation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    id: str
    before: _Span | None
    after: _Span | None


class _Expected(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    events: tuple[dict[str, JsonValue], ...]


class _PublicCase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    case_id: str
    citations: tuple[_Citation, ...]
    expected: _Expected


class _Manifest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    cases: tuple[_PublicCase, ...]


def _constant(path: Path, name: str) -> str:
    """Read one module-level string constant without importing the module."""
    pattern = rf'^{name}(?:: [\w\[\]]+)? = "([^"]+)"$'
    match = re.search(pattern, path.read_text("utf-8"), re.MULTILINE)
    assert match is not None, name
    return match.group(1)


class _Project(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    version: str
    dependencies: tuple[str, ...]


class _PyProject(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)
    project: _Project


def _sides(case: _PublicCase) -> tuple[_Span | None, ...]:
    return tuple(side for row in case.citations for side in (row.before, row.after))


def _fixture_row(case: _PublicCase, label: str) -> str:
    sides = _sides(case)
    counts = (
        len(case.expected.events),
        sum(side is not None for side in sides),
        sum(side is None for side in sides),
    )
    return f"| {case.case_id}, {label} | " + " | ".join(map(str, counts)) + " |"


def _interval(start: int, end: int) -> str:
    return f"`[{start}, {end})`"


def _repository_phrases() -> tuple[str, ...]:
    project = _PyProject.model_validate(
        tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    ).project
    (pdf_pin,) = (item for item in project.dependencies if item.startswith("pypdf=="))
    manifest = _Manifest.model_validate_json(
        (_ROOT / "tests/fixtures/p3if-public/case-manifest.json").read_bytes()
    )
    cases = {case.case_id: case for case in manifest.cases}
    (rewire,) = (row for row in cases["A04"].citations if row.id.startswith("9facc6b7"))
    before, after = rewire.before, rewire.after
    assert before is not None
    assert after is not None
    first, second = (_ROOT / "examples/worked-inquiry.txt").read_text("utf-8").splitlines()
    follow_up = len(first) + 1
    vendored = _constant(_ROOT / "tests/test_p3if_public_parity.py", "_PUBLIC_REVISION")
    template = _constant(_DOCS / "build_pdfs.py", "TEMPLATE_COMMIT")
    before_chars = _interval(before.start_char, before.end_char)
    before_bytes = _interval(before.start_byte, before.end_byte)
    after_chars = _interval(after.start_char, after.end_char)
    after_bytes = _interval(after.start_byte, after.end_byte)
    return (
        f"registry of {len(MODELS)} record kinds",
        f"software version {project.version}",
        f"pins pypdf {pdf_pin.removeprefix('pypdf==')}",
        f"Template renderer `{template}`",
        f"vendored P3IF interface `{vendored}`",
        f"codepoints {before_chars} and UTF-8 bytes {before_bytes}",
        f"codepoints {after_chars} and bytes {after_bytes}",
        f"`{before.pointer}` | `{after.pointer}`",
        f"q1 {_interval(0, len(first))} and q2 {_interval(follow_up, follow_up + len(second))}",
        _fixture_row(cases["A01"], "identical bytes"),
        _fixture_row(cases["A04"], "declared change"),
        _fixture_row(cases["A09"], "encoding only"),
    )


def test_every_fact_the_repository_can_recompute_is_printed_as_computed() -> None:
    # Given values held by the registry, the lock inputs, the fixtures and the build driver
    edition = "\n".join(
        (_DOCS / name).read_text(encoding="utf-8")
        for name in ("manuscript.md", "reproducibility.md")
    )
    # Then the edition prints each one exactly as recomputed
    missing = [phrase for phrase in _repository_phrases() if phrase not in edition]
    assert not missing, missing


def _computed_values() -> dict[str, str]:
    """Recompute every ledger value whose source is a file in this repository."""
    project = _PyProject.model_validate(
        tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    ).project
    (pdf_pin,) = (item for item in project.dependencies if item.startswith("pypdf=="))
    manifest = _Manifest.model_validate_json(
        (_ROOT / "tests/fixtures/p3if-public/case-manifest.json").read_bytes()
    )
    first, second = (_ROOT / "examples/worked-inquiry.txt").read_text("utf-8").splitlines()
    values = {
        "registry.kinds": str(len(MODELS)),
        "software.version": project.version,
        "pdf.pin": pdf_pin.removeprefix("pypdf=="),
        "span.q1_start": "0",
        "span.q1_end": str(len(first)),
        "span.q2_start": str(len(first) + 1),
        "span.q2_end": str(len(first) + 1 + len(second)),
    }
    for case in manifest.cases:
        sides = _sides(case)
        prefix = f"fix.{case.case_id.lower()}"
        values[f"{prefix}.events"] = str(len(case.expected.events))
        values[f"{prefix}.present"] = str(sum(side is not None for side in sides))
        values[f"{prefix}.absent"] = str(sum(side is None for side in sides))
    return {**values, **_bench_values()}


def _ledger() -> _Ledger:
    return _Ledger.model_validate_json((_DOCS / "manuscript-facts.json").read_bytes())


def test_every_computed_ledger_value_is_recomputed_from_the_repository() -> None:
    # Given the ledger facts whose kind promises a recomputation
    declared = {
        identity: fact.value
        for identity, fact in _ledger().facts.items()
        if fact.kind == "computed"
    }
    # Then the recomputed set is exactly the declared set, value for value
    assert _computed_values() == declared


def _hydrate(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, str(_DOCS / "hydrate_manuscript.py"), *arguments],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )


def test_the_committed_manuscript_is_a_faithful_generation_with_no_typed_number() -> None:
    # When the generator checks the committed source, ledger and manuscript
    completed = _hydrate("--check")
    # Then
    assert completed.returncode == 0, completed.stderr


def test_runnable_procedures_appear_in_the_supplement() -> None:
    article = (_DOCS / "manuscript.md").read_text(encoding="utf-8")
    reproduction = (_DOCS / "reproducibility.md").read_text(encoding="utf-8")
    assert not any(line.startswith("```") for line in article.splitlines())
    assert "```sh\n" in reproduction


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        ("Both conditions scored 77 sides.", "line"),
        ("A reader ran {{abl.unknown}} tasks.", "no ledger entry"),
    ],
)
def test_a_typed_number_or_an_unknown_token_fails_the_check(
    tmp_path: Path, edit: str, message: str
) -> None:
    # Given a copy of the source with one extra sentence
    source = tmp_path / "manuscript.src.md"
    text = (_DOCS / "manuscript.src.md").read_text(encoding="utf-8")
    _ = source.write_text(text.replace("## Abstract\n", f"## Abstract\n\n{edit}\n", 1))
    # When
    completed = _hydrate(
        "--check",
        "--source",
        str(source),
        "--output",
        str(_DOCS / "manuscript.md"),
        "--ledger",
        str(_DOCS / "manuscript-facts.json"),
    )
    # Then the gate names the problem
    assert completed.returncode == 1
    assert message in completed.stderr
