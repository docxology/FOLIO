"""Inquiry cells name the authoring inquiry, outside witnesses and every coverage exclusion."""

import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import BaseModel

from folio.assessment import Assessment, Claim, Evidence, Observation, Run, State
from folio.contracts import Hash
from folio.inquiry import create_inquiry
from folio.inquiry_models import InquiryObject, InquirySpec
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import InquiryInspection
from folio.operator_analytics import build_operator_analytics
from folio.records import put_records
from folio.source import ingest, make_anchor
from folio.storage import Store
from tests.domain_fixtures import AUTHORED_AT, frame

_WORDS = ("alpha", "bravo", "delta", "gamma", "omega")


def _five_anchor_inquiry(path: Path) -> tuple[Store, InquirySpec]:
    store = Store(path / "workspace")
    source = path / "words.txt"
    _ = source.write_text(" ".join(_WORDS), encoding="utf-8")
    document_id, _ = ingest(source, store)
    anchors = tuple(
        make_anchor(store, document_id, index * 6, index * 6 + 5)[0] for index in range(len(_WORDS))
    )
    item = frame(positions=("a",))
    return store, InquirySpec(
        key="coverage",
        version=1,
        name="coverage example",
        question="Which selected passages were assessed?",
        definition="Five selected anchors and one position",
        scope=item.scope,
        document_ids=(document_id,),
        anchor_ids=anchors,
        frame_ids=(store.put_record(item),),
        rationale="exercise every denominator class",
    )


def _assess(store: Store, spec: InquirySpec, anchor: Hash, state: State) -> Hash:
    run = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(anchor, spec.frame_ids[0]),
    )
    return store.put_record(
        Assessment(
            anchor_id=anchor,
            frame_id=spec.frame_ids[0],
            run_id=store.put_record(run),
            rubric_version="1",
            applicability="applicable",
            observations=(Observation(position_key="a", state=state),),
        )
    )


def _inspect(
    store: Store, spec: InquirySpec, states: tuple[State | None, ...]
) -> InquiryInspection:
    for anchor, state in zip(spec.anchor_ids, states, strict=True):
        if state is not None:
            _ = _assess(store, spec, anchor, state)
    identity, _ = create_inquiry(store, spec)
    return inspect_inquiry(store, identity)


def _assess_with_citations(
    store: Store, spec: InquirySpec, target: Hash, evidence: tuple[Evidence, ...]
) -> Hash:
    evidence_ids = put_records(evidence, store)
    claim_id = evidence[0].claim_id
    run = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(target, spec.frame_ids[0], claim_id, *evidence_ids),
    )
    return put_records(
        (
            Assessment(
                anchor_id=target,
                claim_id=claim_id,
                frame_id=spec.frame_ids[0],
                run_id=store.put_record(run),
                rubric_version="1",
                applicability="applicable",
                observations=(
                    Observation(position_key="a", state="observed", evidence_ids=evidence_ids),
                ),
            ),
        ),
        store,
    )[0]


def test_passage_coverage_retains_conflict_and_distinguishes_challenge_citations(
    tmp_path: Path,
) -> None:
    store, spec = _five_anchor_inquiry(tmp_path)
    target, conflicted, challenger, challenged, _ = spec.anchor_ids
    claim_id = store.put_record(Claim(anchor_id=target, claim_type="empirical", speaker="reader"))
    evidence = tuple(
        Evidence(claim_id=claim_id, anchor_id=anchor, locator="exact passage", relation="support")
        for anchor in (target, conflicted)
    )
    _ = _assess_with_citations(store, spec, target, evidence)
    challenge_claim_id = store.put_record(
        Claim(anchor_id=challenger, claim_type="empirical", speaker="reader")
    )
    _ = _assess_with_citations(
        store,
        spec,
        challenger,
        (
            Evidence(
                claim_id=challenge_claim_id,
                anchor_id=challenged,
                locator="exact passage",
                relation="challenge",
            ),
        ),
    )
    inspection = _inspect(store, spec, (None, "conflicting", None, "observed", None))
    cells = {cell.anchor_id: cell for cell in inspection.cells}
    assert cells[target].passage_status == "observed"
    assert cells[conflicted].passage_status == "conflicting"
    assert cells[challenged].witness_for == (challenger,)
    (row,) = inspection.passage_coverage
    assert (row.numerator, row.denominator, row.withheld) == (3, 4, "conflicting")
    assert row.cited_witness_anchor_ids == ()


