"""An operator catalog retains declared history and stays independent of source replay."""

from pathlib import Path

import pytest

from folio.contracts import FolioError
from folio.inquiry_catalog import list_inquiries
from folio.inquiry_models import InquiryObject
from folio.source_models import Document
from folio.storage import Store
from tests.domain_fixtures import inquiry_fixture


def test_catalog_preserves_forks_and_missing_predecessors_across_pages(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    base = InquiryObject.model_validate(spec.model_dump())
    root = store.put_record(base)
    first = store.put_record(
        InquiryObject.model_validate(
            base.model_dump() | {"version": 2, "revision_of": root, "question": "First revision?"}
        )
    )
    second = store.put_record(
        InquiryObject.model_validate(
            base.model_dump() | {"version": 2, "revision_of": root, "question": "Second revision?"}
        )
    )
    missing = "f" * 64
    other = store.put_record(
        InquiryObject.model_validate(
            base.model_dump() | {"key": "zzz", "version": 3, "revision_of": missing}
        )
    )
    document = store.get_record(spec.document_ids[0], Document)
    (store.workspace / "sources" / document.source_sha256).unlink()
    before = tuple(store.iter_record_bytes())

    page = list_inquiries(store, limit=2)
    assert [entry.inquiry_id for entry in page.entries] == sorted((first, second))
    assert [entry.revision_of_retained for entry in page.entries] == [True, True]
    assert {entry.question for entry in page.entries} == {"First revision?", "Second revision?"}
    assert page.next_offset == 2
    tail = list_inquiries(store, limit=2, offset=2)
    assert tail.total == page.total == 4
    assert tail.catalog_sha256 == page.catalog_sha256
    assert tail.next_offset is None
    assert [entry.inquiry_id for entry in tail.entries] == [root, other]
    original, incomplete = tail.entries
    assert original.declared_successor_count == 2
    assert original.revision_of_retained is None
    assert (original.document_count, original.anchor_count, original.frame_count) == (1, 1, 1)
    assert original.scope == spec.scope
    assert incomplete.revision_of == missing
    assert incomplete.revision_of_retained is False
    assert tuple(store.iter_record_bytes()) == before


def test_empty_catalog_and_offset_past_end_are_explicit(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    page = list_inquiries(store, offset=10)
    assert (page.total, page.offset, page.entries, page.next_offset) == (0, 10, (), None)


@pytest.mark.parametrize(("limit", "offset"), [(0, 0), (101, 0), (True, 0), (1, -1), (1, 10_001)])
def test_catalog_refuses_invalid_page_parameters(tmp_path: Path, limit: int, offset: int) -> None:
    with pytest.raises(FolioError, match="Inquiry list"):
        _ = list_inquiries(Store(tmp_path / "workspace"), limit=limit, offset=offset)
