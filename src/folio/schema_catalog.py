"""Machine-readable schemas for persisted records and public operation boundaries."""

from typing import Final

from pydantic import BaseModel

from folio.action_inspection_models import ActionInspection
from folio.action_models import ActionOutcomeSpec, ActionReviewSpec, ActionSpec
from folio.agenda_models import InquiryAgenda
from folio.bundle_models import (
    BundleExportReceipt,
    BundleImportReceipt,
    BundleInspection,
    BundleManifest,
)
from folio.cli_receipts import AnchorReceipt
from folio.configuration_diff import ConfigurationComparison
from folio.extraction_models import DocumentValidation, IngestLimits, StructuredIngestReceipt
from folio.inquiry_catalog import InquiryCatalog
from folio.inquiry_models import InquirySpec
from folio.inquiry_report_models import InquiryInspection
from folio.live_assessment import (
    LiveAssessmentReceipt,
    LiveAssessmentReview,
    LiveAssessmentRevision,
    LiveAssessmentSpec,
)
from folio.live_assessment_context import LiveAssessmentContext
from folio.live_authoring import (
    AuthoringChoices,
    LiveAnchorSelection,
    LiveDocumentReceipt,
    LiveInquiryPassageRevision,
    LiveInquiryReceipt,
)
from folio.live_corpus import WorkspaceCorpus
from folio.live_evidence import LiveProvenance, LiveSearchPage
from folio.live_server import LiveAuthoringState, LiveInquiry
from folio.operation_models import (
    DerivationSpec,
    FrameOperationReceipt,
    OperationInspection,
    OperationReviewSpec,
    RelationSpec,
)
from folio.operator_dashboard import OperatorDashboardReceipt
from folio.operator_models import OperatorAnalytics
from folio.p3if_change_evidence import (
    P3IFChangeCitationPage,
    P3IFChangeDraft,
    P3IFChangeEvidence,
    P3IFChangeEvidencePage,
    P3IFChangeEvidenceRequest,
    P3IFSourceCitation,
)
from folio.p3if_inquiry_audit import P3IFInquiryAudit
from folio.p3if_models import (
    P3IFAnalysis,
    P3IFAudit,
    P3IFCatalog,
    P3IFComparison,
    P3IFDetail,
    P3IFEntry,
    P3IFPreview,
    P3IFTransition,
)
from folio.reanchor_models import ReanchorProposalReceipt, ReanchorReceipt, ReanchorReviewSpec
from folio.records import MODELS
from folio.report_models import Report
from folio.search import LiteralSearchResult
from folio.trace_models import ProvenanceTrace, TraceLimits
from folio.viewer_models import ViewerLimits, ViewerReceipt

SCHEMA_MODELS: Final[tuple[type[BaseModel], ...]] = (
    *MODELS,
    Report,
    InquirySpec,
    InquiryInspection,
    InquiryCatalog,
    OperatorAnalytics,
    OperatorDashboardReceipt,
    WorkspaceCorpus,
    LiveInquiry,
    LiveSearchPage,
    LiveProvenance,
    LiveAuthoringState,
    AuthoringChoices,
    LiveDocumentReceipt,
    LiveAnchorSelection,
    AnchorReceipt,
    LiveInquiryReceipt,
    LiveInquiryPassageRevision,
    LiveAssessmentContext,
    LiveAssessmentSpec,
    LiveAssessmentReview,
    LiveAssessmentRevision,
    LiveAssessmentReceipt,
    P3IFPreview,
    P3IFEntry,
    P3IFCatalog,
    P3IFDetail,
    P3IFAnalysis,
    P3IFAudit,
    P3IFComparison,
    P3IFTransition,
    P3IFChangeEvidenceRequest,
    P3IFChangeEvidence,
    P3IFChangeEvidencePage,
    P3IFChangeCitationPage,
    P3IFSourceCitation,
    P3IFChangeDraft,
    P3IFInquiryAudit,
    ActionSpec,
    ActionReviewSpec,
    ActionOutcomeSpec,
    ActionInspection,
    InquiryAgenda,
    TraceLimits,
    ProvenanceTrace,
    DerivationSpec,
    RelationSpec,
    OperationReviewSpec,
    FrameOperationReceipt,
    OperationInspection,
    ConfigurationComparison,
    ReanchorReviewSpec,
    ReanchorProposalReceipt,
    ReanchorReceipt,
    LiteralSearchResult,
    IngestLimits,
    StructuredIngestReceipt,
    DocumentValidation,
    BundleManifest,
    BundleInspection,
    BundleExportReceipt,
    BundleImportReceipt,
    ViewerLimits,
    ViewerReceipt,
)
