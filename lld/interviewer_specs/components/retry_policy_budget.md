# Retry Policy with Exponential Backoff, Jitter, and Retry Budget - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Configurable synchronous retry executor supporting a retryable exception predicate, max attempts, capped exponential backoff with pluggable jitter (none, full, or decorrelated jitter via an injectable RNG), overall max elapsed deadline, and a shared rolling-window retry budget that caps retries as a ratio of recent total requests (plus a minimum floor) to stop retry storms; fully deterministic via injectable clock, sleep, and random functions.
- **Out of scope:** Async/await execution, server `Retry-After` response parsing (held as a wrench), per-attempt execution timeouts interrupting hung threads (held as a wrench), and distributed cross-host retry budgets.

## Opening Prompt (Given Upfront)

Design a reusable retry policy and executor for wrapping unreliable downstream calls. It should retry only transient failures with capped exponential backoff and jitter, stop if an overall request deadline would be exceeded, and enforce a shared rolling retry budget so a degraded dependency does not trigger a retry storm across callers.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A `RetryPolicy` holds immutable retry settings: `max_attempts` (total tries including the initial attempt), `base_delay_ms`, `max_delay_ms`, `multiplier` (default 2.0), jitter mode (`NONE`, `FULL`, or `DECORRELATED`), optional `max_elapsed_ms` deadline, and `is_retryable(exc) -> bool` predicate.
  - A `RetryBudget` is a separate shared object (optionally attached to one or more executors targeting the same dependency) configured with a rolling `window_ms`, `max_retry_ratio` (for example, `0.2` meaning retries may not exceed 20% of recent requests), and `min_retries_per_window` (a small baseline floor, e.g., 10, so low-traffic services can still retry).
  - An executor runs `execute(fn)` where `fn` is a zero-argument callable.
- **Core Business Rules & Limits**
  - Every `execute(fn)` call records an initial request attempt against the retry budget (if configured) and executes `fn()`. If `fn()` returns a value, return it immediately.
  - If `fn()` raises an exception:
    - If `is_retryable(exc)` is `False`, do not retry; re-raise `exc` immediately.
    - If attempts have reached `max_attempts`, re-raise the last exception.
    - Compute the next backoff delay (capped at `max_delay_ms`) with the selected jitter mode.
    - Check overall deadline (`max_elapsed_ms`): if `now + delay_ms > start_ms + max_elapsed_ms` (or if `now >= start_ms + max_elapsed_ms`), do not sleep or retry; re-raise the last exception (or clamp delay only if candidate explicitly argues for clamping and clarifies it; default is skipping retry if the required backoff pushes past the deadline, or never sleeping past the deadline).
    - Check the rolling `RetryBudget`: a retry is allowed only if adding one retry keeps retries within `max(min_retries_per_window, floor(recent_requests * max_retry_ratio))` over the rolling `window_ms` (where `recent_requests` counts initial requests recorded via `record_request()`, not retries). If budget is exhausted, do not sleep or retry; re-raise the last exception directly.
  - Sleeping between attempts invokes an injectable `sleep_fn(delay_ms)` so unit tests advance a fake clock without real waiting.
- **Exact Boundaries & Edge Cases**
  - `max_attempts == 1` means execute once and never retry.
  - Constructor validation: `max_attempts >= 1`, `base_delay_ms >= 0`, `max_delay_ms >= base_delay_ms`, `multiplier >= 1.0`, `window_ms > 0`, `0.0 <= max_retry_ratio <= 1.0`, `min_retries_per_window >= 0`; raise `ValueError` on invalid config.
  - Rolling budget window boundary is half-open: events recorded at `t` are expired when `now - t >= window_ms`.
  - Jitter bounds:
    - `NONE`: exact `min(max_delay_ms, base_delay_ms * (multiplier ** (attempt - 1)))`.
    - `FULL`: uniformly chosen in `[0, cap_delay_ms]`.
    - `DECORRELATED`: uniformly chosen in `[base_delay_ms, prev_delay_ms * 3]`, capped at `max_delay_ms` (with `prev_delay_ms` initialized to `base_delay_ms`).
  - Overflow safety: very large attempt counts must clamp exponential growth to `max_delay_ms` without floating-point overflow.
  - Non-retryable errors do not consume retry budget tokens (only actual retries consume retry budget; initial attempts count toward total request volume).
