# Token Bucket Rate Limiter - Interviewer Spec

- **Source:** lld/components/todo_token_bucket_rate_limiter.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Per-key in-memory Token Bucket rate limiter supporting bursts up to `capacity`, continuous time-based token refill, and weighted token costs per request.
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `allow(key, tokens=1.0)`, `get_available_tokens(key)`, and `get_retry_after_ms(key, tokens=1.0)`.
  - O(1) per-call lazy refill with no background refill threads.
- **Out of scope:**
  - Idle-bucket memory eviction, custom per-key rate tiers or hierarchical limits, and multi-threaded locking (save for follow-up wrenches).
  - Distributed coordination across multiple hosts (Redis/Lua).

## Opening Prompt (Given Upfront)

Design and implement an in-memory per-key Token Bucket rate limiter. Each key should support bursts up to a configured capacity, refill tokens continuously over time, and allow requests with custom token weights. Callers also need to inspect how many tokens are currently available for a key and how long they must wait before a request of a given cost can succeed. Clarify any rules, time semantics, or edge cases before sketching your design.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Rate limits are tracked independently per string key (`key: str`).
  - All keys share the limiter's configured `capacity` (float) and `refill_rate_per_sec` (float).
  - Every unseen key starts with a full bucket containing `capacity` tokens.
- **Core Business Rules & Limits**
  - Between a key's previous update time `t_prev` and current time `t_now = clock()`, the bucket refills by `(t_now - t_prev) * refill_rate_per_sec / 1000.0`, capped at `capacity`.
  - `allow(key, tokens=1.0)` refills the key's bucket up to `clock()`. If `available >= tokens`, it deducts `tokens` and returns `True`; otherwise it leaves the bucket's token count unchanged (rejected requests never drain tokens) and returns `False`.
  - If `tokens > capacity`, `allow(key, tokens)` always returns `False` without modifying the bucket.
  - `get_available_tokens(key)` returns the current available tokens after refilling to `clock()` (returning `capacity` for an unseen key).
  - `get_retry_after_ms(key, tokens=1.0)` returns `0` if `available >= tokens`, returns `None` if `tokens > capacity` (because the request can never succeed), and otherwise returns the minimum integer milliseconds needed until `tokens` will be available, rounded up with `math.ceil`.
- **Exact Boundaries & Edge Cases**
  - `capacity <= 0` or `refill_rate_per_sec <= 0` in the constructor raises `ValueError`.
  - `tokens <= 0` in `allow` or `get_retry_after_ms` raises `ValueError`.
  - Fractional token capacities, refill rates, and request weights (floats) are valid and must work accurately.
  - Long idle periods must cap available tokens at `capacity` rather than letting tokens grow unboundedly.
  - When `available == tokens` (exact match), the request is allowed and `get_retry_after_ms` returns `0`.
  - Guard against negative elapsed time if a clock ever returns the same timestamp repeatedly (delta 0 adds 0 tokens).
- **API, Return Values & Error Contracts**
  - `TokenBucketRateLimiter(capacity: float, refill_rate_per_sec: float, clock: Callable[[], int] | None = None)`: raises `ValueError` if `capacity <= 0` or `refill_rate_per_sec <= 0`.
  - `allow(key: str, tokens: float = 1.0) -> bool`: raises `ValueError` if `tokens <= 0`; returns `True` if allowed, `False` if rejected.
  - `get_available_tokens(key: str) -> float`: returns current available float tokens.
  - `get_retry_after_ms(key: str, tokens: float = 1.0) -> int | None`: raises `ValueError` if `tokens <= 0`; returns `0`, positive ceiling int milliseconds, or `None` when `tokens > capacity`.
