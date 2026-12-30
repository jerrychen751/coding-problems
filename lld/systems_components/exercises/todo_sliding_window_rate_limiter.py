"""
Sliding Window Rate Limiter

Design a per-key exact Sliding Window Log rate limiter that allows at most
requests_max accepted requests within any rolling window_ms interval.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- The active window at time now is half-open: (now - window_ms, now].
- A request accepted at timestamp t expires once now >= t + window_ms.

Public API:

- SlidingWindowRateLimiter(requests_max: int, window_ms: int,
  clock: Callable[[], int] | None = None): raises ValueError if requests_max <= 0 or
  window_ms <= 0.
- allow(key: str) -> bool: prunes expired timestamps for key. If fewer than
  requests_max active timestamps remain, records clock() and returns True; otherwise
  does NOT record the rejected attempt and returns False.
- get_remaining(key: str) -> int: prunes expired timestamps for key and returns how
  many additional requests would currently be allowed.
- get_retry_after_ms(key: str) -> int: prunes expired timestamps for key. Returns 0 if
  a request would currently be allowed; otherwise returns
  (oldest_active_timestamp + window_ms) - clock().

Complexity Targets:

- allow, get_remaining, get_retry_after_ms: O(1) amortized per accepted request.

Follow-up Extensions:

1. Implement an approximate Sliding Window Counter in O(1) memory per key and compare
   its worst-case burst error against the exact log.
2. Add memory cleanup for idle keys whose timestamps have all expired.
3. Make the limiter thread-safe under high concurrency.
"""

from __future__ import annotations

from collections.abc import Callable


class SlidingWindowRateLimiter:
    def __init__(
        self,
        requests_max: int,
        window_ms: int,
        clock: Callable[[], int] | None = None,
    ) -> None:
        raise NotImplementedError

    def allow(self, key: str) -> bool:
        raise NotImplementedError

    def get_remaining(self, key: str) -> int:
        raise NotImplementedError

    def get_retry_after_ms(self, key: str) -> int:
        raise NotImplementedError
