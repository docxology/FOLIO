# ruff: noqa: INP001
"""Replay the manuscript's synthetic inquiry through the local authoring API."""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import closing
from hashlib import sha256
from http import HTTPStatus
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from folio.cli_receipts import AnchorReceipt
from folio.contracts import Hash, Record
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.live_assessment import (
    LiveAssessmentCitation,
    LiveAssessmentClaim,
    LiveAssessmentObservation,
    LiveAssessmentReceipt,
    LiveAssessmentReview,
    LiveAssessmentRevision,
    LiveAssessmentSpec,
)
from folio.live_assessment_context import LiveAssessmentContext
from folio.live_authoring import (
    LiveAnchorSelection,
    LiveDocumentReceipt,
    LiveInquiryPassageRevision,
    LiveInquiryReceipt,
)
from folio.live_server import LiveAuthoringState, LiveServer, create_live_server
from folio.ontology import Frame
from folio.records import put_record, verify_workspace
from folio.source import resolve_anchor
from folio.storage import Store

FIXTURES = Path(__file__).resolve().parent
API = "/api/authoring"
ASSESSOR = "Simulated assessor"
REVIEWER = "Simulated reviewer"
POSITION = "recovery"
FINAL_NOTE = (
    "Approved the qualified wording. The follow-up names natural recovery as a possibility. "
    "Causal identification remains open."
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


class _AuthoringClient:
    def __init__(self, server: LiveServer) -> None:
        self.server = server
        self.headers = {"Origin": server.url.rstrip("/"), "Sec-Fetch-Site": "same-origin"}
        state = self.request(LiveAuthoringState)
        if not state.writable or state.token is None:
            message = "Expected a fresh write-enabled demonstration workspace"
            raise RuntimeError(message)
        self.headers["X-Folio-Token"] = state.token

    def request[Result: Record](
        self,
        receipt: type[Result],
        route: str = "",
        body: Record | bytes | None = None,
    ) -> Result:
        headers = dict(self.headers)
        content = None
        if body is not None:
            if isinstance(body, bytes):
                headers["Content-Type"] = "application/octet-stream"
                content = body
            else:
                headers["Content-Type"] = "application/json"
                content = body.model_dump_json().encode()
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=15)) as client:
            client.request("GET" if body is None else "POST", API + route, content, headers)
            with client.getresponse() as response:
                if response.status != HTTPStatus.OK:
                    message = f"{API + route} returned HTTP {response.status}"
                    raise RuntimeError(message)
                return receipt.model_validate_json(response.read())


def _retain_passages(
    client: _AuthoringClient, source: bytes
) -> tuple[Hash, AnchorReceipt, AnchorReceipt]:
    first, second = source.decode().splitlines()
    follow_up = len(first) + 1
    document = client.request(LiveDocumentReceipt, "/documents?format=txt", source)
    target = client.request(
        AnchorReceipt,
        "/anchors",
        LiveAnchorSelection(document_id=document.document_id, start=0, end=len(first), exact=first),
    )
    context = client.request(
        AnchorReceipt,
        "/anchors",
        LiveAnchorSelection(
            document_id=document.document_id,
            start=follow_up,
            end=follow_up + len(second),
            exact=second,
        ),
    )
    return document.document_id, target, context


