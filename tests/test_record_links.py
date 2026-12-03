"""Reference roles preserve required records without treating fingerprints as records."""

from folio.assessment import Observation
from folio.composition import Configuration, Constraint, Option, Selection
from folio.contracts import record_id
from folio.reanchor_models import ReanchorProposal, ReanchorReview
from folio.record_graph import required_records
from folio.record_links import record_links
from tests.assessment_fixtures import make_context
from tests.domain_fixtures import AUTHORED_AT


def test_links_when_document_revised_separate_blobs_and_lineage() -> None:
    # Given
    context = make_context()
    document = context.document.model_copy(update={"revision_of": "b" * 64})
    # When
    links = record_links(document)
    # Then
    assert {(item.field, item.target_kind, item.role) for item in links} == {
        ("source_sha256", "source_blob", "semantic_input"),
        ("text_sha256", "text_blob", "semantic_input"),
        ("revision_of", "record", "revision_predecessor"),
    }
    assert required_records(document) == {"b" * 64}


def test_links_when_run_has_fingerprints_do_not_require_stored_records() -> None:
    # Given
    context = make_context()
    run = context.run.model_copy(update={"prompt_sha256": "d" * 64, "retrieval_snapshot": "e" * 64})
    # When
    links = record_links(run)
    # Then
    assert {item.target_id for item in links if item.target_kind == "fingerprint"} == {
        "d" * 64,
        "e" * 64,
    }
    assert required_records(run) == set(run.input_ids)


def test_links_when_assessment_has_evidence_keep_exact_position_field() -> None:
    # Given
    context = make_context()
    assessment = context.assessment.model_copy(
        update={
            "observations": (Observation(position_key="a", evidence_ids=("e" * 64,)),),
            "revision_of": "b" * 64,
        }
    )
    # When
    links = record_links(assessment)
    # Then
    by_field = {item.field: item for item in links}
    assert by_field["observations[0].evidence_ids[0]"].target_id == "e" * 64
    assert by_field["revision_of"].role == "revision_predecessor"
    assert by_field["run_id"].role == "semantic_input"


def test_links_when_configuration_references_constraint_frames_keep_all_memberships() -> None:
    # Given
    configuration = Configuration(
        name="choice",
        selections=(Selection(frame_id="a" * 64),),
        constraints=(
            Constraint(
                kind="requires",
                members=(Option(frame_id="b" * 64, position_key="x"),),
                required=(Option(frame_id="c" * 64, position_key="y"),),
                rationale="formal condition",
            ),
        ),
        rationale="selection",
    )
    # When
    links = record_links(configuration)
    # Then
    assert {(item.field, item.target_id, item.role) for item in links} == {
        ("selections[0].frame_id", "a" * 64, "membership"),
        ("constraints[0].members[0].frame_id", "b" * 64, "membership"),
        ("constraints[0].required[0].frame_id", "c" * 64, "membership"),
    }


def test_links_when_reanchor_structure_is_replayed_fingerprint_is_terminal() -> None:
    # Given
    proposal = ReanchorProposal(
        original_anchor_id="a" * 64,
        target_document_id="b" * 64,
        target_structure_id="c" * 64,
        exact="quote",
        candidates=(),
        truncated=False,
    )
    review = ReanchorReview(
        proposal_id=record_id(proposal),
        decision="accepted",
        selected_candidate=0,
        reviewer="reader",
        rationale="chosen",
        reviewed_at=AUTHORED_AT,
        new_anchor_id="d" * 64,
    )
    # When
    proposal_links, review_links = record_links(proposal), record_links(review)
    # Then
    assert required_records(proposal) == {"a" * 64, "b" * 64}
    assert (
        next(item for item in proposal_links if item.field == "target_structure_id").target_kind
        == "fingerprint"
    )
    assert {(item.field, item.role) for item in review_links} == {
        ("proposal_id", "review_target"),
        ("new_anchor_id", "derivation_output"),
    }
