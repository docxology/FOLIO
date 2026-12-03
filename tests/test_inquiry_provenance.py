"""Scoped provenance and finite inspection retain unavailable source structure."""

from pathlib import Path

import pytest

from folio.assessment import Assessment, Observation, Policy, Target
from folio.contracts import FolioError, record_id
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import Span
from folio.ontology import Frame, Position
from folio.source import ingest_structured, make_anchor
from tests.domain_fixtures import frame, inquiry_fixture
from tests.inquiry_report_fixtures import save_assessment
from tests.source_fixtures import docx_bytes


def test_provenance_when_unrelated_assessment_exists_keeps_selected_denominator(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    _, selected = save_assessment(store, spec, (Observation(position_key="a", state="observed"),))
    other_anchor_id, _ = make_anchor(store, spec.document_ids[0], 6, 12)
    unrelated = Assessment.model_validate(
        selected.model_dump()
        | {
            "anchor_id": other_anchor_id,
            "run_id": "f" * 64,
        }
    )
    unrelated_id = store.put_record(unrelated)
    policy = Policy(
        name="editorial",
        version=1,
        frame_id=spec.frame_ids[0],
        targets=(Target(position_key="a", value=1.0),),
        authority="reader",
        rationale="focus",
    )
    policy_id = store.put_record(policy)
    identity, _ = create_inquiry(store, spec)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    assert result.report.total_assessments == 1
    assert result.report.issues == ()
    assert result.report.policies[0].targets[0].denominator == 1
    identities = {entry.id for entry in result.records}
    assert {record_id(selected), selected.run_id, policy_id} <= identities
    assert identities.isdisjoint({unrelated_id, other_anchor_id})


def test_structure_when_regions_unavailable_keeps_explicit_noninterval_reasons(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    path = tmp_path / "partial.docx"
    _ = path.write_bytes(
        docx_bytes(
            "<w:p><w:r><w:t>visible</w:t></w:r><w:ins><w:r><w:t>added</w:t></w:r></w:ins></w:p>",
            extra_members=(("word/header1.xml", b"<header/>"),),
        )
    )
    receipt = ingest_structured(path, store)
    selected = InquirySpec.model_validate(
        spec.model_dump()
        | {
            "document_ids": (receipt.document_id,),
            "anchor_ids": (),
        }
    )
    identity, _ = create_inquiry(store, selected)
    # When
    result = inspect_inquiry(store, identity)
    # Then
    document = result.documents[0]
    assert document.available is True
    assert document.text == "visible"
    assert document.structure is not None
    unavailable = tuple(region for region in document.structure.regions if not region.available)
    assert len(unavailable) == 2
    assert all(
        region.start is None and region.end is None and region.reason for region in unavailable
    )
    assert all(
        gap.outside_selected_anchors == (Span(start=0, end=7),) for gap in result.source_gaps
    )


def test_inspection_when_position_workload_exceeds_budget_refuses_without_writes(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    many = Frame.model_validate(
        frame("many").model_dump()
        | {
            "positions": tuple(
                Position(
                    key=str(index),
                    label=str(index),
                    definition="position",
                    scope="sample",
                    kind="model",
                )
                for index in range(10_001)
            ),
        }
    )
    many_id = store.put_record(many)
    selected = InquirySpec.model_validate(
        spec.model_dump()
        | {
            "frame_ids": (many_id,),
            "anchor_ids": (),
        }
    )
    identity, _ = create_inquiry(store, selected)
    before = tuple(store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError, match="inspection limit"):
        _ = inspect_inquiry(store, identity)
    assert tuple(store.iter_record_bytes()) == before
