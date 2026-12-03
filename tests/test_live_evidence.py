import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from folio import live_evidence, live_search
from folio.assessment import Parameter, Run
from folio.contracts import FolioError, Hash
from folio.live_evidence import (
    MAX_LIVE_EXCERPT,
    LiveRecordMissingError,
    workspace_provenance,
    workspace_search,
)
from folio.source import ingest, make_anchor
from folio.source_models import Anchor, Document
from folio.source_objects import ObjectReadLimits
from folio.storage import Store


def _source(tmp_path: Path, store: Store, name: str, text: str) -> Hash:
    path = tmp_path / name
    _ = path.write_text(text, encoding="utf-8")
    identity, _ = ingest(path, store)
    return identity


def test_live_search_keeps_overlaps_and_unicode_offsets(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    identity = _source(tmp_path, store, "source.txt", "🧭 ababa 🟠")
    first = workspace_search(store, "aba", limit=1)
    assert not first.scope_complete
    assert first.next_offset == 1
    assert [(item.start, item.end) for item in first.hits] == [(2, 5)]
    second = workspace_search(store, "aba", limit=1, offset=first.next_offset)
    assert second.scope_complete
    assert second.next_offset is None
    (hit,) = second.hits
    assert (hit.document_id, hit.start, hit.end, hit.exact) == (identity, 4, 7, "aba")
    assert first.workspace_sha256 == second.workspace_sha256


def test_live_search_reports_unavailable_peer_without_hiding_verified_hit(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    unavailable = _source(tmp_path, store, "missing.txt", "missing evidence")
    retained = _source(tmp_path, store, "found.txt", "retained evidence")
    document = store.get_record(unavailable, Document)
    (store.workspace / "sources" / document.source_sha256).unlink()
    response = workspace_search(store, "evidence")
    assert response.checked_documents == 2
    assert response.verified_documents == response.unavailable_documents == 1
    assert not response.scope_complete
    assert response.next_document_offset is None
    assert response.unavailable[0].document_id == unavailable
    assert response.hits[0].document_id == retained


def test_live_search_can_resume_the_next_document_after_a_budget_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = Store(tmp_path / "workspace")
    _ = _source(tmp_path, store, "first.txt", "same keyword first")
    _ = _source(tmp_path, store, "second.txt", "same keyword second")
    monkeypatch.setattr(live_search, "LIVE_SOURCE_BUDGET", ObjectReadLimits(40, 45))
    first = workspace_search(store, "keyword")
    assert first.stop_reason == "source_budget"
    assert first.next_document_offset == 1
    assert len(first.hits) == first.verified_documents == 1
    second = workspace_search(store, "keyword", document_offset=first.next_document_offset)
    assert second.stop_reason == "end"
    assert len(second.hits) == 1
    assert second.hits[0].document_id != first.hits[0].document_id


def test_live_provenance_resolves_source_links_and_detects_quote_mismatch(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    identity = _source(tmp_path, store, "source.txt", "🧭 amber 🟠")
    anchor_id, anchor = make_anchor(store, identity, 2, 9)
    observed = workspace_provenance(store, anchor_id)
    assert observed.source_status == "verified"
    assert observed.excerpt is not None
    assert (observed.excerpt.start, observed.excerpt.end, observed.excerpt.exact) == (
        2,
        9,
        "amber 🟠",
    )
    assert observed.links[0].related_id == identity
    source = workspace_provenance(store, identity, start=2, end=9)
    assert source.excerpt is not None
    assert source.excerpt.exact == anchor.exact
    assert any(
        link.related_id == anchor_id and link.direction == "incoming" for link in source.links
    )
    assert any(link.relation.target_kind == "source_blob" for link in source.links)
    wrong = store.put_record(anchor.model_copy(update={"exact": "Amber 🟠"}))
    assert workspace_provenance(store, wrong).source_status == "integrity_failure"
    with pytest.raises(FolioError, match="outside"):
        _ = workspace_provenance(store, anchor_id, start=1, end=9)
    with pytest.raises(LiveRecordMissingError):
        _ = workspace_provenance(store, "0" * 64)


def test_live_provenance_pages_text_and_direct_links(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    text = "🧭" * (MAX_LIVE_EXCERPT + 4)
    identity = _source(tmp_path, store, "source.txt", text)
    for start in range(82):
        _ = store.put_record(
            Anchor(
                document_id=identity,
                start=start,
                end=start + 1,
                exact="🧭",
                prefix=text[max(0, start - 32) : start],
                suffix=text[start + 1 : start + 33],
            )
        )
    first = workspace_provenance(store, identity)
    assert first.excerpt is not None
    assert first.excerpt.next_start == MAX_LIVE_EXCERPT
    assert first.next_link_offset == 80
    assert first.total_links > 82
    tail = workspace_provenance(
        store,
        identity,
        start=MAX_LIVE_EXCERPT,
        end=len(text),
        link_offset=first.next_link_offset,
    )
    assert tail.excerpt is not None
    assert tail.excerpt.exact == "🧭" * 4
    assert tail.next_link_offset is None
    assert len(first.links) + len(tail.links) == first.total_links
    assert {link.related_id for link in first.links if link.related_id}.isdisjoint(
        link.related_id for link in tail.links if link.related_id
    )


def test_live_provenance_represents_an_empty_verified_source(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    identity = _source(tmp_path, store, "empty.txt", "")
    data = workspace_provenance(store, identity)
    assert data.source_status == "verified"
    assert data.excerpt is not None
    assert (data.excerpt.start, data.excerpt.end, data.excerpt.exact) == (0, 0, "")


def test_live_provenance_preserves_exact_canonical_json_with_large_integers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "workspace")
    seed = 9_223_372_036_854_775_807
    run = Run(
        created_at=datetime(2026, 11, 8, tzinfo=UTC),
        assessor="operator 🚀",
        adapter="manual",
        adapter_version="1",
        input_ids=(),
        parameters=(Parameter(key="seed", value=seed),),
    )
    identity = store.put_record(run)
    proof = workspace_provenance(store, identity)
    assert proof.canonical_record == run
    assert proof.canonical_json is not None
    assert f'"value":{seed}' in proof.canonical_json
    assert proof.canonical_json.endswith("\n")
    exact = proof.canonical_json.encode("utf-8")
    assert hashlib.sha256(exact).hexdigest() == identity
    assert len(exact) == proof.canonical_size

    monkeypatch.setattr(live_evidence, "_MAX_RECORD_OUTPUT", len(exact) - 1)
    withheld = workspace_provenance(store, identity)
    assert withheld.canonical_size == len(exact)
    assert withheld.canonical_record is None
    assert withheld.canonical_json is None
