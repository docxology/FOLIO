# ruff: noqa: INP001
"""Replay public P3IF case A04 and review its exact sources in a fresh FOLIO workspace."""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from folio.inquiry_models import InquirySpec
from folio.live_assessment import (
    LiveAssessmentCitation,
    LiveAssessmentClaim,
    LiveAssessmentObservation,
    LiveAssessmentReview,
    LiveAssessmentSpec,
    create_live_assessment,
    review_live_assessment,
)
from folio.live_authoring import create_live_inquiry
from folio.ontology import Frame
from folio.p3if_change_evidence import (
    P3IFChangeDraft,
    P3IFChangeEvidenceRequest,
    preview_p3if_change_citations,
    retain_p3if_change,
)
from folio.p3if_inquiry_audit import P3IFInquiryAudit, audit_p3if_inquiry
from folio.p3if_library import audit_p3if, import_p3if, transition_p3if
from folio.records import verify_workspace
from folio.storage import Store

if TYPE_CHECKING:
    from folio.contracts import Record

# Public navigation case manifest at p3if revision 9c7df292e68c8593c9ac7595936fa6afbeff7c89.
SOURCE_HASHES = (
    "eb8f66732624b54f4bbf44240f3c64030c351422acec328985aca80c29d8ba2a",
    "4ef60c5ba7a022837ab1a9205f7dc4c0fcf3b1fc96fd533b4daaacf9c605d763",
)
REMOVED = "43bbdf6b-9e6e-49d1-b39b-8afdc108a5ec"
ADDED = "p3if.navigation-study.scienceresearch/property~reporting-revision"
RELATIONSHIP = "9facc6b7-ad5f-4138-968f-d3ccc87c74f7"
POINTERS = {
    REMOVED: ("/properties/15", None),
    ADDED: (None, "/properties/0"),
    RELATIONSHIP: ("/relationships/42", "/relationships/28"),
}
WORDING = (
    "The same relationship ID changes its property endpoint. "
    "The process and perspective endpoints stay fixed in the supplied pair."
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _body(record: Record) -> bytes:
    return record.model_dump_json().encode()


def _record_review(store: Store, draft: P3IFChangeDraft) -> P3IFInquiryAudit:
    change = draft.evidence
    before_anchor, after_anchor = (anchor.anchor_id for anchor in draft.anchors)
    # Positions in the imported frame use stable IDs, even when two labels match.
    (frame_id,) = (
        binding.frame_id
        for binding in draft.frames
        if binding.axis == "property"
        and any(
            position.key == ADDED
            for position in store.get_record(binding.frame_id, Frame).positions
        )
    )
    frame = store.get_record(frame_id, Frame)
    spec = InquirySpec(
        key="a04-reporting-relationship",
        version=1,
        name="Which property changed in case A04?",
        question="Did the retained relationship change its property endpoint between snapshots?",
        definition="Compare the exact declarations for the stable relationship in case A04.",
        scope=frame.scope,
        document_ids=draft.document_ids,
        anchor_ids=(before_anchor, after_anchor),
        frame_ids=(frame_id,),
        rationale=(
            "Check the declarations in the two supplied snapshots.\n"
            f"P3IF {change.change} {change.kind} {json.dumps(change.event_id)} "
            f"· before import {change.before.import_id} · after import {change.after.import_id}."
        ),
    )
    inquiry = create_live_inquiry(store, _body(spec))
    assessment = create_live_assessment(
        store,
        _body(
            LiveAssessmentSpec(
                inquiry_id=inquiry.inquiry_id,
                anchor_id=before_anchor,
                frame_id=frame_id,
                assessor="Simulated assessor",
                rationale=WORDING,
                applicability="applicable",
                claim=LiveAssessmentClaim(speaker="Simulated assessor", claim_type="definitional"),
                observations=(
                    LiveAssessmentObservation(
                        position_key=ADDED,
                        state="observed",
                        citations=tuple(
                            LiveAssessmentCitation(anchor_id=anchor_id, relation="support")
                            for anchor_id in (before_anchor, after_anchor)
                        ),
                    ),
                ),
            ),
        ),
    )
    reviewed = review_live_assessment(
        store,
        _body(
            LiveAssessmentReview(
                inquiry_id=inquiry.inquiry_id,
                assessment_id=assessment.assessment_id,
                reviewer="Simulated reviewer",
                status="approved",
                note=WORDING,
            ),
        ),
    )
    report = audit_p3if_inquiry(store, inquiry.inquiry_id)
    (binding,) = report.bindings
    (head,) = report.assessments
    _require(
        report.status == "verified"
        and binding.before is not None
        and binding.before.anchor_id == before_anchor
        and binding.after is not None
        and binding.after.anchor_id == after_anchor,
        "The inquiry did not replay both exact comparison anchors",
    )
    _require(
        report.review_status == "approved"
        and head.assessment_id == reviewed.assessment_id
        and head.citation_integrity == "verified"
        and {entry.anchor_id for entry in head.evidence} == {before_anchor, after_anchor},
        "The current decision and both exact supporting citations must replay",
    )
    return report


def _run(workspace: Path, sources: tuple[bytes, bytes]) -> dict[str, object]:
    store = Store(workspace)
    before, after = (import_p3if(store, raw).import_id for raw in sources)
    audit = audit_p3if(store, before, after).audit
    _require(audit.classification == "declared_change", "Expected a declared graph change")
    transition = transition_p3if(store, before, after).transition
    _require(
        {(e.kind, e.id, e.change) for e in transition.events}
        == {
            ("property", REMOVED, "removed"),
            ("property", ADDED, "added"),
            ("relationship", RELATIONSHIP, "modified"),
        },
        "The three public A04 events must match exactly",
    )
    (rewire,) = (event for event in transition.events if event.id == RELATIONSHIP)
    _require(
        rewire.rewired
        and rewire.fields == ("property_id",)
        and rewire.before is not None
        and rewire.after is not None
        and rewire.before[0] == REMOVED
        and rewire.after[0] == ADDED
        and rewire.before[1:] == rewire.after[1:],
        "Expected only the property endpoint to change",
    )

    citations = preview_p3if_change_citations(store, before, after)
    locations = {
        item.event_id: (
            item.before.pointer if item.before is not None else None,
            item.after.pointer if item.after is not None else None,
        )
        for item in citations.items
    }
    _require(locations == POINTERS, "The three exact pointer and absence pairs must match")
    for item in citations.items:
        for raw, span in zip(sources, (item.before, item.after), strict=True):
            if span is not None:
                quote = raw[span.start_byte : span.end_byte]
                _require(
                    sha256(quote).hexdigest() == span.quote_sha256
                    and raw.decode()[span.start : span.end].encode() == quote,
                    "Byte offsets, codepoint offsets and quotation hash must agree",
                )

    request = P3IFChangeEvidenceRequest(
        before_import_id=before,
        after_import_id=after,
        kind="relationship",
        event_id=RELATIONSHIP,
    )
    report = _record_review(store, retain_p3if_change(store, _body(request)))
    _require(not verify_workspace(store), "Semantic workspace verification failed")
    return {
        "case": "A04",
        "workspace_verified": True,
        "review_roles": "simulated",
        "classification": audit.classification,
        "transition_events": [event.model_dump(mode="json") for event in transition.events],
        "source_citations": citations.model_dump(mode="json"),
        "inquiry_audit": report.model_dump(mode="json"),
        "reviewed_wording": WORDING,
    }


def main() -> None:
    """Check the public fixture digests before creating a demonstration workspace."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="The exact public A04 before.json")
    parser.add_argument("after", type=Path, help="The exact public A04 after.json")
    parser.add_argument("--workspace", type=Path, help="Retain records at a fresh workspace path")
    args = parser.parse_args()
    sources = (args.before.read_bytes(), args.after.read_bytes())
    if tuple(sha256(raw).hexdigest() for raw in sources) != SOURCE_HASHES:
        parser.error("expected the exact public P3IF A04 source pair")
    if args.workspace is None:
        with TemporaryDirectory(prefix="folio-p3if-handoff-") as root:
            result = _run(Path(root).resolve() / "workspace", sources)
    else:
        args.workspace.mkdir()
        result = _run(args.workspace.resolve(), sources)
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
