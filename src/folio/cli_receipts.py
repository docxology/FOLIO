"""Stable JSON receipt models retained across CLI command-module splits."""

from folio.contracts import Hash, Record
from folio.source import Anchor, Document


class ImportReceipt(Record):
    """The canonical identity of an imported record."""

    id: Hash


class IngestReceipt(Record):
    """The source representation and its immutable identity."""

    document_id: Hash
    document: Document


class AnchorReceipt(Record):
    """A newly recorded exact quotation."""

    anchor_id: Hash
    anchor: Anchor


class QuoteReceipt(Record):
    """A verified quotation resolved by immutable anchor identity."""

    anchor_id: Hash
    exact: str


class VerificationReceipt(Record):
    """Integrity result independent from any scientific claim."""

    valid: bool
    errors: tuple[str, ...]


class ObjectEntry(Record):
    """An identity and record kind available for inspection."""

    id: Hash
    kind: str


class ObjectList(Record):
    """A deterministic workspace object inventory."""

    objects: tuple[ObjectEntry, ...]
