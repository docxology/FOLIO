"""Read-only action inspection output with independent integrity and freshness."""

from collections import Counter
from typing import Self

from pydantic import model_validator

from folio.action_lineage import outcome_lineage_failures
from folio.action_models import (
    ActionStatus,
    InquiryAction,
    InquiryActionOutcome,
    InquiryActionReview,
)
from folio.action_status import action_review_status, observed_action_review_status
from folio.contracts import FolioError, Hash, Record, record_id
from folio.report_eligibility import RecordEligibility
from folio.report_models import Freshness


class ActionHistoryEligibility(Record):
    """Closure integrity for an exact retained review or outcome."""

    id: Hash
    eligibility: RecordEligibility


class ActionInspection(Record):
    """A proposal and its full retained history, with no implied execution authority."""

    action_id: Hash
    action: InquiryAction
    status: ActionStatus
    review_ids: tuple[Hash, ...]
    reviews: tuple[InquiryActionReview, ...]
    outcome_ids: tuple[Hash, ...]
    outcomes: tuple[InquiryActionOutcome, ...]
    input_freshness: Freshness
    freshness_reasons: tuple[str, ...] = ()
    source_eligibility: RecordEligibility
    history_eligibility: tuple[ActionHistoryEligibility, ...] = ()

    def _retained_history_ids(self) -> set[Hash]:
        """Validate the paired records and collect their distinct identities."""
        history_ids: set[Hash] = set()
        for kind, identities, records in (
            ("review", self.review_ids, self.reviews),
            ("outcome", self.outcome_ids, self.outcomes),
        ):
            if len(identities) != len(records):
                message = f"inspection {kind}s require a one-to-one association with {kind} IDs"
                raise FolioError(message)
            for identity, record in zip(identities, records, strict=True):
                if identity in history_ids:
                    message = "inspection has a duplicate retained history ID"
                    raise FolioError(message)
                if record.action_id != self.action_id or record_id(record) != identity:
                    message = f"inspection {kind} identity does not match its retained ID or action"
                    raise FolioError(message)
                history_ids.add(identity)
        return history_ids

    def _validated_history_eligibility(self) -> dict[Hash, RecordEligibility]:
        """Require one eligibility observation per retained history record."""
        history_ids = self._retained_history_ids()
        eligibility = {item.id: item.eligibility for item in self.history_eligibility}
        if len(eligibility) != len(self.history_eligibility):
            message = "inspection history has duplicate eligibility associations"
            raise FolioError(message)
        if not history_ids <= eligibility.keys():
            message = "inspection record is missing a history eligibility association"
            raise FolioError(message)
        if len(eligibility) != len(history_ids):
            message = "inspection eligibility refers to an unretained history ID"
            raise FolioError(message)

        if self.source_eligibility.state == "verified":
            self._validate_verified_references(eligibility)
        else:
            for kind, identities in (("review", self.review_ids), ("outcome", self.outcome_ids)):
                if any(eligibility[identity].state == "verified" for identity in identities):
                    message = f"inspection verified {kind} requires verified action eligibility"
                    raise FolioError(message)
        return eligibility

    def _validate_verified_references(self, eligibility: dict[Hash, RecordEligibility]) -> None:
        """Reject incompatible record roles visible without looking up external IDs."""
        action = self.action
        if (action.version == 1) != (action.revision_of is None):
            message = "inspection verified action must start at version 1 and link later versions"
            raise FolioError(message)

        frames = {item.position.frame_id for item in action.alternatives}
        if action.inquiry_id in frames or action.revision_of in (action.inquiry_id, *frames):
            message = "inspection verified action assigns incompatible record kinds to one ID"
            raise FolioError(message)

        # Eligibility keys identify retained reviews and outcomes. Context IDs can be evidence.
        non_evidence = {self.action_id, action.inquiry_id, action.revision_of, *frames}
        for identity, outcome in zip(self.outcome_ids, self.outcomes, strict=True):
            if eligibility[identity].state == "verified" and any(
                item in eligibility or item in non_evidence for item in outcome.evidence_ids
            ):
                message = "inspection verified outcome uses a non-evidence ID as evidence"
                raise FolioError(message)

    def _validate_verified_outcome(
        self, outcome: InquiryActionOutcome, verified_reviews: dict[Hash, InquiryActionReview]
    ) -> None:
        """Check chronology and the snapshot of exactly the consulted reviews."""
        if outcome.recorded_at < self.action.authored_at:
            message = "inspection verified outcome cannot predate its action"
            raise FolioError(message)

        consulted: list[InquiryActionReview] = []
        for review_id in outcome.review_ids:
            review = verified_reviews.get(review_id)
            if review is None:
                message = "inspection outcome requires verified consulted reviews"
                raise FolioError(message)
            if outcome.recorded_at < review.reviewed_at:
                message = "inspection verified outcome cannot predate a consulted review"
                raise FolioError(message)
            consulted.append(review)

        if outcome.review_status_at_recording != action_review_status(tuple(consulted)):
            message = "inspection outcome snapshot does not match the consulted reviews"
            raise FolioError(message)

    def _validate_verified_outcomes(
        self,
        verified_outcomes: dict[Hash, InquiryActionOutcome],
        verified_reviews: dict[Hash, InquiryActionReview],
    ) -> None:
        """Require verified outcome lineage and exact action alternatives."""
        original_keys = Counter(
            outcome.key for outcome in self.outcomes if outcome.revision_of is None
        )
        alternatives = frozenset(item.position for item in self.action.alternatives)
        for outcome in verified_outcomes.values():
            if outcome.revision_of is not None:
                if failures := outcome_lineage_failures(outcome, verified_outcomes):
                    message = "; ".join(failures)
                    raise FolioError(message)
            elif outcome.version != 1:
                message = "an original action outcome requires version 1"
                raise FolioError(message)
            elif original_keys[outcome.key] > 1:
                message = "an existing outcome key requires an explicit revision"
                raise FolioError(message)

            if any(item.position not in alternatives for item in outcome.observations):
                message = "outcome observations must select the exact action alternatives"
                raise FolioError(message)
            self._validate_verified_outcome(outcome, verified_reviews)

    def _validate_verified_history(self, eligibility: dict[Hash, RecordEligibility]) -> None:
        """Validate verified claims without rejecting nonverified diagnostic records."""
        verified_reviews: dict[Hash, InquiryActionReview] = {}
        for review_id, review in zip(self.review_ids, self.reviews, strict=True):
            if eligibility[review_id].state != "verified":
                continue
            if review.reviewed_at < self.action.authored_at:
                message = "inspection verified review cannot predate its action"
                raise FolioError(message)
            verified_reviews[review_id] = review

        verified_outcomes = {
            outcome_id: outcome
            for outcome_id, outcome in zip(self.outcome_ids, self.outcomes, strict=True)
            if eligibility[outcome_id].state == "verified"
        }
        if verified_outcomes:
            self._validate_verified_outcomes(verified_outcomes, verified_reviews)

    @model_validator(mode="after")
    def consistent_review_status(self) -> Self:
        """Bind status to the exact action and its eligible retained reviews."""
        if record_id(self.action) != self.action_id:
            message = "inspection action identity does not match its retained ID"
            raise FolioError(message)

        eligibility = self._validated_history_eligibility()
        self._validate_verified_history(eligibility)
        observed = observed_action_review_status(
            (review, eligibility[review_id])
            for review_id, review in zip(self.review_ids, self.reviews, strict=True)
        )
        if self.status != observed:
            message = "inspection status does not match the eligible retained reviews"
            raise FolioError(message)
        return self
