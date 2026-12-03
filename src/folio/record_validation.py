"""Operation-owned semantic validation and citation eligibility for reference closures."""

from collections.abc import Mapping
from typing import Final

from pydantic import ValidationError

from folio.contracts import FolioError, Hash, canonical_bytes, record_id
from folio.record_checks import validate_one
from folio.record_graph import dependency_order, required_records
from folio.record_types import AnyRecord, parse_record
from folio.report_eligibility import RecordEligibility
from folio.source_objects import ObjectReadBudgetError, ObjectReadLimits, SourceObjects
from folio.source_verification import (
    SourceUnavailableError,
    SourceVerification,
    SourceVerificationDeadlineError,
)
from folio.storage import Store

_REASON_LIMIT: Final = 64
_REASON_CHARACTERS: Final = 2048
_NO_PENDING: Final[frozenset[Hash]] = frozenset()


def _dependency_reasons(dependencies: tuple[RecordEligibility, ...]) -> tuple[str, ...]:
    reasons = tuple(dict.fromkeys(reason for item in dependencies for reason in item.reasons))
    bounded = tuple(reason[:_REASON_CHARACTERS] for reason in reasons[:_REASON_LIMIT])
    if len(reasons) > _REASON_LIMIT:
        return (*bounded, f"Additional verification reasons: {len(reasons) - _REASON_LIMIT}")
    return bounded


class RecordValidation:
    """Memoize closure observations only within one caller-owned source operation.

    The mutable observation map avoids repeated semantic checks. Stored records
    are hash/version-bound through SourceObjects; pending records are validated
    as strict canonical inputs before they can be published.
    """

    def __init__(
        self,
        store: Store,
        records: Mapping[Hash, AnyRecord],
        *,
        sources: SourceVerification,
        pending_ids: frozenset[Hash] = _NO_PENDING,
        read_limits: ObjectReadLimits | None = None,
    ) -> None:
        """Bind a graph snapshot and explicitly distinguish unpublished records."""
        self._store: Store = store
        self._records: Mapping[Hash, AnyRecord] = records
        self._sources: SourceVerification = sources
        self._pending: frozenset[Hash] = pending_ids
        self._objects: SourceObjects = SourceObjects(store, limits=read_limits)
        self._observations: dict[Hash, RecordEligibility] = {}

    def _record(self, identity: Hash) -> AnyRecord:
        record = self._records.get(identity)
        if record is None:
            message = f"Referenced record is unavailable: {identity}"
            raise SourceUnavailableError(message)
        if record_id(record) != identity:
            message = f"Record differs from its immutable identity: {identity}"
            raise FolioError(message)
        parsed = parse_record(canonical_bytes(record))
        if identity not in self._pending:
            stored = self._objects.record(identity, type(record))
            if stored != parsed:
                message = f"Stored record changed after graph loading: {identity}"
                raise FolioError(message)
        return parsed

    def _observe_one(self, identity: Hash) -> RecordEligibility:
        try:
            record = self._record(identity)
            dependencies = tuple(
                self._observations[target]
                for target in sorted(required_records(record))
                if self._observations[target].state != "verified"
            )
            if dependencies:
                mismatch = any(item.state == "mismatch" for item in dependencies)
                return RecordEligibility(
                    state="mismatch" if mismatch else "unavailable",
                    reasons=_dependency_reasons(dependencies),
                )
            validate_one(record, self._store, self._records, self._sources)
        except (ObjectReadBudgetError, SourceVerificationDeadlineError):
            raise
        except (SourceUnavailableError, OSError) as error:
            return RecordEligibility(state="unavailable", reasons=(str(error),))
        except (FolioError, ValidationError) as error:
            return RecordEligibility(state="mismatch", reasons=(str(error),))
        return RecordEligibility(state="verified")

    def observe(self, root_ids: tuple[Hash, ...]) -> Mapping[Hash, RecordEligibility]:
        """Observe complete required closures, without hiding failures in raw history."""
        for identity in dependency_order(self._records, root_ids):
            if identity not in self._observations:
                self._observations[identity] = self._observe_one(identity)
        self._objects.revalidate()
        return dict(self._observations)

    def validate(self, root_ids: tuple[Hash, ...]) -> None:
        """Refuse any candidate whose full required reference closure is unverified."""
        observations = self.observe(root_ids)
        errors = tuple(
            f"{identity}: {reason}"
            for identity in root_ids
            if observations[identity].state != "verified"
            for reason in observations[identity].reasons
        )
        if errors:
            raise FolioError("; ".join(errors))