def _record_review(
    client: _AuthoringClient,
    inquiry: InquirySpec,
    context_id: Hash,
) -> tuple[LiveInquiryReceipt, LiveInquiryReceipt, tuple[LiveAssessmentReceipt, ...]]:
    initial = client.request(LiveInquiryReceipt, "/inquiries", inquiry)
    draft = LiveAssessmentSpec(
        inquiry_id=initial.inquiry_id,
        anchor_id=inquiry.anchor_ids[0],
        frame_id=inquiry.frame_ids[0],
        assessor=ASSESSOR,
        rationale="The selected passage reports improvement after treatment and supplies timing.",
        applicability="applicable",
        observations=(LiveAssessmentObservation(position_key=POSITION, state="not_observed"),),
    )
    authored = client.request(LiveAssessmentReceipt, "/assessments", draft)
    request = client.request(
        LiveAssessmentReceipt,
        "/reviews",
        LiveAssessmentReview(
            inquiry_id=initial.inquiry_id,
            assessment_id=authored.assessment_id,
            reviewer=REVIEWER,
            status="changes_requested",
            note="Check the follow-up for a named alternative explanation.",
        ),
    )
    successor = client.request(
        LiveInquiryReceipt,
        "/inquiry-passage-revisions",
        LiveInquiryPassageRevision(inquiry_id=initial.inquiry_id, anchor_id=context_id),
    )
    revision = LiveAssessmentRevision(
        **draft.model_dump(exclude={"inquiry_id", "rationale", "observations", "claim"}),
        inquiry_id=successor.inquiry_id,
        assessment_id=request.assessment_id,
        rationale=(
            "The follow-up names natural recovery as a possibility. "
            "Causal identification remains open."
        ),
        claim=LiveAssessmentClaim(
            speaker="Synthetic trial note", claim_type="empirical", attribution="author"
        ),
        observations=(
            LiveAssessmentObservation(
                position_key=POSITION,
                state="observed",
                citations=(LiveAssessmentCitation(anchor_id=context_id, relation="contextual"),),
            ),
        ),
    )
    revised = client.request(LiveAssessmentReceipt, "/assessment-revisions", revision)
    approved = client.request(
        LiveAssessmentReceipt,
        "/reviews",
        LiveAssessmentReview(
            inquiry_id=successor.inquiry_id,
            assessment_id=revised.assessment_id,
            reviewer=REVIEWER,
            status="approved",
            note=FINAL_NOTE,
        ),
    )
    return initial, successor, (authored, request, revised, approved)


def _verify_history(
    context: LiveAssessmentContext,
    stages: tuple[LiveAssessmentReceipt, ...],
    follow_up: Hash,
) -> None:
    transitions = ("unreviewed", "changes_requested", "unreviewed", "approved")
    _require(
        tuple(stage.assessment.review.status for stage in stages) == transitions,
        "Review states differ",
    )
    expected_edges = tuple(stage.assessment_id for stage in stages[:-1])
    _require(
        tuple(stage.assessment.revision_of for stage in stages[1:]) == expected_edges,
        "Review edges differ",
    )
    _require(
        tuple(row.assessment_id for row in context.current) == (stages[-1].assessment_id,),
        "Current head differs",
    )
    _require(
        {row.assessment_id for row in context.historical} == set(expected_edges), "History differs"
    )
    _require(
        len({(stage.assessment.anchor_id, stage.assessment.frame_id) for stage in stages}) == 1,
        "Target or frame changed",
    )
    a1, r1, a2, r2 = (stage.assessment for stage in stages)
    _require(
        a1.observations == r1.observations and a2.observations == r2.observations,
        "A review changed observations",
    )
    _require(
        a1.run_id == r1.run_id and a2.run_id == r2.run_id and a1.run_id != a2.run_id,
        "Expected a new run only for revision",
    )
    _require(
        tuple((item.position_key, item.state) for item in (*a1.observations, *a2.observations))
        == ((POSITION, "not_observed"), (POSITION, "observed")),
        "The scoped observation did not change as expected",
    )
    claim = context.current[0].claim
    _require(
        claim is not None and claim.anchor_id == a1.anchor_id and claim.claim_type == "empirical",
        "Claim attribution does not bind the original passage",
    )
    citations = tuple(
        (item.anchor_id, item.relation, item.citation_eligibility)
        for item in context.current[0].citations
    )
    _require(citations == ((follow_up, "contextual", "verified"),), "Final evidence differs")


