# Sliding Window Rate Limiter - Interviewer Spec

- **Source:** lld/components/todo_sliding_window_rate_limiter.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Per-key exact sliding window rate limiter allowing at most `requests_max` accepted requests in any rolling `window_ms` interval.
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `allow(key)`, `get_remaining(key)`, and `get_retry_after_ms(key)`.
  - Exact half-open window boundary semantics and O(1) amortized runtime per accepted request.
- **Out of scope:**
  - Approximate sliding window counters, idle-key memory reaping, and multi-threaded locking (save for follow-up wrenches).
  - Weighted request costs or distributed rate limiting across hosts.

## Opening Prompt (Given Upfront)

Design and implement an in-memory per-key sliding window rate limiter that allows at most a fixed number of accepted requests within any rolling time window. Callers should be able to check and consume quota for a key, query how many requests remain in the current window, and ask how many milliseconds until the next request will be allowed. Clarify exact window boundaries and edge cases before designing your solution.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Quotas are enforced independently per string key (`key: str`).
  - All keys share the configured `requests_max` (int) and `window_ms` (int).
  - Each accepted request counts as 1 unit; requests are unweighted.
- **Core Business Rules & Limits**
  - Enforcement is exact over the rolling window (not an approximation or fixed-bucket counter).
  - `allow(key)` prunes expired timestamps for `key`. If fewer than `requests_max` active timestamps remain, it records `clock()` and returns `True`.
  - Rejected attempts must NOT be recorded and must NOT push back when the next request becomes allowed.
  - `get_remaining(key)` prunes expired timestamps for `key` and returns how many additional requests would currently be allowed (`requests_max - active_count`). An unseen key has `requests_max` remaining.
  - `get_retry_after_ms(key)` prunes expired timestamps for `key`. If a request would currently be allowed, it returns `0`; otherwise it returns `(oldest_active_timestamp + window_ms) - clock()`.
- **Exact Boundaries & Edge Cases**
  - The active window at time `now` is half-open: `(now - window_ms, now]`.
  - A request accepted at timestamp `t` is still active at `t + window_ms - 1` and expires once `now >= t + window_ms`.
  - Multiple requests accepted at the exact same millisecond timestamp are all valid and recorded individually up to `requests_max`.
  - `requests_max <= 0` or `window_ms <= 0` in the constructor is invalid and must raise `ValueError`.
  - For an unseen key or a key whose prior timestamps have all expired, `get_remaining(key)` returns `requests_max` and `get_retry_after_ms(key)` returns `0`.
- **API, Return Values & Error Contracts**
  - `SlidingWindowRateLimiter(requests_max: int, window_ms: int, clock: Callable[[], int] | None = None)`: raises `ValueError` if `requests_max <= 0` or `window_ms <= 0`.
  - `allow(key: str) -> bool`: returns `True` if allowed and recorded, `False` if rejected.
  - `get_remaining(key: str) -> int`: returns non-negative integer count of currently available slots.
  - `get_retry_after_ms(key: str) -> int`: returns `0` if currently allowed, else positive integer milliseconds until the oldest active timestamp expires.
