"""Read-only operator projections with explicit measurement units."""

from typing import Annotated

from pydantic import Field

from folio.action_models import ActionStatus
from folio.agenda_models import AgendaItem
from folio.contracts import Hash, Record
from folio.inquiry_report_models import CellStatus, PassageStatus, ScopeProjection
from folio.report_eligibility import CitationEligibility

type Count = Annotated[int, Field(ge=0)]


class OperatorPositionLabel(Record):
    """A position label within its exact frame version."""

    key: str
    label: str


class OperatorFrame(Record):
    """An exact selected frame, including an unavailable selection."""

    id: Hash
    label: str
    available: bool
    positions: tuple[OperatorPositionLabel, ...]


class OperatorDocument(Record):
    """Selected document identity and observed source availability."""

    id: Hash
    label: str
    available: bool
    citation_eligibility: CitationEligibility
    text_codepoints: Count | None


class OperatorPassage(Record):
    """Selected passage identity for citation and filter denominators."""

    id: Hash
    document_id: Hash | None
    available: bool
    citation_eligibility: CitationEligibility


class OperatorCell(Record):
    """One resolved inquiry cell and freshness counts over its retained rows."""

    anchor_id: Hash
    document_id: Hash | None
    frame_id: Hash
    position_key: str
    status: CellStatus
    citation_eligibility: CitationEligibility
    current_judgments: Count
    historical_judgments: Count
    ambiguous_judgments: Count
    projection: ScopeProjection | None = None
    origin_inquiry_id: Hash | None = None
    outside_witness_ids: tuple[Hash, ...] = ()
    witness_for: tuple[Hash, ...] = ()
    passage_status: PassageStatus = "no_assessment"


class OperatorStateCount(Record):
    """A count within the exhaustive partition of a context's actual cells."""

    status: CellStatus
    count: Count


class OperatorPosition(Record):
    """Cell counts for one document, frame and position context."""

    document_id: Hash | None
    frame_id: Hash
    position_key: str
    total_cells: Count
    verified_citations: Count
    states: tuple[OperatorStateCount, ...]


class OperatorBurden(Record):
    """The number and codepoint length of distinct source intervals."""

    intervals: Count
    codepoints: Count


class OperatorGap(Record):
    """A source gap measured within a single document and position."""

    document_id: Hash
    frame_id: Hash
    position_key: str
    source_available: bool
    outside_selected: OperatorBurden | None
    selected_unassessed: OperatorBurden | None


class OperatorQueueItem(AgendaItem):
    """One stable agenda item and the union of its exact source intervals."""

    id: Hash
    intervals: Count
    codepoints: Count


class OperatorAction(Record):
    """Review disposition and separately retained outcomes for one action."""

    id: Hash
    status: ActionStatus
    citation_eligibility: CitationEligibility
    outcome_count: Count
    verified_outcome_count: Count


class OperatorAnalytics(Record):
    """Finite projections over the same inspected inquiry and citation state."""

    inquiry_id: Hash
    frames: tuple[OperatorFrame, ...]
    documents: tuple[OperatorDocument, ...]
    passages: tuple[OperatorPassage, ...]
    cells: tuple[OperatorCell, ...]
    positions: tuple[OperatorPosition, ...]
    gaps: tuple[OperatorGap, ...]
    queue: tuple[OperatorQueueItem, ...]
    actions: tuple[OperatorAction, ...]
