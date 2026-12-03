"""Administrative inquiry follow-up projections without scientific prioritization."""

from typing import Literal

from folio.contracts import Hash, Record
from folio.inquiry_report_models import Span

type AgendaCategory = Literal[
    "source_problem",
    "ambiguous_judgment",
    "selected_unassessed",
    "unselected_text",
    "action_review",
    "outcome_history",
]


class AgendaItem(Record):
    """A traceable administrative reading or review item from existing records."""

    category: AgendaCategory
    title: str
    detail: str
    record_ids: tuple[Hash, ...] = ()
    document_id: Hash | None = None
    frame_id: Hash | None = None
    position_key: str | None = None
    spans: tuple[Span, ...] = ()


class InquiryAgenda(Record):
    """Read-only work inventory; its order carries no scientific or causal rank."""

    inquiry_id: Hash
    interpretation: Literal["administrative_review"] = "administrative_review"
    items: tuple[AgendaItem, ...]