- **API, Return Values & Error Contracts**
  - `RetryExecutor(policy, budget=None, clock=None, sleep_fn=None, rng=None)`
  - `execute(fn: Callable[[], T]) -> T`
  - `RetryBudget(window_ms, max_retry_ratio, min_retries_per_window=0, clock=None)` with `record_request()`, `try_acquire_retry() -> bool`, and inspection helpers (for example, current retry ratio or stats).
  - Raise `ValueError` on invalid parameters; propagate the last exception from `fn` when retries stop.
- **Time, Persistence & Concurrency Scope**
  - Injectable monotonic integer-ms clock (`clock: Callable[[], int] | None = None`), injectable `sleep_fn(ms: int) -> None`, and injectable `rng` (e.g., `random.Random`) for deterministic testing.
  - Purely in-memory. Single-threaded baseline is acceptable for `execute`, with `RetryBudget` thread-safety probed since budgets are shared across concurrent callers to the same downstream service.
- **Scale & Non-Functional Targets**
  - Delay calculation is O(1) time.
  - `RetryBudget` must bound memory and prune stale timestamps cleanly even under thousands of requests per second.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Exact retry-budget window tracking: exact per-event timestamps vs. bucketed time slices vs. token-bucket approximation, and the memory vs. precision tradeoff at high QPS.
- Deadline boundary behavior when `delay_ms` exceeds remaining time before `max_elapsed_ms`: abort immediately vs. clamp sleep to remaining time and try one last attempt.
- Budget accounting denominator: counting retries as a fraction of initial requests only vs. total attempts (initial + retries), and how that shifts the effective amplification factor.
- Error signaling when retries stop due to budget exhaustion vs. max attempts: re-raising the original dependency exception vs. wrapping it with diagnostic metadata.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Server `Retry-After` Hints):** Downstream HTTP 429/503 responses include a `retry_after_ms` hint on the exception. Ask how the policy should respect `retry_after_ms` (for example, taking `max(computed_delay, retry_after_ms)`), while still honoring `max_elapsed_ms` and the retry budget.
- **Wrench 2 (Per-Attempt Timeout Combined with Overall Deadline):** Add a `per_attempt_timeout_ms` alongside the overall `max_elapsed_ms` so a single hung call cannot eat the entire deadline budget. Ask how to compute each attempt's effective timeout as `min(per_attempt_timeout_ms, remaining_deadline_ms)` and how to treat attempt timeouts as retryable failures.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose a service receives only 1 request per second and that request fails transiently. With `max_retry_ratio = 0.2` and no floor, what happens to the retry?
- **Level 2 (Constraint/Property):** Separating pure backoff/jitter calculation from stateful execution and rolling-window budget tracking makes every rule independently testable without real sleeps or randomness.
- **Level 3 (Conceptual Pivot):** Compute `attempt_delay` deterministically from `(attempt, prev_delay, rng)`, check retryability, attempt cap, deadline, and `budget.try_acquire_retry()` strictly in that order so a denied deadline never wastes a retry budget token.
- **Level 4 (Direct Rescue):** In `execute(fn)`, record `start = clock()`, call `budget.record_request()`, and loop `attempt = 1..max_attempts`: call `fn()`, catch `exc`; if `not is_retryable(exc)` or `attempt == max_attempts`, re-raise; compute `delay_ms` via the jitter formula; if `max_elapsed_ms is not None and clock() + delay_ms > start + max_elapsed_ms`, re-raise; if `budget and not budget.try_acquire_retry()`, re-raise; call `sleep_fn(delay_ms)` and continue. In `RetryBudget`, prune timestamps older than `now - window_ms` before checking `len(retries) + 1 <= max(min_retries_per_window, int(len(requests) * max_retry_ratio))`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Retry budget accounting:** "Should `max_retry_ratio` be computed against recent initial requests only, and should a minimum floor (`min_retries_per_window`) keep low-traffic services able to retry?" (Default assumption: yes, ratio over initial requests with an additive floor `max(min_retries_per_window, floor(requests * ratio))`.)
- **2. Order of abort checks:** "When an attempt fails, should we check retryability, `max_attempts`, `max_elapsed_ms` deadline, and `RetryBudget` in that order so a deadline-expired call never consumes a retry budget token?" (Default assumption: yes.)
- **3. Deadline overshoot behavior:** "If `clock() + computed_delay_ms > start_ms + max_elapsed_ms`, should we stop immediately and re-raise rather than sleeping past the deadline?" (Default assumption: yes, skip retry and re-raise the last exception.)
- **4. Determinism hooks:** "Should clock, sleep, and RNG all be injectable so unit tests run with zero wall-clock sleeps and deterministic jitter?" (Default assumption: yes.)
- **5. Thread safety on shared `RetryBudget`:** "Since multiple callers share one `RetryBudget` per dependency, should `RetryBudget` guard its rolling window with a lock?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
JitterMode (Enum: NONE, FULL, DECORRELATED)

