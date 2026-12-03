import fcntl
from pathlib import Path

import pytest

from folio.bundle_files import directory_handle
from folio.contracts import FolioError, Hash
from folio.inquiry_models import InquirySpec
from folio.live_authoring import (
    LiveAnchorSelection,
    create_live_anchor,
    create_live_document,
    create_live_inquiry,
    list_authoring_choices,
)
from folio.ontology import Frame, Position, Scope
from folio.records import put_record, verify_workspace
from folio.source import ingest_structured, resolve_anchor
from folio.storage import Store


def _scope() -> Scope:
    return Scope(
        domain="Source records",
        scale="One selected passage",
        time="Current declaration",
        population="Selected project materials",
        purpose="Test exact inquiry membership",
    )


def _frame(store: Store) -> Hash:
    return put_record(
        Frame(
            key="citation-integrity",
            version=1,
            question="Does the passage describe citation integrity?",
            definition="Compare retained source evidence with its explicit scope.",
            scope=_scope(),
            applicability="Selected project materials",
            rubric_version="1",
            positions=(
                Position(
                    key="replay",
                    label="Replay",
                    definition="Source bytes can be replayed.",
                    scope="This inquiry",
                    kind="practice",
                ),
            ),
            mode="singular",
        ),
        store,
    )


def _inquiry(document: Hash, anchor: Hash, frame: Hash) -> InquirySpec:
    return InquirySpec(
        key="citation-workflow",
        version=1,
        name="Citation workflow",
        question="How do sources support an exact citation?",
        definition="An inquiry over one retained source and exact passage.",
        scope=_scope(),
        document_ids=(document,),
        anchor_ids=(anchor,),
        frame_ids=(frame,),
        rationale="The exact passage describes the selected workflow.",
    )


def test_live_document_ingest_reuses_file_based_identity_and_locator_map(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    data = "📄 source\r\nCafe\u0301".encode()
    path = tmp_path / "record.md"
    _ = path.write_bytes(data)
    from_path = ingest_structured(path, store)
    from_browser = create_live_document(store, data, "md")
    assert from_browser.document_id == from_path.document_id
    assert from_browser.structure_id == from_path.structure_id
    assert store.read_blob(from_browser.document.source_sha256, area="sources") == data
    assert store.read_blob(from_browser.document.text_sha256, area="texts") == data
    assert verify_workspace(store) == ()


def test_live_anchor_requires_exact_unicode_text_before_publication(tmp_path: Path) -> None:
    store = Store(tmp_path / "workspace")
    document = create_live_document(store, "📄 e\u0301\r\nnext".encode(), "txt")
    wrong = LiveAnchorSelection(
        document_id=document.document_id, start=2, end=6, exact="e\u0301\n\r"
    )
    before = tuple(store.iter_record_bytes())
    with pytest.raises(FolioError, match="does not match"):
        _ = create_live_anchor(store, wrong.model_dump_json().encode())
    assert tuple(store.iter_record_bytes()) == before

    selection = LiveAnchorSelection(
        document_id=document.document_id,
        start=2,
        end=6,
        exact="e\u0301\r\n",
    )
    payload = selection.model_dump_json().encode()
    saved = create_live_anchor(store, payload)
    assert create_live_anchor(store, payload) == saved
    assert resolve_anchor(store, saved.anchor_id) == selection.exact
    assert list_authoring_choices(store, "anchor", document_id=document.document_id).entries[
        0
    ].id == (saved.anchor_id)


def test_live_inquiry_validates_selected_membership_and_retries_idempotently(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "workspace")
    document = create_live_document(store, b"exact evidence", "txt")
    other = create_live_document(store, b"outside the selected passage", "txt")
    selection = LiveAnchorSelection(
        document_id=document.document_id,
        start=0,
        end=5,
        exact="exact",
    )
    anchor = create_live_anchor(store, selection.model_dump_json().encode())
    frame = _frame(store)
    wrong = _inquiry(other.document_id, anchor.anchor_id, frame)
    before = tuple(store.iter_record_bytes())
    with pytest.raises(FolioError, match="outside its universe"):
        _ = create_live_inquiry(store, wrong.model_dump_json().encode())
    assert tuple(store.iter_record_bytes()) == before

    specification = _inquiry(document.document_id, anchor.anchor_id, frame)
    body = specification.model_dump_json().encode()
    with directory_handle(store.workspace / "records") as directory:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(FolioError, match="already being published"):
            _ = create_live_inquiry(store, body)
    saved = create_live_inquiry(store, body)
    assert create_live_inquiry(store, body) == saved
    assert saved.inquiry.anchor_ids == (anchor.anchor_id,)
    assert list_authoring_choices(store, "frame").entries[0].id == frame
    assert verify_workspace(store) == ()
