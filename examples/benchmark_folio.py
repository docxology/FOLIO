# ruff: noqa: INP001
"""Measure verified FOLIO operations on deterministic synthetic workspaces."""

from __future__ import annotations

import argparse
import json
import os
import platform
import pyexpat
import subprocess
import sys
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import TYPE_CHECKING, Final
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from worked_inquiry import run as run_worked_inquiry

from folio.assessment import Assessment, Observation, Run
from folio.contracts import record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.live_evidence import LiveProvenance, workspace_provenance
from folio.live_search import LiveSearchPage, workspace_search
from folio.ontology import Frame
from folio.records import put_records, verify_workspace
from folio.source import ingest_structured, make_anchor
from folio.storage import Store
from folio.viewer import build_offline_viewer
from folio.workspace_cache import clear_caches

if TYPE_CHECKING:
    from collections.abc import Callable

    from folio.extraction_models import StructuredIngestReceipt
    from folio.inquiry_report_models import InquiryInspection
    from folio.source_parsers import SourceFormat
    from folio.viewer_models import ViewerReceipt

ROOT: Final = Path(__file__).resolve().parents[1]
FORMATS: Final[tuple[SourceFormat, ...]] = (".txt", ".md", ".docx", ".pdf")
SIZES: Final = (80, 240, 480)
SAMPLES: Final = 12
MAX_SIZE: Final = 480
WORKED_INQUIRY_ANCHORS: Final = 2
HIT: Final = "FOLIO benchmark witness"
MISS: Final = "a phrase omitted from the synthetic workspaces"
AUTHORED: Final = datetime(2026, 11, 6, tzinfo=UTC)

_CONTENT_TYPES = b"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/word/document.xml"
ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_RELATIONSHIPS = b"""<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1"
Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
Target="word/document.xml"/>
</Relationships>"""


def _require(condition: bool, problem: str) -> None:
    if not condition:
        raise RuntimeError(problem)


def _fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _docx(lines: tuple[str, ...]) -> bytes:
    paragraphs = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>" for line in lines)
    document = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )
    with BytesIO() as buffer:
        with ZipFile(buffer, "w") as archive:
            for name, body in (
                ("[Content_Types].xml", _CONTENT_TYPES),
                ("_rels/.rels", _RELATIONSHIPS),
                ("word/document.xml", document.encode()),
            ):
                archive.writestr(ZipInfo(name), body)
        return buffer.getvalue()


def _pdf(lines: tuple[str, ...]) -> bytes:
    with closing(PdfWriter()) as writer, BytesIO() as buffer:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(
            b"\n".join(
                f"BT /F1 10 Tf 36 {750 - index * 16} Td ({line}) Tj ET".encode("ascii")
                for index, line in enumerate(lines)
            )
        )
        page.replace_contents(stream)
        _ = writer.write(buffer)
        return buffer.getvalue()


@dataclass(frozen=True, slots=True)
class _Fixture:
    path: Path
    format: SourceFormat
    exact_text: str
    source_sha256: str
    source_bytes: int


def _fixture(root: Path, index: int) -> _Fixture:
    source_format = FORMATS[index % len(FORMATS)]
    heading = f"Synthetic performance source {index + 1:04d}"
    marker = HIT if index < len(FORMATS) else "Unrelated synthetic wording"
    lines = (
        f"# {heading}" if source_format == ".md" else heading,
        marker,
        *tuple(
            f"Passage {line:02d} retains a literal quotation in source {index + 1:04d}."
            for line in range(1, 17)
        ),
    )
    if source_format != ".pdf":
        lines = (*lines, "Unicode checks preserve e\u0301 and 🧪 without normalization.")
    exact = "\n".join(lines)
    if source_format == ".pdf":
        data = _pdf(lines)
    elif source_format == ".docx":
        data = _docx(lines)
    else:
        if source_format == ".txt":
            exact = exact.replace("\n", "\r\n")
        data = exact.encode()
    path = root / f"source-{index + 1:04d}{source_format}"
    _ = path.write_bytes(data)
    return _Fixture(path, source_format, exact, sha256(data).hexdigest(), len(data))


@dataclass(frozen=True, slots=True)
class _Scope:
    store: Store
    documents: int
    hits: tuple[tuple[str, int, int], ...]
    pdf_anchor: str
    pdf_span: tuple[int, int]
    inquiry: str
    cells: int
    codepoints: int