def _scope_report(store: Store, viewed: Hash, labels: dict[Hash, str]) -> dict:
    """Describe one inquiry after the approval: every cell, its origin and its witnesses."""
    inspection = inspect_inquiry(store, viewed)
    cells = []
    for cell in inspection.cells:
        scope = next(
            (item for item in cell.scopes if item.assessment_id == cell.current_assessment_id),
            None,
        )
        current = next(
            (item for item in cell.assessments if item.assessment_id == cell.current_assessment_id),
            None,
        )
        cells.append(
            {
                "target": labels[cell.anchor_id],
                "position": cell.position_key,
                "status": cell.status,
                "citation_eligibility": cell.citation_eligibility,
                "current_assessment": labels.get(cell.current_assessment_id or ""),
                "review": current.review.status if current else None,
                "origin_inquiry": labels.get(scope.origin_inquiry_id or "") if scope else None,
                "projection": scope.projection if scope else None,
                "evidence": [labels[item] for item in scope.evidence_anchor_ids] if scope else [],
                "evidence_outside_selection": [
                    labels[item] for item in scope.evidence_outside_selection
                ]
                if scope
                else [],
                "witness_for": [labels[item] for item in cell.witness_for],
                "passage_status": cell.passage_status,
                "retained_assessments": [labels[item] for item in cell.assessment_ids],
            }
        )
    return {
        "viewed_inquiry": labels[viewed],
        "selected_anchors": [labels[item] for item in inspection.inquiry.anchor_ids],
        "cells": cells,
        "coverage": [
            {
                "position": row.position_key,
                "unit": row.unit,
                "selected_anchors": row.selected_anchors,
                "numerator": row.numerator,
                "denominator": row.denominator,
                "coverage": row.coverage,
                "withheld": row.withheld,
                "contributing": [labels[item] for item in row.contributing_anchor_ids],
                "exclusions": {item.status: item.count for item in row.exclusions},
                "projected": [labels[item] for item in row.projected_anchor_ids],
                "outside_selection_witnesses": [
                    labels[item] for item in row.outside_selection_witnesses
                ],
            }
            for row in inspection.coverage
        ],
        "passage_coverage": [
            {
                "position": row.position_key,
                "unit": row.unit,
                "selected_anchors": row.selected_anchors,
                "numerator": row.numerator,
                "denominator": row.denominator,
                "coverage": row.coverage,
                "withheld": row.withheld,
                "observed": [labels[item] for item in row.observed_anchor_ids],
                "cited_witnesses": [labels[item] for item in row.cited_witness_anchor_ids],
                "exclusions": {item.status: item.count for item in row.exclusions},
                "outside_selection_witnesses": [
                    labels[item] for item in row.outside_selection_witnesses
                ],
            }
            for row in inspection.passage_coverage
        ],
    }


def _verify_scope(reports: tuple[dict, dict]) -> None:
    """Check the reading each inquiry shows once the revised assessment is approved."""
    earlier, later = (
        {(cell["target"], cell["position"]): cell for cell in report["cells"]} for report in reports
    )
    projected = earlier["q1", POSITION]
    _require(
        (projected["status"], projected["projection"], projected["origin_inquiry"])
        == ("observed", "projected", "I2"),
        "The earlier inquiry should show the approved successor as a projection from I2",
    )
    _require(
        projected["evidence_outside_selection"] == ["q2"],
        "The earlier inquiry should name q2 as a witness outside its selection",
    )
    (original,) = (item for item in reports[0]["coverage"] if item["position"] == POSITION)
    _require(
        (original["numerator"], original["denominator"], original["exclusions"]) == (1, 1, {}),
        "The earlier coverage row should count its one selected target and exclude nothing",
    )
    target, follow_up = later["q1", POSITION], later["q2", POSITION]
    _require(
        (target["status"], target["projection"], target["evidence_outside_selection"])
        == ("observed", "authored_here", []),
        "The successor inquiry should show its own assessment with the witness selected",
    )
    _require(follow_up["status"] == "no_assessment", "q2 itself carries no assessment")
    _require(follow_up["witness_for"] == ["q1"], "q2 should be marked as the witness for q1")
    _require(target["witness_for"] == [], "q1 is a target and no passage's witness")
    _require(
        (projected["passage_status"], target["passage_status"], follow_up["passage_status"])
        == ("via_witness", "via_witness", "observed"),
        "Per passage, q1 is observed only through its witness and q2 carries the observation",
    )
    earlier_row, later_row = (
        next(item for item in report["passage_coverage"] if item["position"] == POSITION)
        for report in reports
    )
    _require(
        (earlier_row["denominator"], earlier_row["withheld"]) == (0, "zero_denominator")
        and earlier_row["outside_selection_witnesses"] == ["q2"],
        "Per passage, the earlier inquiry holds no passage that carries the observation",
    )
    _require(
        (later_row["numerator"], later_row["denominator"], later_row["observed"]) == (1, 1, ["q2"])
        and later_row["exclusions"] == {"via_witness": 1},
        "Per passage, the successor inquiry counts q2 and excludes q1 as via_witness",
    )
    (row,) = (item for item in reports[1]["coverage"] if item["position"] == POSITION)
    _require(
        (row["numerator"], row["denominator"], row["selected_anchors"], row["exclusions"])
        == (1, 1, 2, {"no_assessment": 1}),
        "The successor coverage row should count one assessed target of two selected anchors",
    )


