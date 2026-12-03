"""Replay an inquiry's declared comparisons and its current exact assessment links."""

import json
import re
from collections.abc import Mapping
from time import monotonic
from typing import Final, Literal

from pydantic import ValidationError

from folio.assessment import Assessment, Evidence, Run
from folio.bounded_records import RECORD_READ_LIMITS, load_bounded_records
from folio.contracts import FolioError, Hash, Record
from folio.inquiry_models import InquiryObject
from folio.inquiry_report_models import INSPECTION_LIMITS
from folio.live_assessment import assessment_origin
from folio.live_search import LIVE_SOURCE_BUDGET
from folio.p3if_change_evidence import (
    P3IFChangeEvidence,
    P3IFChangeEvidenceRequest,
    P3IFChangeSource,
    read_json_value,
    replay_p3if_change_request,
)
from folio.p3if_library import P3IFImportMissingError
from folio.p3if_models import P3IFImport
from folio.record_types import AnyRecord
from folio.record_validation import RecordValidation
from folio.report_eligibility import EligibilityState
from folio.report_freshness import revision_states
from folio.source_models import Anchor
from folio.source_objects import ObjectReadBudgetError
from folio.source_verification import (
    SourceUnavailableError,
    SourceVerification,
    SourceVerificationDeadlineError,
)
from folio.storage import Store, digest_filename

_REPLAY_SECONDS: Final = 10.0
_MAX_RATIONALE: Final = 16_384
_MAX_BINDINGS: Final = 24
_MAX_ASSESSMENTS: Final = 256
_MAX_EVIDENCE_LINKS: Final = 2_000
_MAX_ISSUE_LENGTH: Final = 512
_PREFIX: Final = re.compile(
    r"P3IF (added|removed|modified) (framework|property|process|perspective|relationship) "
)
_IMPORTS: Final = re.compile(r" · before import ([0-9a-f]{64}) · after import ([0-9a-f]{64})\.")

type _BindingStatus = Literal["verified", "incomplete", "unavailable", "invalid"]
type _ReviewStatus = Literal["unreviewed", "approved", "rejected", "changes_requested"]
type _AuditReviewStatus = _ReviewStatus | Literal["no_assessments", "mixed", "unavailable"]


class P3IFInquiryAuditMissingError(FolioError):
    """The requested identity is absent or is not an inquiry."""


class P3IFInquiryAuditSide(Record):
    """Membership of one replayed document and its declaration, when present."""

    status: _BindingStatus
    anchor_id: Hash | None = None
    document_selected: bool


class P3IFInquiryAuditBinding(P3IFChangeEvidenceRequest):
    """One directional locator, followed by the independently replayed result."""

    change: Literal["added", "removed", "modified"]
    status: _BindingStatus
    evidence: P3IFChangeEvidence | None = None
    before: P3IFInquiryAuditSide | None = None
    after: P3IFInquiryAuditSide | None = None
    issues: tuple[str, ...] = ()


class P3IFInquiryAuditEvidence(Record):
    """A link referenced by an assessment with freshly observed citation integrity."""

    evidence_id: Hash
    anchor_id: Hash | None = None
    document_id: Hash | None = None
    relation: Literal["support", "challenge", "mixed", "contextual"] | None = None
    citation_integrity: EligibilityState


class P3IFInquiryAuditAssessment(Record):
    """A current exact-origin judgment with a separately observed citation result."""

    assessment_id: Hash
    anchor_id: Hash
    frame_id: Hash
    run_id: Hash
    review_status: _ReviewStatus
    citation_integrity: EligibilityState | Literal["no_citations"]
    evidence: tuple[P3IFInquiryAuditEvidence, ...]


class P3IFInquiryUnresolvedAssessment(Record):
    """A matching candidate whose exact origin or current review is unresolved."""

    assessment_id: Hash
    reason: Literal["run_unavailable", "run_invalid", "ambiguous_lineage"]


class P3IFInquiryAudit(Record):
    """A finite inquiry audit with independent comparison and review results."""

    inquiry_id: Hash
    status: _BindingStatus | Literal["unbound"]
    review_status: _AuditReviewStatus = "no_assessments"
    bindings: tuple[P3IFInquiryAuditBinding, ...] = ()
    assessments: tuple[P3IFInquiryAuditAssessment, ...] = ()
    unresolved_assessments: tuple[P3IFInquiryUnresolvedAssessment, ...] = ()
    issues: tuple[str, ...] = ()