def _scope(workspace: Path, fixtures: tuple[_Fixture, ...]) -> _Scope:
    store = Store(workspace)
    hits = []
    anchors = []
    codepoints = 0
    for fixture in fixtures:
        receipt = ingest_structured(fixture.path, store)
        _check_ingest(store, fixture, receipt)
        codepoints += len(fixture.exact_text)
        if HIT not in fixture.exact_text:
            continue
        start = fixture.exact_text.index(HIT)
        end = start + len(HIT)
        hits.append((receipt.document_id, start, end))
        anchor, record = make_anchor(store, receipt.document_id, start, end)
        _require(record.exact == HIT, "Prepared anchor differs from the synthetic hit")
        anchors.append(anchor)
    frame = Frame.model_validate_json((ROOT / "examples" / "trial-frame.json").read_bytes())
    frame_id = store.put_record(frame)
    inquiry_id, _ = create_inquiry(
        store,
        InquirySpec(
            key="performance-scope",
            version=1,
            name="Synthetic performance scope",
            question="What does each retained synthetic source contain?",
            definition="One selected quotation from each supported source format.",
            scope=frame.scope,
            document_ids=tuple(identity for identity, _, _ in hits),
            anchor_ids=tuple(anchors),
            frame_ids=(frame_id,),
            rationale="Hold selected inquiry size constant while unrelated sources grow.",
        ),
    )
    run = Run(
        created_at=AUTHORED,
        assessor="Synthetic benchmark",
        adapter="manual",
        adapter_version="1",
        input_ids=(anchors[0], frame_id),
    )
    assessment = Assessment(
        anchor_id=anchors[0],
        frame_id=frame_id,
        run_id=record_id(run),
        rubric_version=frame.rubric_version,
        applicability="applicable",
        observations=(Observation(position_key=frame.positions[0].key, state="observed"),),
    )
    _ = put_records((run, assessment), store)
    pdf_index = FORMATS.index(".pdf")
    _, start, end = hits[pdf_index]
    return _Scope(
        store,
        len(fixtures),
        tuple(sorted(hits)),
        anchors[pdf_index],
        (start, end),
        inquiry_id,
        len(anchors) * len(frame.positions),
        codepoints,
    )


def _check_ingest(store: Store, fixture: _Fixture, result: StructuredIngestReceipt) -> str:
    _require(result.document.source_sha256 == fixture.source_sha256, "Ingested source hash differs")
    data = store.read_blob(result.document.text_sha256, area="texts")
    _require(data == fixture.exact_text.encode(), f"Unexpected extraction for {fixture.path.name}")
    _require(all(region.available for region in result.structure.regions), "Incomplete extraction")
    return _fingerprint(result.model_dump(mode="json"))


def _search_pages(store: Store, query: str) -> tuple[LiveSearchPage, ...]:
    """Follow production deadline continuations for one complete search traversal."""
    pages: list[LiveSearchPage] = []
    offset = 0
    while True:
        page = workspace_search(store, query, document_offset=offset)
        pages.append(page)
        following = page.next_document_offset
        if following is None:
            return tuple(pages)
        _require(
            page.stop_reason == "replay_deadline"
            and page.verified_documents > 0
            and following == offset + page.verified_documents,
            "Search continuation did not identify the next unverified document",
        )
        offset = following


def _check_search(scope: _Scope, query: str, pages: tuple[LiveSearchPage, ...]) -> str:
    workspace = pages[0].workspace_sha256
    verified = 0
    codepoints = 0
    for page in pages:
        _require(
            page.document_offset == verified
            and page.workspace_sha256 == workspace
            and page.query == query
            and page.total_documents == scope.documents
            and page.checked_documents == page.verified_documents
            and not page.unavailable_documents
            and not page.documents_with_unavailable_regions,
            "A search page skipped source coverage or changed the workspace",
        )
        verified += page.verified_documents
        codepoints += page.searched_codepoints
    _require(
        pages[-1].stop_reason == "end"
        and verified == scope.documents
        and codepoints == scope.codepoints,
        f"Search did not exhaust the {scope.documents}-document scope for {query!r}",
    )
    hits = tuple(hit for page in pages for hit in page.hits)
    actual = tuple(sorted((hit.document_id, hit.start, hit.end) for hit in hits))
    _require(actual == (scope.hits if query == HIT else ()), "Unexpected literal search ranges")
    _require(all(hit.exact == query for hit in hits), "A search hit is not exact")
    return _fingerprint(
        (workspace, query, verified, codepoints, [hit.model_dump() for hit in hits])
    )