def test_passage_coverage_limits_outside_witnesses_to_observation_evidence(tmp_path: Path) -> None:
    store, spec = _five_anchor_inquiry(tmp_path)
    target, supporting, challenging, *_ = spec.anchor_ids
    claim_id = store.put_record(Claim(anchor_id=target, claim_type="empirical", speaker="reader"))
    _ = _assess_with_citations(
        store,
        spec,
        target,
        (
            Evidence(
                claim_id=claim_id, anchor_id=supporting, locator="support", relation="support"
            ),
            Evidence(
                claim_id=claim_id, anchor_id=challenging, locator="challenge", relation="challenge"
            ),
        ),
    )
    focused = spec.model_copy(update={"anchor_ids": (target,)})
    identity, _ = create_inquiry(store, focused)

    inspection = inspect_inquiry(store, identity)

    assert inspection.coverage[0].outside_selection_witnesses == (supporting, challenging)
    assert inspection.passage_coverage[0].outside_selection_witnesses == (supporting,)
    assert inspection.cells[0].passage_status == "via_witness"


def test_passage_coverage_requires_a_usable_selected_source(tmp_path: Path) -> None:
    store, spec = _five_anchor_inquiry(tmp_path)
    external = tmp_path / "external.txt"
    _ = external.write_text("external passage", encoding="utf-8")
    document, _ = ingest(external, store)
    target = spec.anchor_ids[0]
    witness, _ = make_anchor(store, document, 0, 8)
    claim_id = store.put_record(Claim(anchor_id=target, claim_type="empirical", speaker="reader"))
    _ = _assess_with_citations(
        store, spec, target, (Evidence(claim_id=claim_id, anchor_id=witness, locator="external"),)
    )
    # Exercise inspection of a retained inquiry whose membership bypassed semantic validation.
    malformed = InquiryObject.model_validate(spec.model_dump() | {"anchor_ids": (target, witness)})
    identity = store.put_record(malformed)

    inspection = inspect_inquiry(store, identity)

    assert inspection.cells[1].source_available is False
    assert inspection.passage_coverage[0].observed_anchor_ids == ()


def test_coverage_row_counts_two_of_three_and_names_both_exclusions(tmp_path: Path) -> None:
    # Given two observed, one examined and not observed, one unassessed and one inapplicable
    store, spec = _five_anchor_inquiry(tmp_path)
    states: tuple[State | None, ...] = (
        "observed",
        "observed",
        "not_observed",
        None,
        "not_applicable",
    )
    # When
    result = _inspect(store, spec, states)
    # Then
    (row,) = result.coverage
    assert (row.numerator, row.denominator, row.selected_anchors) == (2, 3, 5)
    assert row.coverage == pytest.approx(2 / 3)
    assert row.withheld is None
    assert row.contributing_anchor_ids == spec.anchor_ids[:3]
    assert {item.status: item.count for item in row.exclusions} == {
        "no_assessment": 1,
        "not_applicable": 1,
    }
    assert row.unit == "current_assessment_of_target"


def test_passage_rows_repeat_target_rows_when_no_judgment_cites_another_passage(
    tmp_path: Path,
) -> None:
    # Given judgments that each rest on their own target and cite no other passage
    store, spec = _five_anchor_inquiry(tmp_path)
    # When
    result = _inspect(store, spec, ("observed", "observed", "not_observed", None, "abstained"))
    # Then the per-passage reading equals the per-target reading for every cell and row
    assert all(cell.passage_status == cell.status for cell in result.cells)
    (target,) = result.coverage
    (passage,) = result.passage_coverage
    assert (passage.numerator, passage.denominator, passage.coverage) == (
        target.numerator,
        target.denominator,
        target.coverage,
    )
    assert passage.cited_witness_anchor_ids == ()
    assert passage.unit == "passage_carrying_the_observation"