def _locator(line: str) -> P3IFInquiryAuditBinding:
    prefix = _PREFIX.match(line)
    if prefix is not None and line.startswith('"', prefix.end()):
        event_id, end = read_json_value(line, prefix.end())
        imports = _IMPORTS.fullmatch(line, end)
        if imports is not None and isinstance(event_id, str):
            return P3IFInquiryAuditBinding.model_validate(
                {
                    "change": prefix[1],
                    "kind": prefix[2],
                    "event_id": event_id,
                    "before_import_id": imports[1],
                    "after_import_id": imports[2],
                    "status": "unavailable",
                }
            )
    message = "Malformed P3IF change locator"
    raise FolioError(message)


def _locators(rationale: str) -> tuple[tuple[P3IFInquiryAuditBinding, ...], tuple[str, ...]]:
    if len(rationale) > _MAX_RATIONALE:
        message = "Inquiry rationale exceeds the P3IF audit limit"
        raise ObjectReadBudgetError(message)
    bindings: dict[tuple[str, str, Hash, Hash], P3IFInquiryAuditBinding] = {}
    issues: list[str] = []
    count = 0
    for index, line in enumerate(rationale.split("\n"), start=1):
        prefix = _PREFIX.match(line)
        if not (
            (prefix is not None and line.startswith('"', prefix.end()))
            or (line.startswith("P3IF ") and " · before import " in line)
            or (line.startswith("P3IF ") and " · after import " in line)
        ):
            continue
        count += 1
        if count > _MAX_BINDINGS:
            message = "P3IF change locators exceed the audit limit"
            raise ObjectReadBudgetError(message)
        try:
            binding = _locator(line.removesuffix("\r"))
        except (FolioError, ValidationError, json.JSONDecodeError, RecursionError):
            issues.append(f"Malformed P3IF change locator on rationale line {index}")
            continue
        key = (binding.kind, binding.event_id, binding.before_import_id, binding.after_import_id)
        previous = bindings.get(key)
        if previous is None:
            bindings[key] = binding
        elif previous.change != binding.change:
            issues.append(f"Conflicting P3IF operation on rationale line {index}")
    return tuple(bindings.values()), tuple(issues)


def _binding_status(*states: _BindingStatus) -> _BindingStatus:
    priorities: tuple[_BindingStatus, ...] = ("invalid", "unavailable", "incomplete")
    for status in priorities:
        if status in states:
            return status
    return "verified"


def _side(
    source: P3IFChangeSource,
    inquiry: InquiryObject,
    records: Mapping[Hash, AnyRecord],
    verifier: RecordValidation,
) -> P3IFInquiryAuditSide:
    selected = source.document_id in inquiry.document_ids
    span = source.span
    if not selected or span is None:
        return P3IFInquiryAuditSide(
            status="verified" if selected else "incomplete", document_selected=selected
        )
    candidates: list[Hash] = []
    missing = False
    invalid = False
    for identity in inquiry.anchor_ids:
        anchor = records.get(identity)
        if anchor is None:
            missing = True
        elif not isinstance(anchor, Anchor):
            invalid = True
        elif (anchor.document_id, anchor.start, anchor.end) == (
            source.document_id,
            span.start,
            span.end,
        ):
            candidates.append(identity)
    if not candidates:
        return P3IFInquiryAuditSide(
            status="invalid" if invalid else "unavailable" if missing else "incomplete",
            document_selected=True,
        )
    observations = verifier.observe(tuple(candidates))
    for identity in candidates:
        if observations[identity].state == "verified":
            return P3IFInquiryAuditSide(
                status="verified", anchor_id=identity, document_selected=True
            )
    return P3IFInquiryAuditSide(
        status=(
            "invalid"
            if any(observations[identity].state == "mismatch" for identity in candidates)
            else "unavailable"
        ),
        document_selected=True,
    )


def _check_deadline(deadline: float) -> None:
    if monotonic() >= deadline:
        message = "P3IF inquiry audit reached its replay deadline"
        raise SourceVerificationDeadlineError(message)


def _issue(error: Exception) -> tuple[str]:
    if isinstance(error, OSError):
        return ("Required workspace material could not be read",)
    if isinstance(error, ValidationError):
        return ("A retained record failed schema validation",)
    return (str(error)[:_MAX_ISSUE_LENGTH],)


def _replay_binding(
    store: Store,
    locator: P3IFInquiryAuditBinding,
    records: Mapping[Hash, AnyRecord],
    deadline: float,
) -> P3IFInquiryAuditBinding:
    _check_deadline(deadline)
    for identity in (locator.before_import_id, locator.after_import_id):
        if identity in records and not isinstance(records[identity], P3IFImport):
            return locator.model_copy(
                update={"status": "invalid", "issues": ("Locator refers to a non-P3IF record",)}
            )
    try:
        evidence = replay_p3if_change_request(
            store,
            locator,
            retained=records,
            deadline=deadline,
        )
        _check_deadline(deadline)
    except (
        P3IFImportMissingError,
        SourceUnavailableError,
        SourceVerificationDeadlineError,
        ObjectReadBudgetError,
        OSError,
    ) as error:
        return locator.model_copy(update={"status": "unavailable", "issues": _issue(error)})
    except (FolioError, ValidationError) as error:
        return locator.model_copy(update={"status": "invalid", "issues": _issue(error)})
    return locator.model_copy(update={"evidence": evidence})


