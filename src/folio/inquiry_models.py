"""Bounded, immutable inquiry universes with explicit editorial context."""

from typing import Final, Literal, Self

from pydantic import Field, model_validator

from folio.contracts import FolioError, Hash, Record
from folio.ontology import Scope

MAX_INQUIRY_DOCUMENTS: Final = 200
MAX_INQUIRY_ANCHORS: Final = 200
MAX_INQUIRY_FRAMES: Final = 30
MAX_INQUIRY_CELLS: Final = 10_000


class InquirySpec(Record):
    """Typed input for a named and versioned inquiry universe."""

    key: str = Field(min_length=1)
    version: int = Field(ge=1)
    revision_of: Hash | None = None
    name: str = Field(min_length=1)
    question: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    scope: Scope
    document_ids: tuple[Hash, ...] = Field(min_length=1, max_length=MAX_INQUIRY_DOCUMENTS)
    anchor_ids: tuple[Hash, ...] = Field(max_length=MAX_INQUIRY_ANCHORS)
    frame_ids: tuple[Hash, ...] = Field(min_length=1, max_length=MAX_INQUIRY_FRAMES)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def explicit_universe(self) -> Self:
        """Reject ambiguous memberships and empty editorial descriptions."""
        if any(
            not value.strip()
            for value in (self.key, self.name, self.question, self.definition, self.rationale)
        ):
            message = "inquiry descriptions require nonempty text"
            raise FolioError(message)
        for identities in (self.document_ids, self.anchor_ids, self.frame_ids):
            if len(set(identities)) != len(identities):
                message = "inquiry membership IDs must be unique"
                raise FolioError(message)
        return self


class InquiryObject(InquirySpec):
    """An immutable inquiry, independent of any current assessment result."""

    kind: Literal["inquiry"] = "inquiry"
