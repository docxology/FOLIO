"""Worked identity and consistency examples that the manuscript states in prose."""

from hashlib import sha256
from itertools import product
from pathlib import Path

from folio.composition import Configuration, Constraint, Option, Selection, compose
from folio.contracts import Hash, record_id
from folio.live_authoring import create_live_document
from folio.ontology import Frame
from folio.source import make_anchor, resolve_anchor
from folio.source_models import Anchor, Document
from folio.storage import Store
from tests.domain_fixtures import frame

_SOURCE = b"echo and echo\n"


def test_one_source_under_another_parser_version_keeps_its_digests_and_changes_identity(
    tmp_path: Path,
) -> None:
    # Given one retained document and a record naming a later version of its parser
    store = Store(tmp_path / "workspace")
    document_id = create_live_document(store, _SOURCE, "txt").document_id
    document = store.get_record(document_id, Document)
    reparsed = document.model_copy(
        update={"parser": document.parser.model_copy(update={"version": "2"})}
    )
    # Then the raw-source and extracted-text digests still name the same bytes and text
    assert document.source_sha256 == reparsed.source_sha256 == sha256(_SOURCE).hexdigest()
    assert document.text_sha256 == reparsed.text_sha256
    # And the typed document identity also binds the parser, so the two records differ
    assert record_id(reparsed) != document_id


def test_two_occurrences_of_one_phrase_are_told_apart_by_interval_not_by_digest(
    tmp_path: Path,
) -> None:
    # Given one retained document in which the same word occurs twice
    store = Store(tmp_path / "workspace")
    document_id = create_live_document(store, _SOURCE, "txt").document_id
    # When each occurrence is anchored
    early, _ = make_anchor(store, document_id, 0, 4)
    late, _ = make_anchor(store, document_id, 9, 13)
    # Then both replay to identical words under identical source and text digests
    assert resolve_anchor(store, early) == resolve_anchor(store, late) == "echo"
    # And only the stored interval, checked against its slice, separates them
    assert early != late
    assert (store.get_record(early, Anchor).start, store.get_record(late, Anchor).start) == (0, 9)


def _binary(key: str) -> Frame:
    return frame(key, ("0", "1")).model_copy(update={"mode": "singular"})


def _unequal(left: Hash, right: Hash) -> tuple[Constraint, ...]:
    return tuple(
        Constraint(
            kind="forbid_all",
            members=(
                Option(frame_id=left, position_key=value),
                Option(frame_id=right, position_key=value),
            ),
            rationale="the two variables must differ",
        )
        for value in ("0", "1")
    )


def _valid(frames: dict[Hash, Frame], constraints: tuple[Constraint, ...]) -> list[bool]:
    return [
        compose(
            Configuration(
                name="assignment",
                selections=tuple(
                    Selection(frame_id=identity, position_keys=(value,))
                    for identity, value in zip(frames, values, strict=True)
                ),
                constraints=constraints,
                rationale="enumerate one complete assignment",
            ),
            frames,
        ).valid
        for values in product(("0", "1"), repeat=len(frames))
    ]


def test_pairwise_satisfiable_constraints_can_have_no_joint_configuration() -> None:
    # Given three binary variables that must be pairwise unequal
    frames = {record_id(item): item for item in map(_binary, ("x", "y", "z"))}
    x, y, z = frames
    pairs = ((x, y), (y, z), (x, z))
    # When each pair is composed alone, two of its four assignments are valid
    for left, right in pairs:
        pair = {left: frames[left], right: frames[right]}
        assert sum(_valid(pair, _unequal(left, right))) == 2
    # Then no complete assignment satisfies all three pairs together
    everything = tuple(item for left, right in pairs for item in _unequal(left, right))
    assert _valid(frames, everything) == [False] * 8