def _bind_selection(
    locator: P3IFInquiryAuditBinding,
    inquiry: InquiryObject,
    records: Mapping[Hash, AnyRecord],
    verifier: RecordValidation,
) -> P3IFInquiryAuditBinding:
    evidence = locator.evidence
    if evidence is None:
        return locator
    before = _side(evidence.before, inquiry, records, verifier)
    after = _side(evidence.after, inquiry, records, verifier)
    status = _binding_status(before.status, after.status)
    issues = tuple(
        f"{side.capitalize()} document or exact passage selection is {result.status}"
        for side, result in (("before", before), ("after", after))
        if result.status != "verified"
    )
    if locator.change != evidence.change:
        status = "invalid"
        issues = (*issues, "The rationale operation differs from the verified directional change")
    return locator.model_copy(
        update={
            "status": status,
            "evidence": evidence,
            "before": before,
            "after": after,
            "issues": issues,
        }
    )


def _review_candidates(
    inquiry_id: Hash,
    inquiry: InquiryObject,
    anchors: set[Hash],
    records: Mapping[Hash, AnyRecord],
) -> tuple[dict[Hash, Assessment], tuple[P3IFInquiryUnresolvedAssessment, ...]]:
    assessments = {
        identity: item for identity, item in records.items() if isinstance(item, Assessment)
    }
    candidates = {
        identity: item
        for identity, item in assessments.items()
        if item.anchor_id in anchors and item.frame_id in inquiry.frame_ids
    }
    if not candidates:
        return {}, ()
    freshness = revision_states(assessments)
    heads: dict[Hash, Assessment] = {}
    unresolved: list[P3IFInquiryUnresolvedAssessment] = []
    for identity, item in candidates.items():
        if freshness[identity] == "stale":
            continue
        run = records.get(item.run_id)
        if run is None:
            reason = "run_unavailable"
        elif not isinstance(run, Run):
            reason = "run_invalid"
        elif assessment_origin(run) != inquiry_id:
            continue
        elif freshness[identity] == "ambiguous":
            reason = "ambiguous_lineage"
        else:
            heads[identity] = item
            continue
        unresolved.append(P3IFInquiryUnresolvedAssessment(assessment_id=identity, reason=reason))
    return heads, tuple(unresolved)


def _citations(
    assessment: Assessment,
    inquiry: InquiryObject,
    records: Mapping[Hash, AnyRecord],
    eligibility: Mapping[Hash, EligibilityState],
) -> tuple[P3IFInquiryAuditEvidence, ...]:
    ids = dict.fromkeys(
        evidence_id for item in assessment.observations for evidence_id in item.evidence_ids
    )
    evidence: list[P3IFInquiryAuditEvidence] = []
    for identity in ids:
        item = records.get(identity)
        state = eligibility[identity]
        if not isinstance(item, Evidence):
            evidence.append(
                P3IFInquiryAuditEvidence(
                    evidence_id=identity,
                    citation_integrity="unavailable" if item is None else "mismatch",
                )
            )
            continue
        anchor = records.get(item.anchor_id) if item.anchor_id is not None else None
        if (
            item.claim_id != assessment.claim_id
            or item.anchor_id not in inquiry.anchor_ids
            or item.document_id not in inquiry.document_ids
            or (
                state == "verified"
                and (not isinstance(anchor, Anchor) or anchor.document_id != item.document_id)
            )
        ):
            state = "mismatch"
        evidence.append(
            P3IFInquiryAuditEvidence(
                evidence_id=identity,
                anchor_id=item.anchor_id,
                document_id=item.document_id,
                relation=item.relation,
                citation_integrity=state,
            )
        )
    return tuple(evidence)