def test_coverage_row_withholds_the_ratio_for_an_explicit_conflict(tmp_path: Path) -> None:
    # Given
    store, spec = _five_anchor_inquiry(tmp_path)
    # When
    result = _inspect(store, spec, ("observed", "conflicting", "not_observed", None, None))
    # Then
    (row,) = result.coverage
    assert (row.numerator, row.denominator, row.coverage) == (1, 3, None)
    assert row.withheld == "conflicting"


def test_coverage_row_reports_a_zero_denominator_as_undefined(tmp_path: Path) -> None:
    # Given
    store, spec = _five_anchor_inquiry(tmp_path)
    # When
    result = _inspect(store, spec, ("abstained", "not_assessed", None, None, None))
    # Then
    (row,) = result.coverage
    assert (row.numerator, row.denominator, row.coverage) == (0, 0, None)
    assert row.withheld == "zero_denominator"
    assert {item.status: item.count for item in row.exclusions} == {
        "abstained": 1,
        "no_assessment": 3,
        "not_assessed": 1,
    }


def test_coverage_row_excludes_an_anchor_whose_parallel_assessments_disagree(
    tmp_path: Path,
) -> None:
    # Given two current assessments of one anchor that reach different results
    store, spec = _five_anchor_inquiry(tmp_path)
    _ = _assess(store, spec, spec.anchor_ids[0], "not_observed")
    # When
    result = _inspect(store, spec, ("observed", "observed", None, None, None))
    # Then the disagreement is computed as ambiguous and the anchor leaves the denominator
    assert result.cells[0].status == "ambiguous"
    assert result.cells[0].current_assessment_id is None
    (row,) = result.coverage
    (summary,) = result.report.summaries
    assert (row.numerator, row.denominator, row.withheld) == (1, 1, None)
    assert {item.status: item.count for item in row.exclusions} == {
        "ambiguous": 1,
        "no_assessment": 3,
    }
    assert row.denominator == summary.assessed_anchors
    assert row.coverage == summary.position_coverage


@pytest.mark.parametrize(
    "states",
    [
        ("observed", "observed", "not_observed", None, "not_applicable"),
        ("observed", "conflicting", "not_observed", None, None),
        ("abstained", "not_assessed", None, None, None),
        ("not_observed", "not_observed", "not_observed", "not_observed", "not_observed"),
    ],
)
def test_coverage_rows_agree_with_the_position_summary(
    tmp_path: Path, states: tuple[State | None, ...]
) -> None:
    # Given
    store, spec = _five_anchor_inquiry(tmp_path)
    # When
    result = _inspect(store, spec, states)
    # Then
    (row,) = result.coverage
    (summary,) = result.report.summaries
    assert row.denominator == summary.assessed_anchors
    assert row.coverage == summary.position_coverage


def test_scope_of_a_run_without_a_recorded_inquiry_is_unknown(tmp_path: Path) -> None:
    # Given an assessment whose run names no authoring inquiry
    store, spec = _five_anchor_inquiry(tmp_path)
    # When
    result = _inspect(store, spec, ("observed", None, None, None, None))
    # Then the viewed inquiry is never credited with authorship it cannot show
    first = result.cells[0]
    (scope,) = first.scopes
    assert first.current_assessment_id == scope.assessment_id
    assert (scope.projection, scope.origin_inquiry_id) == ("origin_unknown", None)
    assert result.coverage[0].origin_unknown_anchor_ids == spec.anchor_ids[:1]
    assert result.cells[1].scopes == ()
    # And the operator projection carries the same label, with none for an unassessed cell
    labelled, unassessed = build_operator_analytics(result).cells[:2]
    assert (labelled.projection, labelled.outside_witness_ids) == ("origin_unknown", ())
    assert unassessed.projection is None