- **Time, Persistence & Concurrency Scope**
  - Time comes from optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds. Default when omitted: `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; no persistence.
  - Single-threaded baseline; no background refill threads.
- **Scale & Non-Functional Targets**
  - `allow`, `get_available_tokens`, and `get_retry_after_ms` must run in O(1) time per call.
  - O(1) memory per active key.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Lazy refill on access vs. background timer:** If the candidate asks whether a background thread should add tokens periodically, bounce back: ask what tradeoffs they see in CPU usage, timing precision, and deterministic unit testing.
- **Read-only queries on unseen keys:** Ask whether calling `get_available_tokens` or `get_retry_after_ms` on a never-seen key should allocate a bucket entry in the map or leave storage untouched until a token is actually consumed (memory DoS considerations).
- **Floating-point precision vs. integer fixed-point math:** If they worry about float drift in `available` or `math.ceil(deficit * 1000.0 / refill_rate_per_sec)`, bounce back and ask how they would avoid off-by-one millisecond rounding errors on exact multiples.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Bounded memory for millions of one-off keys):** "Clients generate millions of ephemeral API keys that send one request and vanish. How do you evict idle buckets once they have refilled to full capacity without losing correctness for still-throttled keys?"
- **Wrench 2 (Per-key tiers, hierarchy, and per-key concurrency):** "We need custom rate tiers per user plus a global limit across all users, under heavy multi-threaded traffic. How do you synchronize updates without one slow key blocking unrelated keys, and what happens if the per-user check passes while the global check rejects?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace a bucket with capacity 4 and refill rate 2 tokens/sec after consuming 4 tokens at t=0. What should `get_retry_after_ms(key, 1.0)` and `get_retry_after_ms(key, 5.0)` return at t=0 and at t=250ms?"
- **Level 2 (Constraint/Property):** "You do not need a background timer to refill continuously; storing only the last token count and last timestamp lets you compute the exact token balance at any future `clock()` reading in O(1)."
- **Level 3 (Conceptual Pivot):** "Split the calculation into a pure refill step (`min(capacity, tokens + elapsed_ms * rate / 1000.0)`) reused by all three methods, and compute retry-after from the remaining deficit `(requested - available)` converted to milliseconds and rounded up."
- **Level 4 (Direct Rescue):** "Store `dict[str, tuple[float, int]]` mapping `key -> (tokens, last_refill_ms)`. On each call, refill using `(now - last_ms) * refill_rate_per_sec / 1000.0` capped at `capacity`. In `allow`, deduct only if `available >= tokens`; in `get_retry_after_ms`, return `None` if `tokens > capacity`, `0` if `available >= tokens`, else `math.ceil((tokens - available) * 1000.0 / refill_rate_per_sec)`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Initial state for unseen keys:** "Does every unseen key start with a full bucket of `capacity` tokens, and are limits tracked independently per key?" (Default: yes, per-key buckets starting full at `capacity`.)
- **Weighted costs and oversize requests:** "Can `allow` and `get_retry_after_ms` take fractional `tokens`, and what happens when `tokens > capacity`?" (Default: float weights supported; `tokens > capacity` returns `False` from `allow` and `None` from `get_retry_after_ms` without mutating state.)
- **Rejected request side effects:** "When a request is rejected because `available < tokens`, does the bucket remain untouched?" (Default: yes, rejected calls never deduct tokens.)
- **Clock and rounding rules:** "Should time use an injectable millisecond monotonic clock, and should `get_retry_after_ms` round up with `math.ceil`?" (Default: yes, `clock: Callable[[], int] | None = None`, `math.ceil` for positive deficits, `0` when ready.)
- **Invalid inputs and concurrency:** "Should non-positive `capacity`, `refill_rate_per_sec`, or `tokens` raise `ValueError`, and is single-threaded lazy refill sufficient for baseline?" (Default: yes to both.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
TokenBucketRateLimiter
  - _capacity: float
  - _refill_rate_per_sec: float
  - _clock: Callable[[], int]
  - _buckets: dict[str, tuple[float, int]]   (key -> (tokens, last_refill_ms))
  --------------------------------
  + allow(key, tokens=1.0) -> bool
  + get_available_tokens(key) -> float
  + get_retry_after_ms(key, tokens=1.0) -> int | None
  - _current_tokens(key, now) -> float
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Lazy on-demand refill computes exact elapsed tokens from `(tokens, last_refill_ms)` in O(1) with zero background threads or timers.
- Keeping read-only queries (`get_available_tokens`, `get_retry_after_ms`) from allocating entries for unseen keys avoids pointless memory growth while keeping the class under 50 lines.
- Skip abstract `RateLimiterStrategy` factories, per-key `Bucket` wrapper classes with locks, and Redis/distributed adapters for the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing structure:** `_buckets: dict[str, tuple[float, int]]` stores `(tokens, last_refill_ms)` for keys that have consumed tokens.
- **Invariants:** For every stored key, `0.0 <= tokens <= _capacity`; elapsed time is clamped with `max(0, now - last_ms)`; rejected calls never deduct tokens; `tokens > _capacity` always rejects and reports `retry_after_ms = None`.
- **Thread safety:** Single-threaded baseline; concurrent use can shard keys across striped locks so hot keys do not serialize unrelated keys.
- **Complexity:** `allow`, `get_available_tokens`, and `get_retry_after_ms` are all O(1) time; space is O(active keys).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections.abc import Callable
import math
import time


class TokenBucketRateLimiter:
    def __init__(
        self,
        capacity: float,
        refill_rate_per_sec: float,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if capacity <= 0 or refill_rate_per_sec <= 0:
            raise ValueError("capacity and refill_rate_per_sec must be positive")
        self._capacity = float(capacity)
        self._refill_rate_per_sec = float(refill_rate_per_sec)
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._buckets: dict[str, tuple[float, int]] = {}

    def _current_tokens(self, key: str, now: int) -> float:
        state = self._buckets.get(key)
        if state is None:
            return self._capacity
        tokens, last_ms = state
        elapsed_ms = max(0, now - last_ms)
        refilled = tokens + elapsed_ms * self._refill_rate_per_sec / 1000.0
        return min(self._capacity, refilled)

    def allow(self, key: str, tokens: float = 1.0) -> bool:
        if tokens <= 0:
            raise ValueError("tokens must be positive")
        if tokens > self._capacity:
            return False
        now = self._clock()
        available = self._current_tokens(key, now)
        if available < tokens:
            if key in self._buckets:
                self._buckets[key] = (available, now)
            return False
        self._buckets[key] = (available - tokens, now)
        return True

    def get_available_tokens(self, key: str) -> float:
        return self._current_tokens(key, self._clock())

    def get_retry_after_ms(self, key: str, tokens: float = 1.0) -> int | None:
        if tokens <= 0:
            raise ValueError("tokens must be positive")
        if tokens > self._capacity:
            return None
        available = self._current_tokens(key, self._clock())
        if available >= tokens:
            return 0
        deficit = tokens - available
        return math.ceil(deficit * 1000.0 / self._refill_rate_per_sec)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_token_bucket_rate_limiter`.
- **Invalid arguments:** Non-positive `capacity`, `refill_rate_per_sec`, or `tokens` in `allow`/`get_retry_after_ms` raises `ValueError`.
- **Burst and non-draining rejections:** Initial burst consumes up to `capacity`; a rejected weighted call (`tokens=2.0` when `1.0` remains) leaves the remaining `1.0` token intact.
- **Continuous refill, ceiling retry-after, and cap:** Partial refill advances fractional tokens, `get_retry_after_ms` rounds up via `math.ceil` (and returns `0` once exact tokens accrue), and long idle time caps at `capacity`.
- **Oversize request handling:** `tokens > capacity` returns `False` from `allow` and `None` from `get_retry_after_ms`.
- **Per-key isolation:** Exhausting `"alice"` does not reduce tokens or increase retry-after for `"bob"` or unseen `"charlie"`.
