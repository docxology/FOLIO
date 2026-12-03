"""Offline snapshots retain action history and typed administrative provenance."""

import re
from pathlib import Path

from folio.actions import propose_action, record_action_outcome, review_action
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquirySpec
from folio.inquiry_report_models import InquiryInspection
from folio.source import ingest, make_anchor
from folio.storage import Store
from folio.viewer import build_offline_viewer
from folio.viewer_supplement import ViewerSupplement
from tests.action_fixtures import action_fixture, outcome_spec, review_spec
from tests.domain_fixtures import frame
from tests.viewer_fixtures import ExportHTML


def test_viewer_embeds_complete_action_history_when_exported(tmp_path: Path) -> None:
    # Given: a selected inquiry has independent disagreement and an unreviewed outcome.
    store, spec, evidence_id = action_fixture(tmp_path)
    action_id, action = propose_action(store, spec)
    review_ids = tuple(
        review_action(store, action_id, review_spec(decision))[0]
        for decision in ("accepted", "rejected")
    )
    outcome_id, _ = record_action_outcome(store, action_id, outcome_spec(action, evidence_id))
    output = tmp_path / "actions.html"
    # When: the self-contained read-only viewer is built from actual records.
    _ = build_offline_viewer(store, spec.inquiry_id, output)
    # Then: exact full history and labeled reference roles are retained without truncation.
    html = output.read_text(encoding="utf-8")
    parsed = ExportHTML(html)
    inspection = InquiryInspection.model_validate_json(parsed.scripts[0])
    identities = {item.id for item in inspection.records}
    assert {action_id, outcome_id, *review_ids} <= identities
    payload = re.search(r'<div id="folio-supplement" hidden>(.*?)</div>', html, re.DOTALL)
    assert payload is not None
    supplement = ViewerSupplement.model_validate_json(payload.group(1))
    assert any(item.category == "action_review" for item in supplement.agenda.items)
    assert any(outcome_id in item.record_ids for item in supplement.agenda.items)
    links = {item.id: item.links for item in supplement.links}
    assert links[review_ids[0]][0].role == "review_target"
    assert any(item.target_id == evidence_id for item in links[outcome_id])
    assert not any(char in payload.group(1) for char in ("<", ">", "&"))


def test_viewer_agenda_keeps_non_bmp_source_intervals_when_exported(tmp_path: Path) -> None:
    # Given: codepoint-based intervals include a non-BMP character before a source gap.
    store = Store(tmp_path / "workspace")
    source = tmp_path / "unicode.txt"
    _ = source.write_text("\U0001f680 first second", encoding="utf-8")
    document_id, _ = ingest(source, store)
    anchor_id, _ = make_anchor(store, document_id, 2, 7)
    item = frame()
    frame_id = store.put_record(item)
    inquiry_id, _ = create_inquiry(
        store,
        InquirySpec(
            key="unicode",
            version=1,
            name="Unicode source",
            question="Which exact intervals?",
            definition="Exact retained source gaps",
            scope=item.scope,
            document_ids=(document_id,),
            anchor_ids=(anchor_id,),
            frame_ids=(frame_id,),
            rationale="preserve codepoint offsets",
        ),
    )
    output = tmp_path / "unicode.html"
    # When: the bounded viewer exports the exact source and administrative intervals.
    _ = build_offline_viewer(store, inquiry_id, output)
    # Then: all source intervals remain codepoint-bound to the original text.
    parsed = ExportHTML(output.read_text(encoding="utf-8"))
    inspection = InquiryInspection.model_validate_json(parsed.scripts[0])
    text = inspection.documents[0].text
    assert text is not None
    spans = inspection.source_gaps[0].outside_selected_anchors
    assert tuple(text[span.start : span.end] for span in spans) == ("\U0001f680 ", " second")