def _check_replay(scope: _Scope, result: LiveProvenance) -> str:
    excerpt = result.excerpt
    _require(
        result.source_status == "verified"
        and result.record_id == scope.pdf_anchor
        and excerpt is not None
        and excerpt.anchor_id == scope.pdf_anchor
        and (excerpt.start, excerpt.end) == scope.pdf_span
        and excerpt.exact == HIT
        and excerpt.locators == ("pdf/page/1",),
        "Live PDF citation replay disagrees with the retained quotation",
    )
    return _fingerprint(result.model_dump(mode="json"))


def _check_inquiry(scope: _Scope, result: InquiryInspection) -> str:
    _require(
        result.inquiry_id == scope.inquiry
        and len(result.cells) == scope.cells
        and all(document.available for document in result.documents)
        and all(anchor.available for anchor in result.anchors)
        and sum(cell.status == "observed" for cell in result.cells) == 1
        and result.report.current_assessments == 1,
        "Scoped inspection returned unexpected source or judgment coverage",
    )
    return _fingerprint(result.model_dump(mode="json"))


def _check_workspace(failures: tuple[str, ...]) -> str:
    _require(not failures, "Workspace verification returned failures")
    return _fingerprint({"workspace_verified": True})


def _check_viewer(scope: _Scope, result: ViewerReceipt) -> str:
    data = result.destination.read_bytes()
    _require(
        result.inquiry_id == scope.inquiry
        and result.document_count == result.passage_count == len(FORMATS)
        and result.cell_count == scope.cells
        and result.bytes_written == len(data)
        and result.sha256 == sha256(data).hexdigest()
        and HIT.encode() in data,
        "Offline viewer receipt disagrees with the exported source and inquiry",
    )
    return result.sha256


def _check_worked(result: dict) -> str:
    statuses = [stage["review"] for stage in result["assessments"]]
    _require(
        result["workspace_verified"]
        and statuses == ["unreviewed", "changes_requested", "unreviewed", "approved"]
        and result["final_citations"][0]["anchor_id"] == result["anchors"][1]["anchor_id"]
        and len(result["scope_reports_after_approval"])
        == len(result["anchors"])
        == WORKED_INQUIRY_ANCHORS,
        "Worked inquiry changed its verified review or citation outcome",
    )
    # Creation times and their content-addressed record IDs naturally vary between runs.
    return _fingerprint(
        (statuses, result["anchors"], result["source_sha256"], result["approved_wording"])
    )


@dataclass(slots=True)
class _Series:
    workload: str
    cache_state: str
    documents: int | None = None
    source_format: SourceFormat | None = None
    durations_ns: list[int] = field(default_factory=list)
    search_pages: list[int] = field(default_factory=list)
    outcome_sha256: str | None = None

    def add[T](self, operation: Callable[[], T], verify: Callable[[T], str]) -> None:
        """Time only the target call and check its result before recording the sample."""
        before = perf_counter_ns()
        result = operation()
        elapsed = perf_counter_ns() - before
        outcome = verify(result)
        if self.outcome_sha256 is not None:
            _require(self.outcome_sha256 == outcome, f"Inconsistent outcome in {self.workload}")
        self.outcome_sha256 = outcome
        self.durations_ns.append(elapsed)
        if isinstance(result, tuple) and result and isinstance(result[0], LiveSearchPage):
            self.search_pages.append(len(result))

    def summary(self) -> dict:
        """Publish median and nearest-rank p90 with observed extrema."""
        ordered = sorted(self.durations_ns)
        return {
            "workload": self.workload,
            "cache_state": self.cache_state,
            "documents": self.documents,
            "source_format": self.source_format,
            "samples": len(ordered),
            "min_ns": ordered[0],
            "median_ns": median(ordered),
            "p90_ns": ordered[ceil(len(ordered) * 0.9) - 1],
            "max_ns": ordered[-1],
            "max_search_pages": max(self.search_pages, default=None),
            "outcome_sha256": self.outcome_sha256,
        }


