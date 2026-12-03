"""Semantic publication validates complete stored citation closures before writes."""

from pathlib import Path
from typing import Literal, assert_never

import pytest

from folio.assessment import Assessment, Policy, Run
from folio.contracts import FolioError
from folio.records import put_record
from folio.source_models import Anchor, Document
from tests.domain_fixtures import AUTHORED_AT, inquiry_fixture


@pytest.mark.parametrize("kind", ["run", "assessment"])
def test_publication_when_stored_anchor_is_forged_refuses_semantic_consumer(
    tmp_path: Path, kind: Literal["run", "assessment"]
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    original = store.get_record(spec.anchor_ids[0], Anchor)
    forged_id = store.put_record(original.model_copy(update={"exact": "WRONG"}))
    run = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(forged_id, spec.frame_ids[0]),
    )
    match kind:
        case "run":
            candidate = run
        case "assessment":
            run_id = store.put_record(run)
            candidate = Assessment(
                anchor_id=forged_id, frame_id=spec.frame_ids[0], run_id=run_id, rubric_version="1"
            )
        case _:
            assert_never(kind)
    before = tuple(store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError):
        _ = put_record(candidate, store)
    assert tuple(store.iter_record_bytes()) == before


def test_policy_when_stored_document_fails_parser_replay_refuses_before_publication(
    tmp_path: Path,
) -> None:
    # Given
    store, spec = inquiry_fixture(tmp_path)
    document = store.get_record(spec.document_ids[0], Document)
    forged_text_id = store.put_blob(b"WRONG SOURCE", area="texts")
    forged_id = store.put_record(document.model_copy(update={"text_sha256": forged_text_id}))
    policy = Policy(
        name="editorial",
        version=1,
        frame_id=spec.frame_ids[0],
        document_ids=(forged_id,),
        authority="reader",
        rationale="scope verified sources",
    )
    before = tuple(store.iter_record_bytes())
    # When / Then
    with pytest.raises(FolioError):
        _ = put_record(policy, store)
    assert tuple(store.iter_record_bytes()) == before