RetryPolicy (dataclass, frozen)
  +-- max_attempts: int
  +-- base_delay_ms: int
  +-- max_delay_ms: int
  +-- multiplier: float
  +-- jitter: JitterMode
  +-- max_elapsed_ms: int | None
  +-- is_retryable: Callable[[Exception], bool]

RetryBudget
  +-- _lock: threading.Lock
  +-- _requests: deque[int]
  +-- _retries: deque[int]
  +-- record_request() -> None
  +-- try_acquire_retry() -> bool

RetryExecutor
  +-- _policy: RetryPolicy
  +-- _budget: RetryBudget | None
  +-- _clock / _sleep_fn / _rng
  +-- execute(fn) -> T
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses two `deque[int]` timestamp logs inside `RetryBudget` instead of a custom ring-buffered bucketed counter; exact semantics in ~25 lines, with a clear upgrade path to fixed time buckets if QPS exceeds ~10k/s.
- Keeps backoff math in one short helper method instead of creating a Strategy class hierarchy (`BackoffStrategy`, `FullJitterStrategy`, `DecorrelatedJitterStrategy`).
- Omits async coroutines, `Retry-After` HTTP header parsing, and per-attempt thread interruption until asked as wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `collections.deque[int]` for `_requests` and `_retries` timestamps inside `RetryBudget`, guarded by a `threading.Lock`; immutable `RetryPolicy` dataclass.
- **Key invariants:**
  - Half-open rolling window: timestamps `t` with `now - t >= window_ms` are pruned before every budget decision.
  - Non-retryable exceptions, exhausted `max_attempts`, and missed `max_elapsed_ms` deadlines NEVER consume a token from `RetryBudget`.
  - Exponential delay clamps before float overflow (`cap = min(max_delay_ms, base_delay_ms * (multiplier ** (attempt - 1)))` guarded against large exponents).
- **Complexity:** O(1) for delay calculation; O(1) amortized per request/retry in `RetryBudget` (each timestamp enters and leaves its deque once); O(R) space where R is events inside `window_ms`.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import math
import random
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import TypeVar

T = TypeVar("T")


class JitterMode(Enum):
    NONE = "none"
    FULL = "full"
    DECORRELATED = "decorrelated"


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_ms: int = 100
    max_delay_ms: int = 5_000
    multiplier: float = 2.0
    jitter: JitterMode = JitterMode.FULL
    max_elapsed_ms: int | None = None
    is_retryable: Callable[[Exception], bool] = lambda _e: True