def _paired[T](
    workload: str,
    operation: Callable[[], T],
    verify: Callable[[T], str],
    documents: int,
    samples: int,
) -> tuple[_Series, _Series]:
    cold = _Series(workload, "cold", documents)
    warm = _Series(workload, "warm", documents)
    _ = verify(operation())
    for _ in range(samples):
        clear_caches()
        cold.add(operation, verify)
        warm.add(operation, verify)
    _require(cold.outcome_sha256 == warm.outcome_sha256, f"Cold and warm {workload} outputs differ")
    return cold, warm


def _scaled(scope: _Scope, samples: int, output: Path) -> list[_Series]:
    output.mkdir()
    result: list[_Series] = []
    for workload, query in (("live_search_hit", HIT), ("live_search_miss", MISS)):
        result.extend(
            _paired(
                workload,
                lambda query=query: _search_pages(scope.store, query),
                lambda pages, query=query: _check_search(scope, query, pages),
                scope.documents,
                samples,
            )
        )
    result.extend(
        _paired(
            "live_anchor_replay",
            lambda: workspace_provenance(scope.store, scope.pdf_anchor),
            lambda item: _check_replay(scope, item),
            scope.documents,
            samples,
        )
    )
    inspection = _Series("inquiry_inspect", "uncached", scope.documents)
    verification = _Series("workspace_verify", "uncached", scope.documents)
    viewer = _Series("offline_render", "uncached", scope.documents)
    _ = _check_inquiry(scope, inspect_inquiry(scope.store, scope.inquiry))
    _ = _check_workspace(verify_workspace(scope.store))
    for sample in range(samples):
        inspection.add(
            lambda: inspect_inquiry(scope.store, scope.inquiry),
            lambda item: _check_inquiry(scope, item),
        )
        verification.add(lambda: verify_workspace(scope.store), _check_workspace)
        path = output / f"viewer-{sample}.html"
        viewer.add(
            lambda path=path: build_offline_viewer(scope.store, scope.inquiry, path),
            lambda item: _check_viewer(scope, item),
        )
    return [*result, inspection, verification, viewer]


def _writes(root: Path, fixtures: tuple[_Fixture, ...], samples: int) -> list[_Series]:
    result = []
    for fixture in fixtures[: len(FORMATS)]:
        ingest = _Series("structured_ingest", "fresh_workspace", source_format=fixture.format)
        for sample in range(samples):
            store = Store(root / f"ingest-{fixture.format[1:]}-{sample}")
            ingest.add(
                lambda store=store, fixture=fixture: ingest_structured(fixture.path, store),
                lambda receipt, store=store, fixture=fixture: _check_ingest(
                    store, fixture, receipt
                ),
            )
        result.append(ingest)
    worked = _Series("worked_inquiry", "fresh_workspace")
    for sample in range(samples):
        path = root / f"worked-{sample}"
        worked.add(lambda path=path: run_worked_inquiry(path), _check_worked)
    return [*result, worked]


