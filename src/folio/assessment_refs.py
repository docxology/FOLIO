"""Cross-record integrity for sources, frames, claims, runs, and assessments."""

from collections.abc import Mapping
from typing import Final, assert_never

from folio.action_models import InquiryAction, InquiryActionOutcome
from folio.assessment import Assessment, Claim, Evidence, Policy, Run
from folio.contracts import FolioError, Hash, Record, record_id
from folio.inquiry_models import InquiryObject
from folio.ontology import Frame, validate_frame_revision
from folio.source import Anchor, Document

_TARGET_TOLERANCE: Final = 1e-9


def revision_parent(record: Record) -> Hash | None:
    """Expose revision lineage only for record kinds that declare it."""
    match record:
        case (
            Document()
            | Frame()
            | Assessment()
            | InquiryObject()
            | InquiryAction()
            | InquiryActionOutcome()
        ):
            return record.revision_of
        case Record():
            return None
        case _:
            assert_never(record)


def _lineage_failures(record: Record, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    visited = {record_id(record)}
    current = record
    while (parent_id := revision_parent(current)) is not None:
        if parent_id in visited:
            return ("revision lineage contains a cycle",)
        visited.add(parent_id)
        parent = records.get(parent_id)
        if parent is None:
            return ("revision predecessor is missing",)
        if type(parent) is not type(current):
            return ("revision predecessor has the wrong kind",)
        current = parent
    return ()


def _kind(value: Record | None, expected: type[Record], label: str) -> tuple[str, ...]:
    match value:
        case Record() if type(value) is expected:
            return ()
        case Record() | None:
            return (f"{label} is missing or has the wrong kind",)
        case _:
            assert_never(value)


def _anchor_failures(anchor_id: Hash, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    anchor = records.get(anchor_id)
    match anchor:
        case Anchor():
            return _kind(records.get(anchor.document_id), Document, "anchor document")
        case Record() | None:
            return ("anchor is missing or has the wrong kind",)
        case _:
            assert_never(anchor)


def _evidence_failures(evidence: Evidence, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    failures = list(_kind(records.get(evidence.claim_id), Claim, "evidence claim"))
    if evidence.document_id is not None:
        failures.extend(_kind(records.get(evidence.document_id), Document, "evidence document"))
    if evidence.anchor_id is not None:
        failures.extend(_anchor_failures(evidence.anchor_id, records))
        anchor = records.get(evidence.anchor_id)
        match anchor:
            case Anchor():
                if evidence.document_id is not None and anchor.document_id != evidence.document_id:
                    failures.append("evidence anchor belongs to a different document")
            case Record() | None:
                pass
            case _:
                assert_never(anchor)
    return tuple(failures)


def assessment_inputs(assessment: Assessment) -> frozenset[Hash]:
    """Return the exact direct semantic inputs assessed by one run."""
    inputs = {assessment.anchor_id, assessment.frame_id}
    if assessment.claim_id is not None:
        inputs.add(assessment.claim_id)
    inputs.update(
        evidence_id for item in assessment.observations for evidence_id in item.evidence_ids
    )
    return frozenset(inputs)


def _frame_failures(item: Assessment, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    frame = records.get(item.frame_id)
    failures = list(_kind(frame, Frame, "assessment frame"))
    match frame:
        case Frame():
            if frame.rubric_version != item.rubric_version:
                failures.append("assessment rubric does not match its frame")
            if not {value.position_key for value in item.observations} <= {
                position.key for position in frame.positions
            }:
                failures.append("assessment contains an unknown frame position")
        case Record() | None:
            pass
        case _:
            assert_never(frame)
    return tuple(failures)


def _run_input_failures(run: Run, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    return tuple("run input is missing" for identity in run.input_ids if identity not in records)


def _claim_run_failures(item: Assessment, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    run = records.get(item.run_id)
    failures = list(_kind(run, Run, "assessment run"))
    match run:
        case Run():
            failures.extend(_run_input_failures(run, records))
            if frozenset(run.input_ids) != assessment_inputs(item):
                failures.append("run must record the exact assessment input IDs")
        case Record() | None:
            pass
        case _:
            assert_never(run)
    if item.claim_id is not None:
        claim = records.get(item.claim_id)
        failures.extend(_kind(claim, Claim, "assessment claim"))
        match claim:
            case Claim():
                if claim.anchor_id != item.anchor_id:
                    failures.append("assessment and claim must use the same anchor")
            case Record() | None:
                pass
            case _:
                assert_never(claim)
    return tuple(failures)


def _assessment_evidence(item: Assessment, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    failures: list[str] = []
    for observation in item.observations:
        for evidence_id in observation.evidence_ids:
            evidence = records.get(evidence_id)
            failures.extend(_kind(evidence, Evidence, "assessment evidence"))
            match evidence:
                case Evidence():
                    if evidence.claim_id != item.claim_id:
                        failures.append("assessment evidence refers to a different claim")
                    failures.extend(_evidence_failures(evidence, records))
                case Record() | None:
                    pass
                case _:
                    assert_never(evidence)
    return tuple(failures)


def _assessment_revision(item: Assessment, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    if item.revision_of is None:
        return ()
    previous = records.get(item.revision_of)
    match previous:
        case Assessment():
            old, new = records.get(previous.frame_id), records.get(item.frame_id)
            match old:
                case Frame():
                    match new:
                        case Frame():
                            return (
                                ()
                                if old.key == new.key
                                else ("assessment revisions must retain the frame key",)
                            )
                        case Record() | None:
                            return ("assessment revision frame is unavailable",)
                        case _:
                            assert_never(new)
                case Record() | None:
                    return ("assessment revision frame is unavailable",)
                case _:
                    assert_never(old)
        case Record() | None:
            return ("assessment predecessor is missing or has the wrong kind",)
        case _:
            assert_never(previous)


def _policy_failures(policy: Policy, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    frame = records.get(policy.frame_id)
    failures = list(_kind(frame, Frame, "policy frame"))
    match frame:
        case Frame():
            if not {target.position_key for target in policy.targets} <= {
                position.key for position in frame.positions
            }:
                failures.append("policy contains an unknown frame position")
            match policy.metric:
                case "attention_share":
                    if not (frame.exclusive and frame.exhaustive):
                        failures.append("attention_share requires an exclusive exhaustive frame")
                    if abs(sum(target.value for target in policy.targets) - 1) > _TARGET_TOLERANCE:
                        failures.append("attention_share targets must sum to one")
                case "position_coverage":
                    pass
                case _:
                    assert_never(policy.metric)
        case Record() | None:
            pass
        case _:
            assert_never(frame)
    for document_id in policy.document_ids:
        failures.extend(_kind(records.get(document_id), Document, "policy document"))
    return tuple(failures)


def _frame_revision_failures(frame: Frame, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    try:
        validate_frame_revision(frame, records)
    except FolioError as error:
        return (str(error),)
    return ()


def validate_references(record: Record, records: Mapping[Hash, Record]) -> tuple[str, ...]:
    """Check references by kind while retaining all independent failures."""
    failures = list(_lineage_failures(record, records))
    match record:
        case Anchor():
            failures.extend(_kind(records.get(record.document_id), Document, "anchor document"))
        case Frame():
            failures.extend(_frame_revision_failures(record, records))
        case Claim():
            failures.extend(_anchor_failures(record.anchor_id, records))
        case Evidence():
            failures.extend(_evidence_failures(record, records))
        case Run():
            failures.extend(_run_input_failures(record, records))
        case Assessment():
            failures.extend(_anchor_failures(record.anchor_id, records))
            for check in (
                _frame_failures,
                _claim_run_failures,
                _assessment_evidence,
                _assessment_revision,
            ):
                failures.extend(check(record, records))
        case Policy():
            failures.extend(_policy_failures(record, records))
        case Record():
            pass
        case _:
            assert_never(record)
    return tuple(dict.fromkeys(failures))


reference_failures = validate_references
