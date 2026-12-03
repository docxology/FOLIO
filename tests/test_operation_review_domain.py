"""Relation proposals preserve scoped distinctions and independent decisions."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from folio.composition import Configuration, Option, Selection, compose
from folio.contracts import FolioError, canonical_bytes, record_id
from folio.ontology import Frame
from folio.operation_models import OperationReviewSpec, RelationProposal, RelationSpec
from folio.operations import inspect_operation, propose_relation, review_operation
from folio.storage import Store
from tests.domain_fixtures import AUTHORED_AT, frame


def _spec(item: Frame) -> RelationSpec:
    identity = record_id(item)
    return RelationSpec(
        input_frame_ids=(identity,),
        relation=RelationProposal(
            kind="complement",
            endpoints=tuple(Option(frame_id=identity, position_key=key) for key in ("a", "b")),
            scope="specified sample",
            universe="a-or-b sample",
            logic="classical",
            rationale="caller-declared partition proposal",
        ),
        proposer="researcher",
        authored_at=AUTHORED_AT,
        rationale="test an explicit logical relation",
    )


def test_accepted_relation_remains_proposal_when_configuration_is_composed(tmp_path: Path) -> None:
    # Given: a saved frame permits both options and a formal proposal challenges that choice.
    store = Store(tmp_path / "workspace")
    item = frame()
    identity = store.put_record(item)
    original = canonical_bytes(item)
    receipt = propose_relation(store, _spec(item))
    review = OperationReviewSpec(
        decision="accepted",
        reviewer="reader",
        rationale="reviewed premises",
        reviewed_at=AUTHORED_AT,
    )
    _ = review_operation(store, receipt.operation_id, review)
    configuration = Configuration(
        name="both",
        selections=(Selection(frame_id=identity, position_keys=("a", "b")),),
        rationale="preserve both choices",
    )
    # When: composition uses the independently retained original frame.
    result = compose(configuration, {identity: store.get_record(identity, Frame)})
    # Then: acceptance cannot implicitly promote the proposal into enforced relations.
    assert result.valid
    assert canonical_bytes(store.get_record(identity, Frame)) == original
    assert inspect_operation(store, receipt.operation_id).status == "accepted"


def test_independent_disagreement_is_retained_when_reviewed(tmp_path: Path) -> None:
    # Given: one proposal is reviewed independently by two named readers.
    store = Store(tmp_path / "workspace")
    item = frame()
    _ = store.put_record(item)
    receipt = propose_relation(store, _spec(item))
    accepted = OperationReviewSpec(
        decision="accepted", reviewer="first", rationale="premises fit", reviewed_at=AUTHORED_AT
    )
    rejected = OperationReviewSpec(
        decision="rejected",
        reviewer="second",
        rationale="universe disputed",
        reviewed_at=AUTHORED_AT,
    )
    _ = review_operation(store, receipt.operation_id, accepted)
    _ = review_operation(store, receipt.operation_id, rejected)
    # When: inspection reports the accumulated independent decisions.
    result = inspect_operation(store, receipt.operation_id)
    # Then: the conflict is explicit and both decisions survive.
    assert result.status == "conflicting"
    assert {review.reviewer for review in result.reviews} == {"first", "second"}
    assert len(result.review_ids) == 2


def test_proposal_is_unreviewed_when_no_decision_exists(tmp_path: Path) -> None:
    # Given: a scoped proposal has no review records.
    store = Store(tmp_path / "workspace")
    item = frame()
    _ = store.put_record(item)
    receipt = propose_relation(store, _spec(item))
    # When: inspection looks for independent review decisions.
    result = inspect_operation(store, receipt.operation_id)
    # Then: missing review cannot become an accepted judgment.
    assert (result.status, result.reviews) == ("unreviewed", ())


def test_proposal_rejects_endpoint_in_wrong_frame_when_labels_match(tmp_path: Path) -> None:
    # Given: the same position name appears in a frame omitted from the exact input set.
    store = Store(tmp_path / "workspace")
    item, other = frame(), frame("other")
    _ = store.put_record(item)
    other_id = store.put_record(other)
    spec = _spec(item)
    relation = RelationProposal.model_validate(
        spec.relation.model_dump()
        | {"endpoints": (spec.relation.endpoints[0], Option(frame_id=other_id, position_key="b"))}
    )
    invalid = RelationSpec.model_validate(spec.model_dump() | {"relation": relation})
    original = tuple(store.iter_record_bytes())
    # When / Then: frame qualification prevents a label from supplying the wrong endpoint.
    with pytest.raises(FolioError):
        _ = propose_relation(store, invalid)
    assert tuple(store.iter_record_bytes()) == original


@pytest.mark.parametrize("kind", ["complement", "logical_contrary"])
def test_formal_proposal_requires_universe_and_logic_when_parsed(kind: str) -> None:
    # Given: a formal opposition has endpoints and scope but omits its formal premises.
    endpoints = tuple(Option(frame_id="a" * 64, position_key=key) for key in ("a", "b"))
    # When / Then: a formal proposal cannot silently reuse productive opposition semantics.
    with pytest.raises(ValidationError):
        _ = RelationProposal.model_validate(
            {
                "kind": kind,
                "endpoints": endpoints,
                "scope": "sample",
                "rationale": "formal assertion",
            }
        )


def test_productive_opposition_needs_no_formal_universe_when_parsed() -> None:
    # Given: productive tension makes no logical exclusion assertion.
    endpoints = tuple(Option(frame_id="a" * 64, position_key=key) for key in ("a", "b"))
    # When: the explicitly Blakean proposal is parsed.
    relation = RelationProposal(
        kind="blakean_contrary",
        endpoints=endpoints,
        scope="interpretive",
        rationale="productive tension",
    )
    # Then: its identity preserves that different semantic category.
    assert relation.kind == "blakean_contrary"
    assert relation.universe is None


def test_review_rejects_missing_operation_when_published(tmp_path: Path) -> None:
    # Given: an attributable decision references an unavailable operation.
    store = Store(tmp_path / "workspace")
    spec = OperationReviewSpec(
        decision="rejected", reviewer="reader", rationale="unavailable", reviewed_at=AUTHORED_AT
    )
    # When / Then: review cannot create the missing proposal implicitly.
    with pytest.raises(FolioError):
        _ = review_operation(store, "f" * 64, spec)
    assert tuple(store.iter_record_bytes()) == ()


def test_review_requires_timezone_when_parsed() -> None:
    # Given: an otherwise attributable decision has an ambiguous local timestamp.
    # When / Then: an aware timestamp is required at the input boundary.
    with pytest.raises(ValidationError):
        _ = OperationReviewSpec(
            decision="accepted",
            reviewer="reader",
            rationale="read",
            reviewed_at=AUTHORED_AT.replace(tzinfo=None),
        )
