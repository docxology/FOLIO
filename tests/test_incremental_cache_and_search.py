"""Warm caches preserve exact projections and fail closed on stale or unavailable material."""

import json
import os
import pyexpat
import shutil
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest

from folio import (
    bounded_records,
    literal_matcher,
    live_evidence,
    live_search,
    record_types,
    source_parsers,
    source_verification,
)
from folio.bounded_lru import BoundedLru
from folio.contracts import FolioError, Hash, Record
from folio.extraction_models import ExtractedSource
from folio.inquiry_catalog import list_inquiries
from folio.inquiry_models import InquiryObject
from folio.literal_index import INDEX_VERSION, ExtractionIndex, codepoint_trigrams, extraction_key
from folio.live_corpus import inspect_workspace
from folio.live_evidence import LiveSearchPage, workspace_provenance, workspace_search
from folio.record_types import AnyRecord
from folio.source import ingest_structured, make_anchor
from folio.source_models import Document
from folio.storage import BlobArea, Store
from folio.workspace_cache import LITERAL_INDEX, RECORD_SNAPSHOTS, clear_caches
from tests.domain_fixtures import frame
from tests.pdf_fixtures import pdf_bytes
from tests.source_fixtures import docx_bytes

REPEATED = "Inquiry objects bind exact passages."
QUERIES = (
    "passages",
    REPEATED,
    "\U0001d53d",
    "\U0001f9ea",
    "é",
    "\r\n",
    "ab",
    "a",
    "aba",
    "absent needle",
)


@dataclass(frozen=True, slots=True)
class Corpus:
    store: Store
    documents: dict[str, Hash]
    anchors: tuple[Hash, ...]


@pytest.fixture(autouse=True)
def isolated_caches() -> Iterator[None]:
    clear_caches()
    yield
    clear_caches()


def _text(index: int) -> str:
    return "\r\n".join(
        (
            f"Doc {index} \U0001d53d{index} and \U0001f9ea probe.",
            REPEATED,
            f"Café é café {index}",
            f"{REPEATED} {REPEATED}",
            "abababa passages passages",
        )
    )


def _build_corpus(path: Path) -> Corpus:
    store = Store(path / "workspace")
    staging = path / "staging"
    staging.mkdir()
    sources: dict[str, bytes] = {
        "plain.txt": _text(0).encode(),
        "notes.md": ("# Notes\n" + _text(1)).encode(),
        "data.txt": json.dumps(
            {"passage": REPEATED, "symbols": ["\U0001d53d", "é"], "crlf": "a\r\nb"},
            ensure_ascii=False,
        ).encode(),
        "word.docx": docx_bytes(
            "".join(
                f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>"
                for line in (REPEATED, "Café \U0001f9ea abab", "passages")
            )
        ),
        "paper.pdf": pdf_bytes(f"{REPEATED} abab", "passages on page two"),
    }
    documents: dict[str, Hash] = {}
    anchors: list[Hash] = []
    for name, data in sources.items():
        source = staging / name
        _ = source.write_bytes(data)
        receipt = ingest_structured(source, store)
        documents[name] = receipt.document_id
        anchor_id, _ = make_anchor(store, receipt.document_id, 0, 4)
        anchors.append(anchor_id)
    frame_id = store.put_record(frame())
    for key in ("alpha", "beta"):
        _ = store.put_record(
            InquiryObject.model_validate(
                {
                    "key": key,
                    "version": 1,
                    "name": f"{key} inquiry",
                    "question": "What binds passages?",
                    "definition": "A bounded test inquiry",
                    "scope": frame().scope.model_dump(),
                    "document_ids": tuple(documents.values()),
                    "anchor_ids": tuple(anchors),
                    "frame_ids": (frame_id,),
                    "rationale": "exercise the catalog",
                }
            )
        )
    return Corpus(store, documents, tuple(anchors))


@pytest.fixture(scope="module")
def corpus_template(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Corpus]:
    """Ingest the corpus once per module; PDF/DOCX parsing runs in isolated workers."""
    root = tmp_path_factory.mktemp("corpus-template")
    clear_caches()
    template = _build_corpus(root)
    clear_caches()
    return root / "workspace", template