def run(workspace: Path) -> dict:
    """Replay the worked inquiry in a fresh workspace and return its JSON receipt."""
    store = Store(workspace)
    frame = Frame.model_validate_json((FIXTURES / "trial-frame.json").read_bytes())
    frame_id = put_record(frame, store)
    source = (FIXTURES / "worked-inquiry.txt").read_bytes()
    with create_live_server(store, write=True) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            client = _AuthoringClient(server)
            document_id, target, follow_up = _retain_passages(client, source)
            inquiry = InquirySpec(
                key="worked-inquiry",
                version=1,
                name="A reported possibility",
                question="Does the retained material name natural recovery as a possibility?",
                definition="Inspect the trial note and follow-up within one causal frame.",
                scope=frame.scope,
                document_ids=(document_id,),
                anchor_ids=(target.anchor_id,),
                frame_ids=(frame_id,),
                rationale="Keep the wording question separate from causal identification.",
            )
            initial, successor, stages = _record_review(client, inquiry, follow_up.anchor_id)
            history = client.request(
                LiveAssessmentContext,
                f"/assessment-context/{successor.inquiry_id}"
                f"?anchor_id={target.anchor_id}&frame_id={frame_id}",
            )
        finally:
            server.shutdown()
            thread.join(timeout=5)
            _require(not thread.is_alive(), "The synthetic service did not stop")
    _verify_history(history, stages, follow_up.anchor_id)
    retained = store.get_record(initial.inquiry_id, InquiryObject)
    _require(retained.anchor_ids == (target.anchor_id,), "Earlier selection changed")
    _require(successor.inquiry.revision_of == initial.inquiry_id, "Inquiry lineage differs")
    _require(
        successor.inquiry.anchor_ids == (target.anchor_id, follow_up.anchor_id),
        "Successor selection differs",
    )
    _require(not verify_workspace(store), "Semantic workspace verification failed")
    anchors = []
    for saved in (target, follow_up):
        quote = resolve_anchor(store, saved.anchor_id)
        _require(quote == saved.anchor.exact, "Retained quotation differs from source replay")
        anchors.append(
            {
                "anchor_id": saved.anchor_id,
                "start": saved.anchor.start,
                "end": saved.anchor.end,
                "exact": quote,
                "quote_sha256": sha256(quote.encode()).hexdigest(),
            }
        )
    labels = {
        target.anchor_id: "q1",
        follow_up.anchor_id: "q2",
        initial.inquiry_id: "I1",
        successor.inquiry_id: "I2",
        **dict(zip((row.assessment_id for row in stages), ("A1", "R1", "A2", "R2"), strict=True)),
    }
    scope_reports = (
        _scope_report(store, initial.inquiry_id, labels),
        _scope_report(store, successor.inquiry_id, labels),
    )
    _verify_scope(scope_reports)
    return {
        "example": "synthetic worked inquiry",
        "workspace_verified": True,
        "source_sha256": sha256(source).hexdigest(),
        "document_id": document_id,
        "frame_id": frame_id,
        "anchors": anchors,
        "inquiry_ids": [initial.inquiry_id, successor.inquiry_id],
        "assessments": [
            {
                "id": row.assessment_id,
                "prior": row.assessment.revision_of,
                "run_id": row.assessment.run_id,
                "observation": row.assessment.observations[0].state,
                "review": row.assessment.review.status,
            }
            for row in stages
        ],
        "final_citations": [row.model_dump(mode="json") for row in history.current[0].citations],
        "approved_wording": FINAL_NOTE,
        "scope_reports_after_approval": list(scope_reports),
    }


def main() -> None:
    """Run the example in a temporary or explicitly supplied fresh workspace."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, help="Retain records at a fresh workspace path")
    args = parser.parse_args()
    if args.workspace is None:
        with TemporaryDirectory(prefix="folio-worked-inquiry-") as root:
            result = run(Path(root).resolve() / "workspace")
    else:
        args.workspace.mkdir()
        result = run(args.workspace.resolve())
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
