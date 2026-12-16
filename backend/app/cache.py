"""Small in-process cache with expiry.

Good enough while the API runs as a single process. With several workers each
one keeps its own copy, and that would be the moment to move to Redis.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable
from typing import Any


class TTLCache:
    def __init__(
        self,
        ttl_seconds: float,
        max_entries: int = 128,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._entries: dict[Hashable, tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get_or_compute(self, key: Hashable, compute: Callable[[], Any]) -> tuple[Any, bool]:
        """Return ``(value, hit)``. ``compute`` only runs when there is no fresh entry.

        The lock is held while computing, so a burst of identical requests
        computes the value once instead of once per request.
        """
        with self._lock:
            now = self._clock()
            entry = self._entries.get(key)
            if entry is not None and entry[0] > now:
                self.hits += 1
                return entry[1], True

            self.misses += 1
            value = compute()
            self._drop_expired(now)
            if len(self._entries) >= self.max_entries:
                # Entries are inserted in order, so the first one is the oldest.
                self._entries.pop(next(iter(self._entries)))
            self._entries[key] = (now + self.ttl_seconds, value)
            return value, False

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)

    def _drop_expired(self, now: float) -> None:
        for key in [k for k, (expires_at, _) in self._entries.items() if expires_at <= now]:
            del self._entries[key]
