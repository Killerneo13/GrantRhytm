"""Simple in-memory limiter for failed logins (sliding window).

Good enough for one backend process. With several processes/servers you would
keep the counters in a shared store (e.g. Redis or a table).
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from app.core.errors import TooManyRequests


class LoginRateLimiter:
    def __init__(self, limit: int, window_sec: int) -> None:
        self.limit = limit
        self.window_sec = window_sec
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._failures[key]
        while bucket and now - bucket[0] > self.window_sec:
            bucket.popleft()
        return bucket

    def check(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            bucket = self._prune(key, now)
            if len(bucket) >= self.limit:
                retry_after = int(self.window_sec - (now - bucket[0])) + 1
                raise TooManyRequests("Too many failed login attempts. Try again later.",
                                      details={"retry_after_sec": retry_after})

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._failures.clear()
            else:
                self._failures.pop(key, None)
