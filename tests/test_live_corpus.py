"""The live workspace census retains exact links and recorded temporal meaning."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from folio import live_corpus
from folio.assessment import Assessment, Observation, Review, Run
from folio.contracts import FolioError
from folio.inquiry_models import InquiryObject
from folio.live_corpus import inspect_workspace, workspace_digest
from folio.source_models import Anchor, Document
from folio.storage import Store
from tests.domain_fixtures import inquiry_fixture


def test_workspace_census_preserves_missing_links_without_source_replay(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    document_id = spec.document_ids[0]
    document = store.get_record(document_id, Document)
    revised_id = store.put_record(
        Document.model_validate(document.model_dump() | {"revision_of": document_id})
    )
    missing = "f" * 64
    orphan_revision = store.put_record(
        Document.model_validate(document.model_dump() | {"revision_of": missing})
    )
    original = store.put_record(InquiryObject.model_validate(spec.model_dump()))
    _ = store.put_record(
        InquiryObject.model_validate(
            spec.model_dump()
            | {"version": 2, "revision_of": original, "document_ids": (document_id, missing)}
        )
    )
    orphan_anchor = store.put_record(
        Anchor(document_id=missing, start=0, end=1, exact="x", prefix="", suffix="")
    )
    run_id = store.put_record(
        Run(
            created_at=datetime(2026, 11, 7, tzinfo=UTC),
            assessor="test",
            adapter="fixture",
            adapter_version="1",
            input_ids=(document_id,),
        )
    )
    for anchor_id in (spec.anchor_ids[0], orphan_anchor):
        _ = store.put_record(
            Assessment(
                anchor_id=anchor_id,
                frame_id=spec.frame_ids[0],
                rubric_version="1",
                run_id=run_id,
                observations=(Observation(position_key="a", state="not_assessed"),),
            )
        )
    (store.workspace / "sources" / document.source_sha256).unlink()
    (store.workspace / "texts" / document.text_sha256).unlink()
    retained = tuple(store.iter_record_bytes())

    census = inspect_workspace(store)
    assert census.workspace_sha256 == workspace_digest(identity for identity, _ in retained)
    assert census.citation_eligibility == "unchecked"
    assert (census.document_count, census.anchor_count, census.assessment_count) == (3, 2, 2)
    assert (census.inquiry_count, census.frame_count, census.frame_position_count) == (2, 1, 2)
    assert census.document_revision_count == 2
    assert census.inquiry_revision_count == 1
    assert census.unattributed_anchor_count == census.unattributed_assessment_count == 1
    assert census.missing_inquiry_document_links == 1
    assert sum(item.count for item in census.record_counts) == len(retained)
    assert [(item.kind, item.count) for item in census.assessment_review_counts] == [
        ("unreviewed", 2)
    ]
    assert [(item.kind, item.count) for item in census.observation_state_counts] == [
        ("not_assessed", 2)
    ]
    documents = {row.document_id: row for row in census.documents}
    source = documents[document_id]
    assert (source.anchor_count, source.assessment_count, source.inquiry_count) == (1, 1, 2)
    assert source.revision_of is None
    assert source.revision_of_retained is None
    assert documents[revised_id].revision_of == document_id
    assert documents[revised_id].revision_of_retained is True
    assert documents[orphan_revision].revision_of == missing
    assert documents[orphan_revision].revision_of_retained is False
    assert tuple(store.iter_record_bytes()) == retained


def test_workspace_pages_preserve_whole_totals_and_exact_temporal_offsets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, spec = inquiry_fixture(tmp_path)
    document_id = spec.document_ids[0]
    source = store.get_record(document_id, Document)
    _ = store.put_record(
        Document.model_validate(source.model_dump() | {"revision_of": document_id})
    )
    inquiry_id = store.put_record(InquiryObject.model_validate(spec.model_dump()))
    created_at = datetime(2026, 11, 7, 2, tzinfo=UTC)
    reviewed_at = datetime(2026, 11, 6, 22, 30, tzinfo=timezone(-timedelta(hours=4)))
    run_id = store.put_record(
        Run(
            created_at=created_at,
            assessor="test",
            adapter="fixture",
            adapter_version="1",
            input_ids=(document_id, spec.anchor_ids[0], inquiry_id),
        )
    )
    assessment_id = store.put_record(
        Assessment(
            anchor_id=spec.anchor_ids[0],
            frame_id=spec.frame_ids[0],
            rubric_version="1",
            run_id=run_id,
            review=Review(status="approved", reviewer="reviewer", reviewed_at=reviewed_at),
        )
    )
    monkeypatch.setattr(live_corpus, "WORKSPACE_DOCUMENT_PAGE", 1)
    monkeypatch.setattr(live_corpus, "WORKSPACE_TIMELINE_PAGE", 1)

    first = inspect_workspace(store)
    second = inspect_workspace(store, document_offset=1, timeline_offset=1)
    assert first.workspace_sha256 == second.workspace_sha256
    assert first.documents_total == second.documents_total == 2
    assert first.timeline_total == second.timeline_total == 2
    assert first.next_document_offset == first.next_timeline_offset == 1
    assert second.next_document_offset is second.next_timeline_offset is None
    assert first.documents[0].document_id < second.documents[0].document_id
    assert first.timeline_earliest == created_at
    assert second.timeline_latest == reviewed_at
    review = first.timeline[0]
    assert review.record_id == assessment_id
    assert review.occurred_at.isoformat() == reviewed_at.isoformat()
    assert review.timestamp_field == "review.reviewed_at"
    assert review.document_id == document_id
    assert review.inquiry_id is None
    run = second.timeline[0]
    assert (run.record_id, run.timestamp_field) == (run_id, "created_at")
    assert (run.document_id, run.inquiry_id) == (document_id, inquiry_id)


def test_empty_workspace_has_no_invented_events_or_partial_state(tmp_path: Path) -> None:
    census = inspect_workspace(Store(tmp_path / "empty"), document_offset=1, timeline_offset=1)
    assert census.record_count == census.documents_total == census.timeline_total == 0
    assert census.record_counts == census.documents == census.timeline == ()
    assert census.timeline_earliest is census.timeline_latest is None
    assert census.next_document_offset is census.next_timeline_offset is None


@pytest.mark.parametrize(("document_offset", "timeline_offset"), [(False, 0), (0, -1), (10_001, 0)])
def test_workspace_offsets_refuse_out_of_range_and_bool(
    tmp_path: Path, document_offset: int, timeline_offset: int
) -> None:
    with pytest.raises(FolioError, match="Workspace page offsets"):
        _ = inspect_workspace(
            Store(tmp_path / "empty"),
            document_offset=document_offset,
            timeline_offset=timeline_offset,
        )
