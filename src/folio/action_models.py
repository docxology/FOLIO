"""Accountable inquiry proposals, retained decisions, and observed outcomes."""

from typing import Annotated, Final, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from folio.composition import Option
from folio.contracts import FolioError, Hash, Record

MAX_ACTION_KEY: Final = 256

type ActionText = Annotated[str, Field(min_length=1, max_length=16_384)]
type ActionKey = Annotated[str, Field(min_length=1, max_length=MAX_ACTION_KEY)]
type ActionNotes = Annotated[tuple[ActionText, ...], Field(max_length=128)]
type ActionStatus = Literal["unreviewed", "accepted", "rejected", "conflicting"]
type ActionDecision = Literal["accepted", "rejected"]


def _require_text(values: tuple[str, ...]) -> None:
    """Reject whitespace-only input without normalizing its retained contents."""
    if any(not value.strip() for value in values):
        message = "action descriptions require nonempty text"
        raise FolioError(message)


def _require_unique[T](values: tuple[T, ...]) -> None:
    """Keep explicit consulted and selected identities unambiguous."""
    if len(set(values)) != len(values):
        message = "action references and alternatives must be unique"
        raise FolioError(message)


class ActionAlternative(Record):
    """One frame-qualified alternative with a prediction and its implication."""

    position: Option
    predicted_outcome: ActionText
    implication: ActionText

    @model_validator(mode="after")
    def explicit_alternative(self) -> Self:
        """Require a bounded and meaningful conditional prediction."""
        _require_text((self.predicted_outcome, self.implication))
        if len(self.position.position_key) > MAX_ACTION_KEY:
            message = "action position keys exceed the text bound"
            raise FolioError(message)
        return self


class ActionSpec(Record):
    """A human-authored proposal; recording it does not execute an experiment."""

    key: ActionKey
    version: int = Field(ge=1)
    revision_of: Hash | None = None
    inquiry_id: Hash
    alternatives: tuple[ActionAlternative, ...] = Field(min_length=2, max_length=32)
    context_ids: tuple[Hash, ...] = Field(default=(), max_length=128)
    proposed_observation: ActionText
    falsification_conditions: tuple[ActionText, ...] = Field(min_length=1, max_length=128)
    assumptions: ActionNotes = ()
    limitations: ActionNotes = ()
    rationale: ActionText
    author: ActionKey
    authored_at: AwareDatetime

    @model_validator(mode="after")
    def explicit_action(self) -> Self:
        """Require attributable context and distinct frame-qualified alternatives."""
        _require_text(
            (
                self.key,
                self.proposed_observation,
                *self.falsification_conditions,
                *self.assumptions,
                *self.limitations,
                self.rationale,
                self.author,
            )
        )
        _require_unique(tuple(item.position for item in self.alternatives))
        _require_unique(self.context_ids)
        return self


class InquiryAction(ActionSpec):
    """Immutable inquiry action proposal with no implied review or execution."""

    kind: Literal["inquiry_action"] = "inquiry_action"


class ActionReviewSpec(Record):
    """One attributable decision; independence means a separately retained record."""

    decision: ActionDecision
    reviewer: ActionKey
    rationale: ActionText
    reviewed_at: AwareDatetime

    @model_validator(mode="after")
    def explicit_review(self) -> Self:
        """Require a named reviewer and substantive rationale."""
        _require_text((self.reviewer, self.rationale))
        return self


class InquiryActionReview(ActionReviewSpec):
    """A decision on one exact immutable action, without replacing other decisions."""

    kind: Literal["inquiry_action_review"] = "inquiry_action_review"
    action_id: Hash


class OutcomeObservation(Record):
    """An observation and implication for one of an action's alternatives."""

    position: Option
    observation: ActionText
    implication: ActionText

    @model_validator(mode="after")
    def explicit_observation(self) -> Self:
        """Require retained observations with an explicit interpretation."""
        _require_text((self.observation, self.implication))
        if len(self.position.position_key) > MAX_ACTION_KEY:
            message = "outcome position keys exceed the text bound"
            raise FolioError(message)
        return self


class ActionOutcomeSpec(Record):
    """Human-recorded outcome evidence and the exact decisions consulted."""

    key: ActionKey
    version: int = Field(ge=1)
    revision_of: Hash | None = None
    summary: ActionText
    observations: tuple[OutcomeObservation, ...] = Field(min_length=1, max_length=32)
    evidence_ids: tuple[Hash, ...] = Field(min_length=1, max_length=128)
    review_ids: tuple[Hash, ...] = Field(default=(), max_length=128)
    limitations: ActionNotes = ()
    author: ActionKey
    recorded_at: AwareDatetime

    @model_validator(mode="after")
    def explicit_outcome(self) -> Self:
        """Preserve distinct observations, evidence, and consulted decisions."""
        _require_text((self.key, self.summary, *self.limitations, self.author))
        _require_unique(tuple(item.position for item in self.observations))
        _require_unique(self.evidence_ids)
        _require_unique(self.review_ids)
        return self


class InquiryActionOutcome(ActionOutcomeSpec):
    """An immutable observed outcome with a validated historical review snapshot."""

    kind: Literal["inquiry_action_outcome"] = "inquiry_action_outcome"
    action_id: Hash
    review_status_at_recording: ActionStatus
