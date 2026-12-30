# Circuit Breaker - Interviewer Spec

- **Source:** lld/components/todo_circuit_breaker.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory resilience Circuit Breaker with three states (`CLOSED`, `OPEN`, `HALF_OPEN`) guarding calls to a downstream callable.
  - Consecutive failure threshold to trip open, millisecond cooldown window before half-open probing, and consecutive half-open success threshold to close again.
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `get_state()`, `call(fn)`, and `reset()`.
- **Out of scope:**
  - Rolling time-window failure-rate thresholds, concurrent probe caps in `HALF_OPEN` with thread safety, and `ignored_exceptions` predicates (save for follow-up wrenches).
  - Automatic retries, fallback lambdas, or distributed circuit state across hosts.

## Opening Prompt (Given Upfront)

Design and implement an in-memory Circuit Breaker that wraps calls to a downstream dependency so repeated failures fail fast rather than cascading. It should manage Closed, Open, and Half-Open states, recover after a cooldown period when probe calls succeed, and allow manual reset. Clarify exact state transitions, failure accounting, timing boundaries, and exception handling before designing your API.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A single `CircuitBreaker` instance protects one downstream dependency.
  - States are represented by `CircuitState(Enum)` with values `CLOSED = "closed"`, `OPEN = "open"`, `HALF_OPEN = "half_open"`.
  - The breaker starts in `CircuitState.CLOSED`.
  - Wrapped operations are zero-argument callables `fn: Callable[[], T]` returning `T`.
- **Core Business Rules & Limits**
  - In `CLOSED`: `call(fn)` invokes `fn()`.
    - On success: resets consecutive failure count to `0` and returns the result of `fn()`.
    - On any exception raised by `fn()`: increments consecutive failure count. If the count reaches `failure_threshold`, transitions to `OPEN` and records `opened_at_ms = clock()`. Always re-raises the original exception unchanged.
  - In `OPEN`: while `clock() < opened_at_ms + open_duration_ms`, `call(fn)` raises `CircuitOpenError` without invoking `fn()`.
  - Once `clock() >= opened_at_ms + open_duration_ms`, the breaker transitions automatically to `HALF_OPEN` (reflected by both `get_state()` and `call(fn)`).
  - In `HALF_OPEN`: `call(fn)` invokes `fn()`.
    - On success: increments consecutive half-open successes. Once count reaches `half_open_success_threshold`, transitions to `CLOSED` with all failure/success counters zeroed, and returns the result.
    - On exception: immediately transitions back to `OPEN`, resets half-open success count, records a fresh `opened_at_ms = clock()`, and re-raises the original exception unchanged.
  - `reset()` manually transitions the breaker back to `CLOSED` and clears all failure/success counters and open timestamp.
- **Exact Boundaries & Edge Cases**
  - `failure_threshold <= 0`, `open_duration_ms <= 0`, or `half_open_success_threshold <= 0` in the constructor raises `ValueError`.
  - Cooldown boundary is half-open: remains `OPEN` at `opened_at_ms + open_duration_ms - 1` and becomes `HALF_OPEN` at `clock() == opened_at_ms + open_duration_ms`.
  - In `CLOSED`, a single success breaks and zeroes any prior failure streak (e.g., with `failure_threshold=2`, fail -> succeed -> fail keeps the breaker `CLOSED`).
  - In `HALF_OPEN` with `half_open_success_threshold > 1`, a partial success followed by a failure re-opens the circuit immediately with a brand-new `opened_at_ms = clock()` (and resets half-open successes to `0`).
  - `call(fn)` must NEVER invoke `fn` when the circuit is `OPEN` (before cooldown elapses).
  - `call(fn)` preserves and re-raises the exact original exception type and instance raised by `fn`, not wrapping it in another exception.
- **API, Return Values & Error Contracts**
  - `CircuitState(Enum)`: `CLOSED = "closed"`, `OPEN = "open"`, `HALF_OPEN = "half_open"`.
  - `CircuitOpenError(Exception)`: raised by `call()` when rejecting in `OPEN`.
  - `CircuitBreaker(failure_threshold: int, open_duration_ms: int, half_open_success_threshold: int = 1, clock: Callable[[], int] | None = None)`: raises `ValueError` if any threshold/duration `<= 0`.
  - `get_state() -> CircuitState`: returns current state (updating `OPEN -> HALF_OPEN` if cooldown elapsed).
  - `call(fn: Callable[[], T]) -> T`: returns `fn()` result, raises `CircuitOpenError` when open, or re-raises `fn()`'s exception.
  - `reset() -> None`: resets to `CLOSED` with cleared counters.