class _Cell(BaseModel):
    target: str
    position: str
    status: str
    projection: str | None
    origin_inquiry: str | None
    evidence_outside_selection: tuple[str, ...]
    witness_for: tuple[str, ...]
    passage_status: str


class _ScopeReport(BaseModel):
    viewed_inquiry: str
    selected_anchors: tuple[str, ...]
    cells: tuple[_Cell, ...]

    def recovery(self, target: str) -> _Cell:
        (cell,) = (
            item for item in self.cells if (item.target, item.position) == (target, "recovery")
        )
        return cell


class _Receipt(BaseModel):
    workspace_verified: bool
    inquiry_ids: tuple[str, str]
    scope_reports_after_approval: tuple[_ScopeReport, _ScopeReport]


def test_worked_example_shows_the_projection_into_the_earlier_inquiry(tmp_path: Path) -> None:
    # Given the manuscript's two-passage revision, replayed through the loopback API
    example = Path(__file__).parents[1] / "examples" / "worked_inquiry.py"
    # When
    completed = subprocess.run(  # noqa: S603
        [sys.executable, str(example), "--workspace", str(tmp_path / "workspace")],
        capture_output=True,
        check=True,
        timeout=60,
    )
    receipt = _Receipt.model_validate_json(completed.stdout)
    earlier, later = receipt.scope_reports_after_approval
    # Then the earlier inquiry keeps its membership and labels the later judgment as projected
    assert receipt.workspace_verified
    assert (earlier.viewed_inquiry, earlier.selected_anchors) == ("I1", ("q1",))
    projected = earlier.recovery("q1")
    assert (projected.status, projected.projection, projected.origin_inquiry) == (
        "observed",
        "projected",
        "I2",
    )
    assert projected.evidence_outside_selection == ("q2",)
    # And the authoring inquiry selects the witness and leaves it unassessed
    assert (later.viewed_inquiry, later.selected_anchors) == ("I2", ("q1", "q2"))
    assert later.recovery("q1").projection == "authored_here"
    assert later.recovery("q1").evidence_outside_selection == ()
    assert later.recovery("q2").status == "no_assessment"
    assert later.recovery("q2").witness_for == ("q1",)
    assert later.recovery("q1").witness_for == ()
    assert earlier.recovery("q1").witness_for == ()
    # And per passage, q2 carries the observation while q1 is observed only through it
    assert later.recovery("q2").passage_status == "observed"
    assert later.recovery("q1").passage_status == "via_witness"
    assert earlier.recovery("q1").passage_status == "via_witness"
    # And the dashboards' projection of the earlier inquiry carries the same labels
    store = Store(tmp_path / "workspace")
    cells = build_operator_analytics(inspect_inquiry(store, receipt.inquiry_ids[0])).cells
    (cell,) = (item for item in cells if item.position_key == "recovery")
    assert (cell.projection, cell.origin_inquiry_id) == ("projected", receipt.inquiry_ids[1])
    assert len(cell.outside_witness_ids) == 1
    # And the authoring inquiry's coverage row names the selected witness passage
    authored = inspect_inquiry(store, receipt.inquiry_ids[1])
    (row,) = (item for item in authored.coverage if item.position_key == "recovery")
    (witness,) = row.selected_witness_anchor_ids
    assert witness not in row.contributing_anchor_ids
    assert row.outside_selection_witnesses == ()
    (passages,) = (item for item in authored.passage_coverage if item.position_key == "recovery")
    assert (passages.numerator, passages.denominator) == (1, 1)
    assert passages.observed_anchor_ids == passages.cited_witness_anchor_ids == (witness,)
    assert {item.status: item.count for item in passages.exclusions} == {"via_witness": 1}
    (original,) = (
        item
        for item in inspect_inquiry(store, receipt.inquiry_ids[0]).passage_coverage
        if item.position_key == "recovery"
    )
    assert (original.denominator, original.withheld) == (0, "zero_denominator")
    assert original.outside_selection_witnesses == (witness,)
