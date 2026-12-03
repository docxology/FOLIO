"""Pure viewer projections over the complete retained inquiry inspection."""

from folio.action_models import ActionStatus, InquiryAction, InquiryActionOutcome
from folio.agenda_models import InquiryAgenda
from folio.contracts import Hash, Record
from folio.inquiry_agenda import build_agenda, inquiry_action_statuses
from folio.inquiry_report_models import InquiryInspection
from folio.operation_models import FrameOperation
from folio.reanchor_models import ReanchorProposal
from folio.record_links import RecordLink, record_links
from folio.report_freshness import record_freshness, revision_states
from folio.report_models import Freshness


class ViewerLinks(Record):
    """Outgoing typed field links belonging to one retained record."""

    id: Hash
    links: tuple[RecordLink, ...]


class ViewerFreshness(Record):
    """Shared semantic-input freshness for an accountable ledger record."""

    id: Hash
    freshness: Freshness
    reasons: tuple[str, ...]


class ViewerActionStatus(Record):
    """Current review status derived from verified decisions for one action."""

    id: Hash
    status: ActionStatus


class ViewerSupplement(Record):
    """Administrative and provenance projections without duplicating source histories."""

    agenda: InquiryAgenda
    links: tuple[ViewerLinks, ...]
    freshness: tuple[ViewerFreshness, ...]
    action_statuses: tuple[ViewerActionStatus, ...] = ()


def viewer_supplement(inspection: InquiryInspection) -> ViewerSupplement:
    """Derive labeled links, ledger freshness, and agenda using shared authorities."""
    records = {item.id: item.record for item in inspection.records}
    states = revision_states(records)
    freshness: list[ViewerFreshness] = []
    for identity, record in records.items():
        if isinstance(
            record, InquiryAction | InquiryActionOutcome | FrameOperation | ReanchorProposal
        ):
            state, reasons = record_freshness(identity, records, states)
            freshness.append(ViewerFreshness(id=identity, freshness=state, reasons=reasons))
    return ViewerSupplement(
        agenda=build_agenda(inspection),
        links=tuple(
            ViewerLinks(id=identity, links=record_links(record))
            for identity, record in records.items()
        ),
        freshness=tuple(freshness),
        action_statuses=tuple(
            ViewerActionStatus(id=identity, status=status)
            for identity, status in inquiry_action_statuses(inspection).items()
        ),
    )
