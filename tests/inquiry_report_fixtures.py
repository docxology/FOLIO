"""Real preserved source and assessment histories for inquiry inspections."""

from folio.assessment import Assessment, Observation, Run
from folio.contracts import Hash
from folio.inquiry_models import InquirySpec
from folio.records import put_records
from folio.storage import Store
from tests.domain_fixtures import AUTHORED_AT


def save_assessment(
    store: Store, spec: InquirySpec, observations: tuple[Observation, ...]
) -> tuple[Hash, Assessment]:
    run = Run(
        created_at=AUTHORED_AT,
        assessor="reader",
        adapter="manual",
        adapter_version="1",
        input_ids=(spec.anchor_ids[0], spec.frame_ids[0]),
    )
    run_id = store.put_record(run)
    assessment = Assessment(
        anchor_id=spec.anchor_ids[0],
        frame_id=spec.frame_ids[0],
        run_id=run_id,
        rubric_version="1",
        applicability="applicable",
        observations=observations,
    )
    identities = put_records((assessment,), store)
    return identities[0], assessment
