"""
Token Bucket Rate Limiter

Design a per-key Token Bucket rate limiter that supports bursts up to capacity,
continuous token replenishment over time, and weighted token costs per request.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- Every unseen key begins with a full bucket containing capacity tokens.
- Between calls at t_prev and t_now, the bucket refills by:
    (t_now - t_prev) * refill_rate_per_sec / 1000.0
  capped at capacity.

Public API:

- TokenBucketRateLimiter(capacity: float, refill_rate_per_sec: float,
  clock: Callable[[], int] | None = None): raises ValueError if capacity <= 0 or
  refill_rate_per_sec <= 0.
- allow(key: str, tokens: float = 1.0) -> bool: raises ValueError if tokens <= 0.
  Refills key's bucket up to clock(). If available >= tokens, deducts tokens and
  returns True. Otherwise leaves the bucket unchanged and returns False. If
  tokens > capacity, always returns False without modifying the bucket.
- get_available_tokens(key: str) -> float: returns current available tokens for key
  after refilling to clock() (returns capacity for an unseen key).
- get_retry_after_ms(key: str, tokens: float = 1.0) -> int | None: raises ValueError
  if tokens <= 0. Returns None if tokens > capacity (the request can never succeed).
  Returns 0 if available >= tokens; otherwise returns the minimum integer milliseconds
  (rounded up with math.ceil) until tokens will be available.

Complexity Targets:

- allow, get_available_tokens, get_retry_after_ms: O(1) time per call.

Follow-up Extensions:

1. Evict idle key buckets after they refill to full capacity to bound memory usage.
2. Support per-key custom rate tiers and hierarchical limits (per-user + global).
3. Make bucket updates thread-safe per key without blocking unrelated keys.
"""

from __future__ import annotations

from collections.abc import Callable


class TokenBucketRateLimiter:
    def __init__(
        self,
        capacity: float,
        refill_rate_per_sec: float,
        clock: Callable[[], int] | None = None,
    ) -> None:
        raise NotImplementedError

    def allow(self, key: str, tokens: float = 1.0) -> bool:
        raise NotImplementedError

    def get_available_tokens(self, key: str) -> float:
        raise NotImplementedError

    def get_retry_after_ms(self, key: str, tokens: float = 1.0) -> int | None:
        raise NotImplementedError