- **Time, Persistence & Concurrency Scope**
  - Optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds; default `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; no background timer threads needed (evaluate cooldown lazily from `clock()`).
  - Single-threaded baseline; concurrency and half-open probe capping are follow-ups.
- **Scale & Non-Functional Targets**
  - `get_state()`, `reset()`, and the breaker overhead inside `call()` must be O(1) time and O(1) space.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Lazy cooldown evaluation vs. timer thread:** Ask how they prefer to trigger the `OPEN -> HALF_OPEN` transition and why lazy clock comparison simplifies deterministic testing and avoids background-thread races.
- **State machine representation:** If asked whether to model states with explicit enums + transition helpers vs. separate State pattern classes, bounce back and ask which keeps invariants and transitions easiest to read and audit in a 45-minute round.
- **When `opened_at_ms` is recorded:** Confirm `clock()` is captured at the moment the tripping failure occurs (after `fn()` raises), and ask what happens if `fn()` itself took 200ms before failing.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Concurrent HALF_OPEN thundering herd):** "50 threads hit `call(fn)` the instant the cooldown expires. Without coordination, all 50 run probes simultaneously against a fragile recovering service. How do you cap concurrent `HALF_OPEN` probes (e.g., to 1 or `max_probes`) safely while NOT holding the lock across the blocking `fn()` call?"
- **Wrench 2 (Failure-rate window & ignored exceptions):** "Consecutive failure counts trip too easily on sparse errors or miss a 50% intermittent failure rate, and caller validation errors (4xx) should not trip the breaker. How would you add an `ignored_exceptions` predicate and switch to a rolling time-window failure-rate threshold with a minimum request volume?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if `half_open_success_threshold` is 2, the first probe succeeds at t=500, and the second probe fails at t=600 with `open_duration_ms=500`. When should the circuit next become `HALF_OPEN`?"
- **Level 2 (Constraint/Property):** "Both `get_state()` and `call()` must observe the `OPEN -> HALF_OPEN` transition as soon as `clock() >= opened_at_ms + open_duration_ms`, and `call()` must re-raise `fn()`'s original exception after updating state."
- **Level 3 (Conceptual Pivot):** "Write a single private state-refresh helper called at the start of `get_state()` and `call()` to advance `OPEN -> HALF_OPEN` once the cooldown expires, and separate pre-call gating from post-call success/failure transition handlers."
- **Level 4 (Direct Rescue):** "Track `_state`, `_consecutive_failures`, `_half_open_successes`, and `_opened_at_ms`. In `_refresh_state()`, if `_state == OPEN` and `clock() >= _opened_at_ms + open_duration_ms`, switch to `HALF_OPEN` and zero `_half_open_successes`. In `call(fn)`, refresh first, raise `CircuitOpenError` if `OPEN`, then `try: result = fn()` with `except Exception:` updating failure state and bare `raise`, otherwise updating success state and returning `result`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Tripping criteria:** "Should the breaker trip on consecutive failures in `CLOSED`, or a rolling time-window failure rate?" (Default: consecutive failure count; intervening successes reset the streak to 0.)
- **Cooldown boundary and automatic transition:** "Does `OPEN` transition lazily to `HALF_OPEN` at `clock() >= opened_at_ms + open_duration_ms`, reflected by both `get_state()` and `call()`?" (Default: yes, half-open cooldown boundary using an injectable millisecond clock.)
- **Half-open recovery and re-trip semantics:** "How many consecutive successes in `HALF_OPEN` close the breaker, and does any single failure in `HALF_OPEN` immediately reopen with a fresh cooldown timestamp?" (Default: `half_open_success_threshold` successes close it; one failure immediately reopens at `clock()`.)
- **Exception propagation:** "When `fn()` raises an exception, should `call(fn)` re-raise the original exception unchanged, and raise `CircuitOpenError` without invoking `fn` when `OPEN`?" (Default: yes to both.)
- **Manual reset and concurrency scope:** "Should `reset()` restore `CLOSED` with zeroed counters, and is a single-threaded baseline expected?" (Default: yes; multi-threaded `HALF_OPEN` probe capping is a follow-up.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
CircuitState (Enum)
  - CLOSED = "closed"
  - OPEN = "open"
  - HALF_OPEN = "half_open"

CircuitOpenError (Exception)

CircuitBreaker
  - _failure_threshold: int
  - _open_duration_ms: int
  - _half_open_success_threshold: int
  - _clock: Callable[[], int]
  - _state: CircuitState
  - _consecutive_failures: int
  - _half_open_successes: int
  - _opened_at_ms: int | None
  --------------------------------
  + get_state() -> CircuitState
  + call(fn) -> T
  + reset() -> None
  - _refresh_state() -> None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A compact enum-driven state machine inside one `CircuitBreaker` class keeps all four transitions (`CLOSED -> OPEN`, `OPEN -> HALF_OPEN`, `HALF_OPEN -> CLOSED`, `HALF_OPEN -> OPEN`) visible in one ~55-line file.
- Evaluating `OPEN -> HALF_OPEN` lazily inside `_refresh_state()` eliminates background timer threads and keeps tests 100% deterministic with `FakeClock`.
- Skip State-pattern class hierarchies (`ClosedState`, `OpenState`, `HalfOpenState`), event-bus observers, and retry/fallback decorators for the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing fields:** Scalar state enum `_state`, integer counters `_consecutive_failures` and `_half_open_successes`, and optional timestamp `_opened_at_ms`.
- **Invariants:** `_opened_at_ms` is set whenever `_state is CircuitState.OPEN`; in `OPEN` before cooldown elapses, `fn` is never invoked; every transition to `CLOSED` or `reset()` zeroes both counters and clears `_opened_at_ms`; every exception from `fn()` is re-raised with its original type and message.
- **Thread safety:** Single-threaded baseline; in concurrent code, lock only around pre-call gating and post-call state update (never hold the lock while executing `fn()`), and track an `in_flight_probes` counter in `HALF_OPEN`.
- **Complexity:** `get_state()`, `reset()`, and breaker overhead in `call()` are O(1) time and O(1) space.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections.abc import Callable
from enum import Enum
import time
from typing import TypeVar

T = TypeVar("T")


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    pass


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int,
        open_duration_ms: int,
        half_open_success_threshold: int = 1,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if failure_threshold <= 0 or open_duration_ms <= 0 or half_open_success_threshold <= 0:
            raise ValueError("thresholds and open_duration_ms must be positive")
        self._failure_threshold = failure_threshold
        self._open_duration_ms = open_duration_ms
        self._half_open_success_threshold = half_open_success_threshold
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._half_open_successes = 0
        self._opened_at_ms: int | None = None

    def _refresh_state(self) -> None:
        if (
            self._state is CircuitState.OPEN
            and self._opened_at_ms is not None
            and self._clock() >= self._opened_at_ms + self._open_duration_ms
        ):
            self._state = CircuitState.HALF_OPEN
            self._half_open_successes = 0

    def get_state(self) -> CircuitState:
        self._refresh_state()
        return self._state

    def call(self, fn: Callable[[], T]) -> T:
        self._refresh_state()
        if self._state is CircuitState.OPEN:
            raise CircuitOpenError("circuit breaker is open")
        try:
            result = fn()
        except Exception:
            if self._state is CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                self._half_open_successes = 0
                self._opened_at_ms = self._clock()
            else:
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._failure_threshold:
                    self._state = CircuitState.OPEN
                    self._opened_at_ms = self._clock()
            raise
        if self._state is CircuitState.HALF_OPEN:
            self._half_open_successes += 1
            if self._half_open_successes >= self._half_open_success_threshold:
                self.reset()
        else:
            self._consecutive_failures = 0
        return result

    def reset(self) -> None:
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._half_open_successes = 0
        self._opened_at_ms = None
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_circuit_breaker`.
- **Invalid constructor arguments:** Non-positive `failure_threshold`, `open_duration_ms`, or `half_open_success_threshold` raises `ValueError`.
- **Success resets failure streak:** In `CLOSED` with `failure_threshold=2`, fail -> succeed -> fail stays `CLOSED` and re-raises original `RuntimeError`.
- **Open fast-fail and exact cooldown boundary:** While `clock() == opened_at_ms + open_duration_ms - 1`, `call(probe)` raises `CircuitOpenError` without executing `probe`; at `opened_at_ms + open_duration_ms`, state becomes `HALF_OPEN`.
- **Multi-probe recovery:** With `half_open_success_threshold=2`, the first probe keeps the circuit `HALF_OPEN`, and the second closes it.
- **Half-open failure restarts cooldown and manual `reset()`:** Failing after a partial probe reopens immediately with a fresh cooldown from the failure timestamp; `reset()` forces `CLOSED`.
