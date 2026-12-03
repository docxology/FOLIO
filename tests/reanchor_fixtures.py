"""Small exact-source fixtures for search and explicit relocation reviews."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from folio.contracts import Hash
from folio.reanchor_models import ReanchorDecision, ReanchorReviewSpec
from folio.source import ingest, make_anchor
from folio.storage import Store

REVIEWED_AT: Final = datetime(2026, 11, 6, 12, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class ReanchorSources:
    store: Store
    original_id: Hash
    target_id: Hash
    anchor_id: Hash


def sources(path: Path, target: str = "new quote here") -> ReanchorSources:
    store = Store(path / "workspace")
    original = path / "original.txt"
    _ = original.write_bytes(b"old quote here")
    original_id, _ = ingest(original, store)
    anchor_id, _ = make_anchor(store, original_id, 4, 9)
    revised = path / "revised.txt"
    _ = revised.write_bytes(target.encode())
    target_id, _ = ingest(revised, store, revision_of=original_id)
    return ReanchorSources(store, original_id, target_id, anchor_id)


def review_spec(
    decision: ReanchorDecision = "accepted", candidate: int | None = 0
) -> ReanchorReviewSpec:
    return ReanchorReviewSpec(
        decision=decision,
        selected_candidate=candidate,
        reviewer="reader",
        rationale="reviewed the exact passage and its context",
        reviewed_at=REVIEWED_AT,
    )
