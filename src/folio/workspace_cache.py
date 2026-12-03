"""Process-wide bounded caches shared by read-only live workspace projections.

Record snapshots revalidate every file version on each load. Projections are keyed by
``workspace_digest`` over content-addressed record IDs, so an identical ID set always
denotes identical record content. Extractions re-hash live objects before reuse.
"""

from collections.abc import Callable, Hashable
from typing import Final

from folio.bounded_lru import BoundedLru
from folio.bounded_records import RecordSnapshotCache
from folio.literal_index import ExtractionIndex

MAX_RECORD_SNAPSHOTS: Final = 8
MAX_RECORD_SNAPSHOT_BYTES: Final = 128 * 1024 * 1024
MAX_PROJECTIONS: Final = 64
MAX_PROJECTION_WEIGHT: Final = 400_000

RECORD_SNAPSHOTS: Final[RecordSnapshotCache] = BoundedLru(
    max_entries=MAX_RECORD_SNAPSHOTS, max_weight=MAX_RECORD_SNAPSHOT_BYTES
)
LITERAL_INDEX: Final = ExtractionIndex()
_PROJECTION_CLEARS: Final[list[Callable[[], None]]] = []


def projection_cache[K: Hashable, V]() -> BoundedLru[K, V]:
    """Create one registered projection cache bounded by entries and declared rows."""
    cache: BoundedLru[K, V] = BoundedLru(
        max_entries=MAX_PROJECTIONS, max_weight=MAX_PROJECTION_WEIGHT
    )
    _PROJECTION_CLEARS.append(cache.clear)
    return cache


def clear_caches() -> None:
    """Release every retained snapshot, projection and extraction in this process."""
    RECORD_SNAPSHOTS.clear()
    LITERAL_INDEX.clear()
    for clear in _PROJECTION_CLEARS:
        clear()
