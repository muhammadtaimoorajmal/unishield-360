"""In-process sliding-window limiter for failed sign-in attempts.

Counts *failures* only, per client address and per account, so a forgotten password
cannot lock a user out of a working session and an attacker cannot spray one address.
State lives in memory: it resets on restart and is per process. A shared store
(Redis) replaces it when the API runs as several processes (Module 16).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class FailureLimiter:
    def __init__(self, max_failures: int, window_seconds: float) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        entries = self._failures[key]
        while entries and now - entries[0] >= self.window_seconds:
            entries.popleft()
        if not entries:
            self._failures.pop(key, None)
        return entries

    def retry_after(self, *keys: str, now: float | None = None) -> int:
        """Seconds until another attempt is allowed (0 = allowed now)."""
        now = time.monotonic() if now is None else now
        wait = 0.0
        with self._lock:
            for key in keys:
                entries = self._prune(key, now)
                if len(entries) >= self.max_failures:
                    wait = max(wait, self.window_seconds - (now - entries[0]))
        return int(wait) + 1 if wait > 0 else 0

    def record_failure(self, *keys: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            for key in keys:
                self._failures[key].append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)
