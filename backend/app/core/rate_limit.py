"""In-memory sliding-window counter (Phase 1, per process): failed login attempts, and every
request to the pre-launch waitlist.

Replace with a shared store before running more than one instance (docs/PROGRESS.md).
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

_GC_EVERY = 256


class SlidingWindowRateLimiter:
    def __init__(
        self,
        max_attempts: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self.max_attempts = max_attempts
        self.window_seconds = float(window_seconds)
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._ops = 0

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._failures.get(key)
        if bucket is None:
            return deque()
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            del self._failures[key]
        return bucket

    def _maybe_gc(self, now: float) -> None:
        self._ops += 1
        if self._ops % _GC_EVERY:
            return
        for key in list(self._failures):
            self._prune(key, now)

    def check(self, key: str) -> int | None:
        """None when `key` may proceed, else the whole seconds to wait before retrying."""
        with self._lock:
            now = self._clock()
            bucket = self._prune(key, now)
            if len(bucket) < self.max_attempts:
                return None
            retry_after = bucket[0] + self.window_seconds - now
            return max(1, math.ceil(retry_after))

    def record_attempt(self, key: str) -> None:
        """Count one event against `key` (a failed login, or any waitlist request)."""
        with self._lock:
            now = self._clock()
            self._maybe_gc(now)
            self._prune(key, now)
            self._failures.setdefault(key, deque()).append(now)

    def record_failure(self, key: str) -> None:
        self.record_attempt(key)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