class RetryBudget:
    def __init__(self, window_ms: int, max_retry_ratio: float, min_retries_per_window: int = 0, clock: Callable[[], int] | None = None) -> None:
        if window_ms <= 0 or not (0.0 <= max_retry_ratio <= 1.0) or min_retries_per_window < 0:
            raise ValueError("invalid retry budget config")
        self._window_ms, self._ratio, self._floor = window_ms, max_retry_ratio, min_retries_per_window
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._lock = threading.Lock()
        self._requests: deque[int] = deque()
        self._retries: deque[int] = deque()

    def _prune(self, now: int) -> None:
        cutoff = now - self._window_ms
        while self._requests and self._requests[0] <= cutoff:
            self._requests.popleft()
        while self._retries and self._retries[0] <= cutoff:
            self._retries.popleft()

    def record_request(self) -> None:
        with self._lock:
            now = self._clock()
            self._prune(now)
            self._requests.append(now)

    def try_acquire_retry(self) -> bool:
        with self._lock:
            now = self._clock()
            self._prune(now)
            allowed = max(self._floor, math.floor(len(self._requests) * self._ratio))
            if len(self._retries) + 1 > allowed:
                return False
            self._retries.append(now)
            return True


class RetryExecutor:
    def __init__(self, policy: RetryPolicy, budget: RetryBudget | None = None, clock: Callable[[], int] | None = None, sleep_fn: Callable[[int], None] | None = None, rng: random.Random | None = None) -> None:
        if policy.max_attempts < 1 or policy.base_delay_ms < 0 or policy.max_delay_ms < policy.base_delay_ms or policy.multiplier < 1.0:
            raise ValueError("invalid retry policy")
        self._policy, self._budget = policy, budget
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._sleep = sleep_fn or (lambda ms: time.sleep(ms / 1000.0))
        self._rng = rng or random.Random()

    def _next_delay(self, attempt: int, prev_delay: int) -> int:
        p = self._policy
        if p.jitter is JitterMode.DECORRELATED:
            return min(p.max_delay_ms, int(self._rng.uniform(p.base_delay_ms, max(p.base_delay_ms, prev_delay * 3))))
        cap = 0 if p.base_delay_ms == 0 else int(min(float(p.max_delay_ms), p.base_delay_ms * (p.multiplier ** min(attempt - 1, 60))))
        return cap if p.jitter is JitterMode.NONE else int(self._rng.uniform(0, cap))

    def execute(self, fn: Callable[[], T]) -> T:
        start_ms = self._clock()
        if self._budget is not None:
            self._budget.record_request()
        prev_delay = self._policy.base_delay_ms
        for attempt in range(1, self._policy.max_attempts + 1):
            try:
                return fn()
            except Exception as exc:
                if not self._policy.is_retryable(exc) or attempt == self._policy.max_attempts:
                    raise
                delay_ms = prev_delay = self._next_delay(attempt, prev_delay)
                if self._policy.max_elapsed_ms is not None and self._clock() + delay_ms > start_ms + self._policy.max_elapsed_ms:
                    raise
                if self._budget is not None and not self._budget.try_acquire_retry():
                    raise
                self._sleep(delay_ms)
        raise AssertionError("unreachable")
```

### Must-Pass Verification & Edge-Case Tests

- **1. Non-retryable fast fail without consuming budget:** Configure `is_retryable` to reject `ValueError`; assert `execute` runs once, sleeps 0 times, and leaves retry budget untouched.
- **2. Exponential backoff cap and jitter bounds:** Run deterministic seeded RNG tests across `NONE`, `FULL`, and `DECORRELATED` for 100 attempts; assert zero float overflow and every sleep lies inside the exact documented interval and `<= max_delay_ms`.
- **3. Overall deadline stops sleep before overshoot:** With `max_elapsed_ms=250`, `base_delay_ms=100`, `multiplier=2.0`, `NONE` jitter, and fake `sleep_fn` advancing the clock, assert attempt 1 sleeps 100 ms, attempt 2 fails at `t=100` where `100 + 200 > 250`, so it stops immediately without sleeping or consuming budget.
- **4. Shared retry budget enforcement and rolling recovery:** Record 10 requests with `max_retry_ratio=0.2` and `min_retries_per_window=0`; assert 2 retries succeed, the 3rd retry is denied, and advancing the fake clock by `window_ms` restores budget after fresh requests arrive.
- **5. Low-traffic floor:** With 1 request and `max_retry_ratio=0.2`, `min_retries_per_window=2`, assert up to 2 retries are permitted instead of zero.
