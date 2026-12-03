"""Thread-safe least-recently-used maps bounded by entry count and declared weight."""

from collections import OrderedDict
from collections.abc import Hashable
from threading import Lock


class BoundedLru[K: Hashable, V]:
    """Retain immutable values under explicit count and weight budgets.

    Values must be immutable or treated as read-only by every reader. A value whose
    declared weight exceeds the whole budget is refused rather than evicting peers.
    """

    def __init__(self, *, max_entries: int, max_weight: int) -> None:
        """Fix both positive budgets for the lifetime of the map."""
        if max_entries < 1 or max_weight < 1:
            message = "Cache budgets must be positive"
            raise ValueError(message)
        self._max_entries: int = max_entries
        self._max_weight: int = max_weight
        self._entries: OrderedDict[K, tuple[V, int]] = OrderedDict()
        self._weight: int = 0
        self._lock: Lock = Lock()

    def get(self, key: K) -> V | None:
        """Return a retained value and mark it most recently used."""
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            self._entries.move_to_end(key)
            return item[0]

    def put(self, key: K, value: V, weight: int) -> bool:
        """Retain a value, evicting least recently used peers; refuse oversized values."""
        if not 0 <= weight <= self._max_weight:
            return False
        with self._lock:
            previous = self._entries.pop(key, None)
            if previous is not None:
                self._weight -= previous[1]
            while self._entries and (
                self._weight + weight > self._max_weight or len(self._entries) >= self._max_entries
            ):
                _, (_, removed) = self._entries.popitem(last=False)
                self._weight -= removed
            self._entries[key] = (value, weight)
            self._weight += weight
            return True

    def clear(self) -> None:
        """Release every retained value."""
        with self._lock:
            self._entries.clear()
            self._weight = 0

    def usage(self) -> tuple[int, int]:
        """Report retained entry count and declared weight."""
        with self._lock:
            return len(self._entries), self._weight