- **Time, Persistence & Concurrency Scope**
  - Time comes from optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds. Default when omitted: `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; no persistence.
  - Single-threaded baseline; concurrency is a follow-up topic.
- **Scale & Non-Functional Targets**
  - `allow`, `get_remaining`, and `get_retry_after_ms` must run in O(1) amortized time per accepted request.
  - Memory per active key is proportional to `requests_max`.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Per-key timestamp storage:** If asked whether to store timestamps in a `collections.deque`, a fixed-size circular array of length `requests_max`, or a plain Python list, bounce back: ask what time and memory tradeoffs each has, especially when pruning expired entries from the front.
- **Removing empty key entries:** Ask whether pruning the last timestamp for a key should also delete the key from the outer map immediately vs. keeping an empty structure, and what happens if millions of one-shot keys hit the limiter.
- **Exact log vs. approximate window counter:** If the candidate asks about memory when `requests_max` is huge (e.g., 100,000 req/min per key), confirm exact enforcement is required for the baseline and note you will revisit approximate approaches after the baseline works.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Memory ceiling at huge `requests_max`):** "A customer sets `requests_max = 100_000` per minute across 100,000 keys, making per-request timestamp storage too large. How would you build an O(1)-memory approximate Sliding Window Counter, and what is its worst-case burst error compared to your exact implementation?"
- **Wrench 2 (Idle-key cleanup and concurrency):** "Millions of short-lived keys call `allow` once and never return, and 64 threads call the limiter concurrently. How do you reclaim idle keys and synchronize per-key state without global lock contention?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "With `requests_max = 2` and `window_ms = 1000`, suppose requests succeed at t=100 and t=500, and a request is rejected at t=700. What should `allow` and `get_retry_after_ms` return at t=1099 and at t=1100?"
- **Level 2 (Constraint/Property):** "Because the clock is monotonic, accepted timestamps for a key arrive in non-decreasing order, so expired timestamps always sit at the oldest end and each timestamp is inserted and removed at most once."
- **Level 3 (Conceptual Pivot):** "Maintain a FIFO sequence of accepted timestamps per key; before every operation, discard timestamps from the front while `oldest <= now - window_ms`, then check its length against `requests_max`."
- **Level 4 (Direct Rescue):** "Store `dict[str, deque[int]]`. In a helper `_prune(key, now)`, pop from the left while `q and q[0] <= now - window_ms`. `allow` appends `now` only if `len(q) < requests_max`, `get_remaining` returns `requests_max - len(q)`, and `get_retry_after_ms` returns `0` if `len(q) < requests_max` else `(q[0] + window_ms) - now`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Exact vs. approximate window:** "Should enforcement be exact over the rolling window rather than a fixed-window or weighted-counter approximation?" (Default: yes, exact sliding window log.)
- **Window boundary inclusivity:** "Is the active window half-open `(now - window_ms, now]`, so a request at `t` expires once `now >= t + window_ms`?" (Default: yes, live through `t + window_ms - 1` and expired at `t + window_ms`.)
- **Rejected requests and duplicate timestamps:** "Should rejected calls be ignored rather than recorded, and are multiple accepted requests at the same millisecond allowed?" (Default: yes, do not record rejected attempts; same-millisecond bursts are valid up to `requests_max`.)
- **Retry-after formula and unseen keys:** "Should `get_retry_after_ms` return `0` when quota is available and `(oldest_active + window_ms) - clock()` when full?" (Default: yes; unseen keys have `requests_max` remaining and `0` retry-after.)
- **Validation and concurrency:** "Should `requests_max <= 0` or `window_ms <= 0` raise `ValueError`, and is a single-threaded baseline sufficient?" (Default: yes to both.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
SlidingWindowRateLimiter
  - _requests_max: int
  - _window_ms: int
  - _clock: Callable[[], int]
  - _logs: dict[str, deque[int]]   (per-key non-decreasing timestamps)
  --------------------------------
  + allow(key) -> bool
  + get_remaining(key) -> int
  + get_retry_after_ms(key) -> int
  - _prune(key, now) -> deque[int] | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A single class mapping `key -> collections.deque[int]` achieves O(1) amortized pruning because monotonic timestamps are appended in non-decreasing order and popped from the left at most once.
- Deleting an empty deque from `_logs` inside `_prune` prevents unbounded map growth for idle keys without adding a separate sweeper thread.
- Skip abstract window-policy interfaces, sub-bucket counter estimators, and distributed Redis sorted-set wrappers until follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structure:** `_logs: dict[str, deque[int]]`, where each deque stores accepted request timestamps in non-decreasing order.
- **Invariants:** After `_prune(key, now)`, every timestamp `t` in `_logs[key]` satisfies `now - _window_ms < t <= now`, `1 <= len(_logs[key]) <= _requests_max` (empty deques are removed), and `_logs[key][0]` is the oldest active request.
- **Thread safety:** Single-threaded baseline; multi-threaded deployments can use striped per-key locks around `_prune` + append.
- **Complexity:** Each accepted timestamp is pushed once and popped at most once, giving O(1) amortized time per call; space is O(active keys * `requests_max`).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import deque
from collections.abc import Callable
import time


class SlidingWindowRateLimiter:
    def __init__(
        self,
        requests_max: int,
        window_ms: int,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if requests_max <= 0 or window_ms <= 0:
            raise ValueError("requests_max and window_ms must be positive")
        self._requests_max = requests_max
        self._window_ms = window_ms
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._logs: dict[str, deque[int]] = {}

    def _prune(self, key: str, now: int) -> deque[int] | None:
        timestamps = self._logs.get(key)
        if timestamps is None:
            return None
        cutoff = now - self._window_ms
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()
        if not timestamps:
            del self._logs[key]
            return None
        return timestamps

    def allow(self, key: str) -> bool:
        now = self._clock()
        timestamps = self._prune(key, now)
        if timestamps is not None and len(timestamps) >= self._requests_max:
            return False
        if timestamps is None:
            timestamps = deque()
            self._logs[key] = timestamps
        timestamps.append(now)
        return True

    def get_remaining(self, key: str) -> int:
        timestamps = self._prune(key, self._clock())
        return self._requests_max - (0 if timestamps is None else len(timestamps))

    def get_retry_after_ms(self, key: str) -> int:
        now = self._clock()
        timestamps = self._prune(key, now)
        if timestamps is None or len(timestamps) < self._requests_max:
            return 0
        return (timestamps[0] + self._window_ms) - now
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_sliding_window_rate_limiter`.
- **Invalid arguments:** Non-positive `requests_max` or `window_ms` raises `ValueError`.
- **Half-open expiry boundary:** A request at `t=100` with `window_ms=1000` is still active at `t=1099` (`retry_after_ms == 1`) and expires at `t=1100` (`remaining == 1`, `retry_after_ms == 0`).
- **Rejected attempts do not shift expiry:** Calling `allow` while full returns `False` without recording a timestamp or changing `get_retry_after_ms`.
- **Sliding oldest timestamp:** After the `t=100` entry expires and a new request is accepted at `t=1100`, the next retry-after tracks the remaining `t=500` request (`400ms`).
- **Per-key isolation:** Exhausting key `"a"` leaves `"b"` and unseen `"c"` unaffected with full quota.
