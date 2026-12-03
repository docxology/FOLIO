"""Typed reference roles and immutable field-link constructors."""

from typing import Literal

from folio.contracts import Hash, Record

type LinkRole = Literal[
    "semantic_input", "revision_predecessor", "membership", "review_target", "derivation_output"
]
type TargetKind = Literal["record", "source_blob", "text_blob", "fingerprint"]


class RecordLink(Record):
    """One exact field reference, with storage and causal meaning kept separate."""

    field: str
    target_id: Hash
    role: LinkRole
    target_kind: TargetKind = "record"


def optional_link(field: str, target: Hash | None, role: LinkRole) -> tuple[RecordLink, ...]:
    """Retain an optional record identity when its field is present."""
    return (RecordLink(field=field, target_id=target, role=role),) if target else ()


def many_links(field: str, targets: tuple[Hash, ...], role: LinkRole) -> tuple[RecordLink, ...]:
    """Retain each tuple position as a separately attributable field reference."""
    return tuple(
        RecordLink(field=f"{field}[{index}]", target_id=target, role=role)
        for index, target in enumerate(targets)
    )
