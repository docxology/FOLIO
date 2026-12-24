"""The closed record registry and operation-owned workspace validation boundary."""

import fcntl
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass

from pydantic import ValidationError

from folio.action_models import InquiryAction, InquiryActionOutcome
from folio.assessment import Assessment
from folio.bounded_records import (
    RECORD_READ_LIMITS,
    admit_record_append,
    load_bounded_records,
)
from folio.bundle_files import directory_handle
from folio.contracts import FolioError, Hash, canonical_bytes, record_id
from folio.inquiry_models import InquiryObject
from folio.record_graph import dependency_order
from folio.record_types import ADAPTER, MODELS, AnyRecord, parse_record
from folio.record_validation import RecordValidation
from folio.source_objects import ObjectReadLimits
from folio.source_verification import SourceVerification
from folio.storage import Store

__all__ = [
    "ADAPTER",
    "MODELS",
    "AnyRecord",
    "RecordWriteLimits",
    "check_record",
    "load_records",
    "load_verified_records",
    "parse_record",
    "put_prepared_records",
    "put_record",
    "put_records",
    "verify_workspace",
]


@dataclass(frozen=True, slots=True)
class RecordWriteLimits:
    """Bound metadata loading and source replay for a semantic append."""

    max_records: int
    source_reads: ObjectReadLimits
    deadline: float | None = None


@contextmanager
def _record_publication(store: Store) -> Generator[None]:
    """Serialize cooperating lineage publishers without adding a store object."""
    with directory_handle(store.workspace / "records") as directory:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            message = "A lineage record is already being published. Try again."
            raise FolioError(message) from error
        yield


def _candidate(record: AnyRecord) -> AnyRecord:
    try:
        return parse_record(canonical_bytes(record))
    except ValidationError as error:
        message = f"Invalid {record.kind} record shape: {error}"
        raise FolioError(message) from error


def load_records(store: Store) -> Mapping[Hash, AnyRecord]:
    """Load only hash-verified canonical records from an intact object store."""
    errors = store.verify_files()
    if errors:
        raise FolioError("; ".join(errors))
    records: dict[Hash, AnyRecord] = {}
    for digest, data in store.iter_record_bytes():
        record = parse_record(data)
        if canonical_bytes(record) != data:
            message = f"Noncanonical record: {digest}"
            raise FolioError(message)
        records[digest] = record
    return records


def check_record(record: AnyRecord, store: Store, records: Mapping[Hash, AnyRecord]) -> None:
    """Check the candidate and its complete required source/reference closure."""
    candidate = _candidate(record)
    identity = record_id(candidate)
    known = {**records, identity: candidate}
    with SourceVerification(store, known) as sources:
        RecordValidation(store, known, sources=sources, pending_ids=frozenset({identity})).validate(
            (identity,)
        )


def put_record(record: AnyRecord, store: Store, *, limits: RecordWriteLimits | None = None) -> Hash:
    """Publish one strict record only after its full required closure verifies."""
    return put_records((record,), store, limits=limits)[0]


def _verify_workspace_snapshot(
    store: Store,
) -> tuple[Mapping[Hash, AnyRecord], tuple[str, ...]]:
    """Bind closure verification and its diagnostics to one loaded record graph."""
    try:
        records = load_records(store)
        with SourceVerification(store, records) as sources:
            observations = RecordValidation(store, records, sources=sources).observe(tuple(records))
            failures = tuple(
                f"{identity}: {reason}"
                for identity, observation in observations.items()
                if observation.state != "verified"
                for reason in observation.reasons
            )
    except (FolioError, OSError, ValidationError) as error:
        return {}, (str(error),)
    return records, failures


def load_verified_records(store: Store) -> Mapping[Hash, AnyRecord]:
    """Load and return the graph whose complete required closure was verified."""
    records, errors = _verify_workspace_snapshot(store)
    if errors:
        raise FolioError("; ".join(errors))
    return records


def verify_workspace(store: Store) -> tuple[str, ...]:
    """Verify immutable bytes and complete typed closures without rewriting history."""
    _, errors = _verify_workspace_snapshot(store)
    return errors


def put_records(
    records: tuple[AnyRecord, ...],
    store: Store,
    *,
    limits: RecordWriteLimits | None = None,
) -> tuple[Hash, ...]:
    """Validate a graph, then append its dependencies before their consumers.

    An I/O failure may leave an already published, dependency-complete prefix.
    This is not a multi-object transaction. Returned IDs retain caller order.
    """
    candidates = tuple(_candidate(record) for record in records)
    admission = (
        _record_publication(store)
        if any(
            isinstance(record, (InquiryObject, Assessment, InquiryAction, InquiryActionOutcome))
            for record in candidates
        )
        else nullcontext()
    )
    with admission:
        retained = (
            load_bounded_records(store, limits.max_records) if limits else load_records(store)
        )
        return _put_candidates(candidates, store, retained, limits)


def put_prepared_records(
    prepare: Callable[[Mapping[Hash, AnyRecord]], tuple[AnyRecord, ...]],
    store: Store,
    *,
    limits: RecordWriteLimits,
) -> tuple[Hash, ...]:
    """Build and append lineage-dependent records against one serialized bounded snapshot."""
    with _record_publication(store):
        retained = load_bounded_records(store, limits.max_records)
        candidates = tuple(_candidate(record) for record in prepare(retained))
        return _put_candidates(candidates, store, retained, limits)


def _put_candidates(
    candidates: tuple[AnyRecord, ...],
    store: Store,
    retained: Mapping[Hash, AnyRecord],
    limits: RecordWriteLimits | None,
) -> tuple[Hash, ...]:
    identities = tuple(record_id(record) for record in candidates)
    pending = dict(zip(identities, candidates, strict=True))
    known = {**retained, **pending}
    admit_record_append(
        retained,
        candidates,
        max_records=limits.max_records if limits else None,
    )
    order = dependency_order(known, identities)
    with SourceVerification(
        store,
        known,
        read_limits=limits.source_reads if limits else None,
        deadline=limits.deadline if limits else None,
    ) as sources:
        RecordValidation(
            store,
            known,
            sources=sources,
            pending_ids=frozenset(pending),
            read_limits=RECORD_READ_LIMITS if limits else None,
        ).validate(identities)
    for identity in order:
        if identity in pending:
            _ = store.put_record(pending[identity])
    return identities