def _assessments(
    inquiry_id: Hash,
    inquiry: InquiryObject,
    bindings: tuple[P3IFInquiryAuditBinding, ...],
    records: Mapping[Hash, AnyRecord],
    verifier: RecordValidation,
) -> tuple[tuple[P3IFInquiryAuditAssessment, ...], tuple[P3IFInquiryUnresolvedAssessment, ...]]:
    anchors = {
        side.anchor_id
        for binding in bindings
        if binding.status in {"verified", "incomplete"}
        for side in (binding.before, binding.after)
        if side is not None and side.anchor_id is not None
    }
    if not anchors:
        return (), ()
    heads, unresolved = _review_candidates(inquiry_id, inquiry, anchors, records)
    if (
        len(heads) + len(unresolved) > _MAX_ASSESSMENTS
        or sum(
            len(row.evidence_ids)
            for assessment in heads.values()
            for row in assessment.observations
        )
        > _MAX_EVIDENCE_LINKS
    ):
        message = "Current assessment links exceed the audit limit"
        raise ObjectReadBudgetError(message)
    eligibility: dict[Hash, EligibilityState] = {
        identity: observed.state for identity, observed in verifier.observe(tuple(heads)).items()
    }
    result: list[P3IFInquiryAuditAssessment] = []
    for identity, item in heads.items():
        evidence = _citations(item, inquiry, records, eligibility)
        integrity: EligibilityState | Literal["no_citations"] = eligibility[identity]
        if any(link.citation_integrity == "mismatch" for link in evidence):
            integrity = "mismatch"
        elif integrity != "mismatch" and any(
            link.citation_integrity == "unavailable" for link in evidence
        ):
            integrity = "unavailable"
        elif not evidence and integrity == "verified":
            integrity = "no_citations"
        result.append(
            P3IFInquiryAuditAssessment(
                assessment_id=identity,
                anchor_id=item.anchor_id,
                frame_id=item.frame_id,
                run_id=item.run_id,
                review_status=item.review.status,
                citation_integrity=integrity,
                evidence=evidence,
            )
        )
    return tuple(result), unresolved


def audit_p3if_inquiry(store: Store, inquiry_id: Hash) -> P3IFInquiryAudit:
    """Read exact current bindings and citations without creating workspace state."""
    identity = digest_filename(inquiry_id)
    deadline = monotonic() + _REPLAY_SECONDS
    try:
        records = load_bounded_records(store, INSPECTION_LIMITS.workspace_records)
    except (ObjectReadBudgetError, OSError) as error:
        return P3IFInquiryAudit(
            inquiry_id=identity,
            status="unavailable",
            review_status="unavailable",
            issues=_issue(error),
        )
    except (FolioError, ValidationError) as error:
        return P3IFInquiryAudit(
            inquiry_id=identity,
            status="invalid",
            review_status="unavailable",
            issues=_issue(error),
        )
    inquiry = records.get(identity)
    if not isinstance(inquiry, InquiryObject):
        message = "No retained inquiry has that identity"
        raise P3IFInquiryAuditMissingError(message)
    try:
        locators, issues = _locators(inquiry.rationale)
        if not locators:
            return P3IFInquiryAudit(
                inquiry_id=identity,
                status="invalid" if issues else "unbound",
                review_status="unavailable" if issues else "no_assessments",
                issues=issues,
            )
        with SourceVerification(
            store, records, read_limits=LIVE_SOURCE_BUDGET, deadline=deadline
        ) as sources:
            verifier = RecordValidation(
                store, records, sources=sources, read_limits=RECORD_READ_LIMITS
            )
            bindings = tuple(
                _bind_selection(
                    _replay_binding(store, locator, records, deadline), inquiry, records, verifier
                )
                for locator in locators
            )
            assessments, unresolved = _assessments(identity, inquiry, bindings, records, verifier)
        _check_deadline(deadline)
    except (
        ObjectReadBudgetError,
        SourceUnavailableError,
        SourceVerificationDeadlineError,
        OSError,
    ) as error:
        return P3IFInquiryAudit(
            inquiry_id=identity,
            status="unavailable",
            review_status="unavailable",
            issues=_issue(error),
        )
    except (FolioError, ValidationError) as error:
        return P3IFInquiryAudit(
            inquiry_id=identity,
            status="invalid",
            review_status="unavailable",
            issues=_issue(error),
        )
    binding_statuses: tuple[_BindingStatus, ...] = tuple(item.status for item in bindings)
    status = "invalid" if issues else _binding_status(*binding_statuses)
    reviews: set[_ReviewStatus] = {item.review_status for item in assessments}
    review: _AuditReviewStatus = (
        "unavailable"
        if unresolved
        else "mixed"
        if len(reviews) > 1
        else next(iter(reviews))
        if reviews
        else "unavailable"
        if status in {"unavailable", "invalid"}
        else "no_assessments"
    )
    return P3IFInquiryAudit(
        inquiry_id=identity,
        status=status,
        review_status=review,
        bindings=bindings,
        assessments=assessments,
        unresolved_assessments=unresolved,
        issues=issues,
    )
