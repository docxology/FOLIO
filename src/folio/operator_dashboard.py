"""Package one bounded inquiry and its operator analytics into offline HTML."""

import hashlib
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import Final, Literal

from pydantic import Field

from folio.contracts import FolioError, Hash, Record
from folio.inquiry_models import InquiryObject
from folio.inquiry_report import inspect_inquiry
from folio.inquiry_report_models import InquiryAnchor, InquiryDocument, InquiryInspection
from folio.operator_analytics import build_operator_analytics
from folio.operator_models import OperatorAnalytics
from folio.report_eligibility import RecordEligibility
from folio.report_models import PolicyResult
from folio.storage import Store
from folio.viewer import DEFAULT_VIEWER_LIMITS, publish_offline_html
from folio.viewer_models import ViewerLimits
from folio.viewer_payload import embedded_json, inline_assets, offline_policy

OPERATOR_SCRIPTS: Final = ("operator_details.js", "operator_chart.js", "operator.js")


class OperatorReference(Record):
    """Identify a retained record and the state of its verification."""

    id: Hash
    kind: str
    eligibility: RecordEligibility | None


class OperatorSnapshot(Record):
    """Operator data and exact source material from a single inquiry inspection."""

    inquiry: InquiryObject
    analytics: OperatorAnalytics
    documents: tuple[InquiryDocument, ...]
    anchors: tuple[InquiryAnchor, ...]
    references: tuple[OperatorReference, ...]
    policies: tuple[PolicyResult, ...]
    issues: tuple[str, ...]


class OperatorDashboardReceipt(Record):
    """Identify a create-only dashboard snapshot and its inspection scope."""

    kind: Literal["operator_dashboard"] = "operator_dashboard"
    inquiry_id: Hash
    destination: Path
    bytes_written: int = Field(gt=0)
    sha256: Hash
    document_count: int = Field(ge=0)
    passage_count: int = Field(ge=0)
    cell_count: int = Field(ge=0)


def operator_snapshot(inspection: InquiryInspection) -> OperatorSnapshot:
    """Keep exact sources and citation context with the derived counts."""
    return OperatorSnapshot(
        inquiry=inspection.inquiry,
        analytics=build_operator_analytics(inspection),
        documents=inspection.documents,
        anchors=inspection.anchors,
        references=tuple(
            OperatorReference(id=item.id, kind=item.record.kind, eligibility=item.eligibility)
            for item in inspection.records
        ),
        policies=inspection.report.policies,
        issues=inspection.issues,
    )


def operator_html(snapshot: OperatorSnapshot, limits: ViewerLimits) -> bytes:
    """Produce one complete offline document with hash-authorized code."""
    css, javascript = inline_assets("operator_assets", "operator.css", OPERATOR_SCRIPTS)
    payload = embedded_json(snapshot)
    template = Template(
        files("folio").joinpath("operator_assets", "operator.html").read_text(encoding="utf-8")
    )
    result = template.substitute(
        FOLIO_CSP=offline_policy(css, javascript, payload),
        FOLIO_CSS=css,
        FOLIO_DATA=payload,
        FOLIO_JS=javascript,
    ).encode("utf-8")
    if len(result) > limits.max_bytes:
        message = f"Operator dashboard exceeds its {limits.max_bytes}-byte output budget"
        raise FolioError(message)
    return result


def build_operator_dashboard(
    store: Store,
    inquiry_id: Hash,
    destination: Path,
    *,
    limits: ViewerLimits = DEFAULT_VIEWER_LIMITS,
) -> OperatorDashboardReceipt:
    """Export the verified inquiry to a new path without modifying its workspace."""
    inspection = inspect_inquiry(store, inquiry_id)
    data = operator_html(operator_snapshot(inspection), limits)
    output = destination.absolute()
    publish_offline_html(output, data)
    return OperatorDashboardReceipt(
        inquiry_id=inquiry_id,
        destination=output,
        bytes_written=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        document_count=len(inspection.documents),
        passage_count=len(inspection.anchors),
        cell_count=len(inspection.cells),
    )
