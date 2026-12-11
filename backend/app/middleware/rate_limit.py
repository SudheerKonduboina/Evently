"""Bounded, thread-safe in-memory rate limiter for single-process local deployment."""

from collections import deque
from collections.abc import Callable
from math import ceil
from threading import Lock
from time import monotonic


class InMemoryRateLimiter:
    """Sliding-window rate limiter with bounded key storage and injectable clock.

    Note: Counters live in process memory and are not shared across multiple workers.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] = monotonic,
        max_entries: int = 10_000,
    ) -> None:
        self._clock = clock
        self._max_entries = max_entries
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Record an attempt for key and return (allowed, retry_after_seconds)."""
        now = self._clock()
        cutoff = now - window_seconds

        with self._lock:
            self._evict_if_needed(now)
            timestamps = self._buckets.get(key)
            if timestamps is None:
                timestamps = deque()
                self._buckets[key] = timestamps

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                oldest = timestamps[0]
                retry_after = max(1, ceil((oldest + window_seconds) - now))
                return False, retry_after

            timestamps.append(now)
            return True, 0

    def _evict_if_needed(self, now: float) -> None:
        if len(self._buckets) < self._max_entries:
            return
        empty_keys = [bucket_key for bucket_key, entries in self._buckets.items() if not entries]
        for bucket_key in empty_keys:
            del self._buckets[bucket_key]
        if len(self._buckets) >= self._max_entries:
            oldest_key = next(iter(self._buckets))
            del self._buckets[oldest_key]