@pytest.fixture
def corpus(
    tmp_path: Path, corpus_template: tuple[Path, Corpus], monkeypatch: pytest.MonkeyPatch
) -> Corpus:
    """Give each cache test private files and a deterministic request clock."""

    def replay_clock() -> float:
        return 0.0

    # These assertions exercise replay and cache equivalence. Keep host scheduling
    # out of the request budget while the real PDF worker keeps its own limits.
    for module in (live_evidence, live_search, source_verification):
        monkeypatch.setattr(module, "monotonic", replay_clock)

    source, template = corpus_template
    workspace = tmp_path / "workspace"
    _ = shutil.copytree(source, workspace, symlinks=True)
    return Corpus(Store(workspace), template.documents, template.anchors)


def _cold[T](call: Callable[[], T]) -> T:
    clear_caches()
    return call()


def _same(first: Record, second: Record) -> None:
    assert first == second
    assert first.model_dump_json() == second.model_dump_json()


def _extracted_texts(store: Store) -> dict[Hash, str]:
    texts: dict[Hash, str] = {}
    for identity, data in store.iter_record_bytes():
        try:
            document = Document.model_validate_json(data)
        except ValueError:
            continue
        texts[identity] = store.read_blob(document.text_sha256, area="texts").decode()
    return texts


def _brute_force(texts: dict[Hash, str], query: str) -> list[tuple[Hash, int]]:
    return [
        (identity, start)
        for identity in sorted(texts)
        for start in range(len(texts[identity]))
        if texts[identity].startswith(query, start)
    ]


def _counting(monkeypatch: pytest.MonkeyPatch) -> Counter[str]:
    counts: Counter[str] = Counter()
    parse = record_types.parse_record
    replay = source_parsers.replay_source
    offsets = literal_matcher.literal_offsets

    def counted_parse(data: bytes) -> AnyRecord:
        counts["parse"] += 1
        return parse(data)

    def counted_replay(*args: object, **kwargs: object) -> ExtractedSource:
        counts["replay"] += 1
        return replay(*args, **kwargs)  # pyright: ignore[reportArgumentType]

    def counted_offsets(text: str, query: str, *, start: int = 0) -> Iterator[int]:
        counts["scan"] += 1
        return offsets(text, query, start=start)

    monkeypatch.setattr(bounded_records, "parse_record", counted_parse)
    monkeypatch.setattr(source_verification, "replay_source", counted_replay)
    monkeypatch.setattr(live_search, "literal_offsets", counted_offsets)
    return counts


def _search_all(store: Store, query: str) -> list[tuple[Hash, int]]:
    found: list[tuple[Hash, int]] = []
    offset: int | None = 0
    while offset is not None:
        page = workspace_search(store, query, limit=2, offset=offset)
        assert page.stop_reason in ("end", "hit_window")
        found.extend((hit.document_id, hit.start) for hit in page.hits)
        offset = page.next_offset
    return found


@pytest.mark.parametrize("query", QUERIES)
def test_warm_search_matches_cold_replay_bit_for_bit(corpus: Corpus, query: str) -> None:
    for limit, offset, document_offset in ((50, 0, 0), (2, 0, 0), (2, 2, 0), (3, 1, 2)):

        def call(
            limit: int = limit, offset: int = offset, document_offset: int = document_offset
        ) -> LiveSearchPage:
            return workspace_search(
                corpus.store, query, limit=limit, offset=offset, document_offset=document_offset
            )

        cold = _cold(call)
        _same(call(), cold)
        _same(call(), cold)
    texts = _extracted_texts(corpus.store)
    expected = sorted(_brute_force(texts, query))
    assert sorted(_search_all(corpus.store, query)) == expected