def _git(*arguments: str) -> str:
    result = subprocess.run(  # noqa: S603
        ("git", "-C", str(ROOT), *arguments),  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    return result.stdout.strip()


def _source_snapshot() -> str:
    paths = _git(
        "ls-files",
        "--",
        "src",
        "pyproject.toml",
        "uv.lock",
        "examples/worked_inquiry.py",
        "examples/worked-inquiry.txt",
        "examples/trial-frame.json",
    ).splitlines()
    manifest = [(path, sha256((ROOT / path).read_bytes()).hexdigest()) for path in paths]
    return _fingerprint(manifest)


def _environment() -> dict:
    cpu = platform.processor() or platform.machine()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "model name":
                cpu = value.strip()
                break
    return {
        "source_revision": _git("rev-parse", "HEAD"),
        "implementation_tree": _git("rev-parse", "HEAD:src"),
        "implementation_diff": bool(
            _git("status", "--porcelain", "--", "src", "pyproject.toml", "uv.lock")
        ),
        "benchmark_input_sha256": _source_snapshot(),
        "script_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "uv_lock_sha256": sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "folio_version": version("folio-inquiry"),
        "python": platform.python_version(),
        "pypdf": version("pypdf"),
        "pydantic": version("pydantic"),
        "expat": pyexpat.EXPAT_VERSION,
        "platform": platform.platform(),
        "cpu": cpu,
        "available_logical_cpus": os.process_cpu_count(),
        "cpu_affinity": sorted(os.sched_getaffinity(0)) if sys.platform == "linux" else None,
        "measured_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def _run(sizes: tuple[int, ...], samples: int) -> tuple[dict, list[_Series]]:
    environment = _environment()
    corpora = []
    with TemporaryDirectory(prefix="folio-benchmark-") as scratch:
        root = Path(scratch).resolve()
        fixtures = tuple(_fixture(root, index) for index in range(max(sizes)))
        results = _writes(root, fixtures, samples)
        for size in sizes:
            _ = sys.stderr.write(f"Preparing and measuring {size} documents\n")
            selected = fixtures[:size]
            workspace = root / f"workspace-{size}"
            scope = _scope(workspace, selected)
            results.extend(_scaled(scope, samples, root / f"exports-{size}"))
            corpora.append(
                {
                    "documents": size,
                    "format_counts": dict(
                        sorted(Counter(fixture.format for fixture in selected).items())
                    ),
                    "source_bytes": sum(fixture.source_bytes for fixture in selected),
                    "search_codepoints": scope.codepoints,
                    "exact_hit_count": len(scope.hits),
                    "selected_anchors": len(FORMATS),
                    "inquiry_cells": scope.cells,
                    "inputs_sha256": _fingerprint([fixture.source_sha256 for fixture in selected]),
                }
            )
            _ = sys.stderr.write(f"Completed and verified {size} documents\n")
    _require(
        environment["benchmark_input_sha256"] == _source_snapshot(),
        "Implementation or executable inputs changed during the measurement",
    )
    data = {
        "schema_version": "folio.performance.v1",
        "environment": environment,
        "raw_samples_sha256": _fingerprint([asdict(result) for result in results]),
        "protocol": {
            "sizes": sizes,
            "samples_per_series": samples,
            "timer": "perf_counter_ns wall clock",
            "tail": "nearest-rank empirical p90",
            "read_cache_pair": (
                "Untimed priming call, followed by consecutive cold then warm observations. "
                "Cold clears FOLIO process caches immediately before the timed call. Warm reuses "
                "the same process immediately. Operating-system page caches are left intact."
            ),
            "outcome_check": (
                "Workload-specific assertions and stable output fingerprints outside timed calls. "
                "The worked inquiry includes its own history and workspace checks within the call."
            ),
            "unit": "One serialized workload observation in one process and filesystem.",
            "search_continuation": (
                "One timed search follows consecutive production document-offset continuations "
                "after replay deadlines. Both states must verify the same complete scope and "
                "return identical ordered hits. The outcome digest excludes page boundaries."
            ),
            "scope": "Synthetic corpus prefixes with a fixed four-anchor inquiry.",
        },
        "corpora": corpora,
        "measurements": [result.summary() for result in results],
    }
    return data, results


def main() -> None:
    """Measure the synthetic workloads and write the summary and optional raw sample file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=SIZES, help="Mixed corpus sizes")
    parser.add_argument("--samples", type=int, default=SAMPLES, help="Timed calls per series")
    parser.add_argument("--output", type=Path, help="Summary JSON, or standard output")
    parser.add_argument("--raw-output", type=Path, help="Optional JSON file with all timed samples")
    args = parser.parse_args()
    sizes = tuple(sorted(set(args.sizes)))
    if any(size < len(FORMATS) or size > MAX_SIZE or size % len(FORMATS) for size in sizes):
        parser.error(
            f"Each size must be a multiple of {len(FORMATS)} from {len(FORMATS)} to {MAX_SIZE}"
        )
    if args.samples < 1:
        parser.error("--samples must be positive")
    if args.raw_output and args.output and args.raw_output.resolve() == args.output.resolve():
        parser.error("Choose separate paths for the summary and raw samples")
    data, samples = _run(sizes, args.samples)
    if args.raw_output:
        raw = {**data, "raw_samples": [asdict(result) for result in samples]}
        _ = args.raw_output.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    contents = json.dumps(data, indent=2) + "\n"
    if args.output:
        _ = args.output.write_text(contents, encoding="utf-8")
    else:
        _ = sys.stdout.write(contents)


if __name__ == "__main__":
    main()
