"""Indexed inspection retains exact closure and document-position intervals."""

from pathlib import Path

from folio.assessment import Claim, Observation
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import Span
from folio.source import ingest, make_anchor
from tests.domain_fixtures import inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment


def test_inquiry_traverses_revision_chain_without_reversing_semantic_inputs(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    identity, _ = create_inquiry(store, spec)
    latest = spec.document_ids[0]
    revisions = {latest}
    for index in range(12):
        path = tmp_path / f"source-{index}.txt"
        _ = path.write_text(f"Revision {index}", encoding="utf-8")
        latest, _ = ingest(path, store, revision_of=latest)
        revisions.add(latest)
    unrelated = store.put_record(
        Claim(anchor_id=spec.anchor_ids[0], claim_type="empirical", speaker="reader")
    )

    result = inspect_inquiry(store, identity)

    ids = tuple(item.id for item in result.records)
    assert ids == tuple(sorted({identity, *revisions, *spec.anchor_ids, *spec.frame_ids}))
    assert unrelated not in ids


def test_gaps_subtract_coverage_from_disjoint_selected_intervals(tmp_path: Path) -> None:
    store, spec = inquiry_fixture(tmp_path)
    document = spec.document_ids[0]
    extra_ids = tuple(
        make_anchor(store, document, start, end)[0] for start, end in ((6, 12), (1, 3), (9, 11))
    )
    selected = InquirySpec.model_validate(
        spec.model_dump() | {"anchor_ids": (*spec.anchor_ids, *extra_ids)}
    )
    for anchor in extra_ids[1:]:
        focused = InquirySpec.model_validate(spec.model_dump() | {"anchor_ids": (anchor,)})
        _ = save_assessment(store, focused, (Observation(position_key="a", state="observed"),))
    identity, _ = create_inquiry(store, selected)

    result = inspect_inquiry(store, identity)

    first, second = result.source_gaps
    assert (
        first.outside_selected_anchors == second.outside_selected_anchors == (Span(start=5, end=6),)
    )
    assert first.selected_unassessed == (
        Span(start=0, end=1),
        Span(start=3, end=5),
        Span(start=6, end=9),
        Span(start=11, end=12),
    )
    assert second.selected_unassessed == (Span(start=0, end=5), Span(start=6, end=12))