def test_search_deadline_defers_the_next_document(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Start the scan, admit the first document, then expire before the second.
    ticks = iter((0.0, 0.0, 8.0))
    with monkeypatch.context() as clock:
        clock.setattr(live_search, "monotonic", ticks.__next__)
        page = workspace_search(corpus.store, "absent needle")

    assert page.stop_reason == "replay_deadline"
    assert not page.scope_complete
    assert page.verified_documents == 1
    assert page.unavailable == ()
    assert page.next_document_offset == 1
    resumed = workspace_search(
        corpus.store, "absent needle", document_offset=page.next_document_offset
    )
    assert resumed.stop_reason == "end"
    assert resumed.verified_documents == len(corpus.documents) - 1


def test_overlapping_hits_and_short_queries_preserve_exact_codepoint_offsets(
    corpus: Corpus,
) -> None:
    plain = corpus.documents["plain.txt"]
    warm = _search_all(corpus.store, "aba")
    _ = _search_all(corpus.store, "aba")
    starts = [start for identity, start in warm if identity == plain]
    text = _extracted_texts(corpus.store)[plain]
    assert starts == [index for index in range(len(text)) if text.startswith("aba", index)]
    assert len(starts) >= 2
    assert starts[1] - starts[0] == 2
    supplementary = workspace_search(corpus.store, "\U0001d53d0")
    assert [(hit.document_id, hit.start, hit.end) for hit in supplementary.hits] == [
        (plain, len("Doc 0 "), len("Doc 0 \U0001d53d0"))
    ]


def test_warm_projections_match_cold_pages(corpus: Corpus) -> None:
    calls: tuple[Callable[[], Record], ...] = (
        lambda: inspect_workspace(corpus.store),
        lambda: inspect_workspace(corpus.store, document_offset=2, timeline_offset=1),
        lambda: list_inquiries(corpus.store),
        lambda: list_inquiries(corpus.store, limit=1, offset=1, query="BETA"),
        lambda: workspace_provenance(corpus.store, corpus.documents["paper.pdf"]),
        lambda: workspace_provenance(corpus.store, corpus.anchors[3]),
        lambda: workspace_provenance(corpus.store, corpus.documents["plain.txt"], start=1, end=9),
        lambda: workspace_provenance(corpus.store, corpus.documents["word.docx"], link_offset=1),
    )
    for call in calls:
        cold = _cold(call)
        _same(call(), cold)
        _same(call(), cold)


def test_warm_search_skips_parser_replay_record_parsing_and_noncandidate_scans(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts = _counting(monkeypatch)
    cold = workspace_search(corpus.store, "absent needle")
    assert counts["replay"] == len(corpus.documents)
    assert counts["parse"] > 0
    counts.clear()
    warm = workspace_search(corpus.store, "absent needle")
    _same(warm, cold)
    assert counts == Counter()
    assert warm.verified_documents == len(corpus.documents)
    short = workspace_search(corpus.store, "ab")
    assert counts["scan"] == len(corpus.documents)
    assert counts["replay"] == 0
    _same(short, _cold(lambda: workspace_search(corpus.store, "ab")))


def test_appended_records_parse_only_new_files(
    tmp_path: Path, corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = inspect_workspace(corpus.store)
    counts = _counting(monkeypatch)
    source = tmp_path / "later.txt"
    _ = source.write_text("later passages \U0001f9ea", encoding="utf-8")
    receipt = ingest_structured(source, corpus.store)
    counts.clear()
    second = inspect_workspace(corpus.store)
    assert counts["parse"] == 2
    assert second.document_count == first.document_count + 1
    assert second.workspace_sha256 != first.workspace_sha256
    _same(second, _cold(lambda: inspect_workspace(corpus.store)))
    hits = workspace_search(corpus.store, "later passages")
    assert [hit.document_id for hit in hits.hits] == [receipt.document_id]


def _rewrite_preserving_times(path: Path, data: bytes) -> None:
    before = path.stat()
    assert len(data) == before.st_size
    path.chmod(0o600)
    _ = path.write_bytes(data)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert path.stat().st_mtime_ns == before.st_mtime_ns


def _flip(data: bytes) -> bytes:
    return bytes((data[0] ^ 1,)) + data[1:]


@pytest.mark.parametrize("area", ["sources", "texts"])
@pytest.mark.parametrize("name", ["plain.txt", "word.docx", "paper.pdf"])
def test_same_size_same_mtime_blob_tampering_fails_closed_after_warm_cache(
    corpus: Corpus, area: str, name: str
) -> None:
    identity = corpus.documents[name]
    document = corpus.store.get_record(identity, Document)
    _ = workspace_search(corpus.store, "passages", limit=50)
    _ = workspace_provenance(corpus.store, identity)
    digest = document.source_sha256 if area == "sources" else document.text_sha256
    blob = corpus.store.workspace / area / digest
    original = blob.read_bytes()
    _rewrite_preserving_times(blob, _flip(original))
    warm = workspace_search(corpus.store, "passages", limit=50)
    assert [(item.document_id, item.reason) for item in warm.unavailable] == [
        (identity, "integrity_failure")
    ]
    assert workspace_provenance(corpus.store, identity).source_status == "integrity_failure"
    _same(warm, _cold(lambda: workspace_search(corpus.store, "passages", limit=50)))
    _rewrite_preserving_times(blob, original)
    restored = workspace_search(corpus.store, "passages", limit=50)
    assert restored.unavailable == ()
    assert restored.verified_documents == len(corpus.documents)


@pytest.mark.parametrize("area", ["sources", "texts"])
def test_missing_blob_after_warm_cache_is_unavailable(corpus: Corpus, area: str) -> None:
    identity = corpus.documents["paper.pdf"]
    document = corpus.store.get_record(identity, Document)
    _ = workspace_search(corpus.store, "passages", limit=50)
    digest = document.source_sha256 if area == "sources" else document.text_sha256
    (corpus.store.workspace / area / digest).unlink()
    warm = workspace_search(corpus.store, "passages", limit=50)
    assert [(item.document_id, item.reason) for item in warm.unavailable] == [
        (identity, "unavailable")
    ]
    assert workspace_provenance(corpus.store, identity).source_status == "unavailable"
    _same(warm, _cold(lambda: workspace_search(corpus.store, "passages", limit=50)))


@pytest.mark.parametrize("areas", [("sources",), ("texts",), ("sources", "texts")])
def test_symlink_swapped_blob_after_warm_cache_fails_closed(
    tmp_path: Path, corpus: Corpus, areas: tuple[BlobArea, ...]
) -> None:
    identity = corpus.documents["plain.txt"]
    document = corpus.store.get_record(identity, Document)
    cold = workspace_search(corpus.store, "passages", limit=50)
    assert cold.unavailable == ()
    assert workspace_provenance(corpus.store, identity).source_status == "verified"
    outside = tmp_path / "outside"
    outside.mkdir()
    swapped: list[tuple[BlobArea, Path, bytes]] = []
    for area in areas:
        digest = document.source_sha256 if area == "sources" else document.text_sha256
        blob = corpus.store.workspace / area / digest
        original = blob.read_bytes()
        # The target holds the exact verified bytes, so only the no-follow open can refuse it.
        target = outside / f"{area}-{digest}"
        _ = target.write_bytes(original)
        blob.unlink()
        blob.symlink_to(target)
        swapped.append((area, blob, original))
    warm = workspace_search(corpus.store, "passages", limit=50)
    assert [item.document_id for item in warm.unavailable] == [identity]
    assert identity not in {hit.document_id for hit in warm.hits}
    assert warm.verified_documents == len(corpus.documents) - 1
    assert workspace_provenance(corpus.store, identity).source_status != "verified"
    _same(warm, _cold(lambda: workspace_search(corpus.store, "passages", limit=50)))
    for area, blob, original in swapped:
        with pytest.raises(FolioError):
            _ = corpus.store.read_blob(blob.name, area=area)
        blob.unlink()
        _ = blob.write_bytes(original)
    restored = workspace_search(corpus.store, "passages", limit=50)
    assert restored.unavailable == ()
    assert restored.verified_documents == len(corpus.documents)
    _same(restored, cold)


def test_unavailable_parsers_fail_closed_after_warm_cache(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = workspace_search(corpus.store, "passages", limit=50)

    def old_version(_name: str) -> str:
        return "6.9.9"

    monkeypatch.setattr(source_parsers, "version", old_version)
    monkeypatch.setattr(pyexpat, "version_info", (2, 7, 1))
    warm = workspace_search(corpus.store, "passages", limit=50)
    assert sorted((item.document_id, item.reason) for item in warm.unavailable) == sorted(
        (corpus.documents[name], "unavailable") for name in ("word.docx", "paper.pdf")
    )
    pdf = workspace_provenance(corpus.store, corpus.documents["paper.pdf"])
    assert pdf.source_status == "unavailable"
    _same(warm, _cold(lambda: workspace_search(corpus.store, "passages", limit=50)))


def test_record_tampering_after_warm_cache_is_reread_and_refused(corpus: Corpus) -> None:
    _ = inspect_workspace(corpus.store)
    _ = list_inquiries(corpus.store)
    record = corpus.store.workspace / "records" / corpus.anchors[0]
    _rewrite_preserving_times(record, _flip(record.read_bytes()))
    with pytest.raises(FolioError, match="SHA-256"):
        _ = inspect_workspace(corpus.store)
    with pytest.raises(FolioError, match="SHA-256"):
        _ = list_inquiries(corpus.store)
    with pytest.raises(FolioError, match="SHA-256"):
        _ = workspace_search(corpus.store, "passages")


def test_removed_record_changes_the_projection(corpus: Corpus) -> None:
    first = inspect_workspace(corpus.store)
    (corpus.store.workspace / "records" / corpus.anchors[0]).unlink()
    second = inspect_workspace(corpus.store)
    assert second.record_count == first.record_count - 1
    assert second.workspace_sha256 != first.workspace_sha256
    _same(second, _cold(lambda: inspect_workspace(corpus.store)))


@pytest.mark.parametrize("warm", [False, True])
def test_directory_change_during_observation_is_refused(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch, warm: bool
) -> None:
    if warm:
        _ = inspect_workspace(corpus.store)
    preflight = bounded_records._preflight  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001

    def racing(directory: int, max_records: int) -> object:
        admitted = preflight(directory, max_records)
        _ = corpus.store.put_record(frame("late"))
        return admitted

    monkeypatch.setattr(bounded_records, "_preflight", racing)
    with pytest.raises(FolioError, match="records directory changed during bounded observation"):
        _ = inspect_workspace(corpus.store)


def test_concurrent_threads_share_caches_without_changing_results(corpus: Corpus) -> None:
    calls: tuple[Callable[[], Record], ...] = (
        lambda: inspect_workspace(corpus.store),
        lambda: list_inquiries(corpus.store),
        lambda: workspace_search(corpus.store, "passages", limit=50),
        lambda: workspace_search(corpus.store, "é"),
        lambda: workspace_search(corpus.store, "absent needle"),
        lambda: workspace_provenance(corpus.store, corpus.documents["paper.pdf"]),
    )
    expected = [_cold(call).model_dump_json() for call in calls]
    clear_caches()
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(calls[index % len(calls)]) for index in range(48)]
        observed = [future.result().model_dump_json() for future in futures]
    assert observed == [expected[index % len(calls)] for index in range(48)]
    assert RECORD_SNAPSHOTS.usage()[0] == 1
    assert LITERAL_INDEX.usage()[0] == len(corpus.documents)


def test_bounded_lru_evicts_by_entries_and_weight_and_refuses_oversized_values() -> None:
    cache: BoundedLru[str, int] = BoundedLru(max_entries=2, max_weight=10)
    assert cache.put("a", 1, 4)
    assert cache.put("b", 2, 4)
    assert cache.get("a") == 1
    assert cache.put("c", 3, 4)
    assert cache.get("b") is None
    assert cache.usage() == (2, 8)
    assert cache.put("d", 4, 9)
    assert cache.usage() == (1, 9)
    assert not cache.put("e", 5, 11)
    assert cache.get("d") == 4
    with pytest.raises(ValueError, match="positive"):
        _ = BoundedLru[str, int](max_entries=0, max_weight=1)


def test_extraction_index_is_versioned_and_bounded(corpus: Corpus) -> None:
    document = corpus.store.get_record(corpus.documents["plain.txt"], Document)
    key = extraction_key(document)
    assert key[0] == INDEX_VERSION
    assert key[1:3] == (document.source_sha256, document.text_sha256)
    index = ExtractionIndex(max_entries=1, max_bytes=1024 * 1024)
    text = "x\U0001d53dyz"
    extracted = ExtractedSource(text=text, parser=document.parser, regions=())
    index.retain(key, extracted)
    assert index.lookup(key) is extracted
    assert index.may_contain(key, extracted, "\U0001d53dyz")
    assert not index.may_contain(key, extracted, "xyz")
    assert index.may_contain(key, extracted, "xz")
    other = ExtractedSource(text=text, parser=document.parser, regions=())
    assert index.may_contain(key, other, "xyz")
    index.retain((*key[:3], b"other"), other)
    assert index.lookup(key) is None
    assert index.usage()[0] == 1
    assert codepoint_trigrams("éé") == frozenset({"ée", "́é"})
