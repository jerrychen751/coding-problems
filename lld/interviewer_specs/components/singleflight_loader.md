# Singleflight / Request Coalescing Loader - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** In-memory thread-safe request coalescer exposing `do(key, loader_fn)` so concurrent callers requesting the same key trigger only one execution of `loader_fn`, wait for it to finish, and all receive the same result or raised exception; clean removal of completed or failed in-flight entries so subsequent calls start fresh; basic tracking of whether a result was shared.
- **Out of scope:** Caching results after the in-flight call finishes, distributed coordination across processes or hosts, async/await event-loop integration, caller-specific timeouts (held as a wrench), and manual in-flight detachment via `forget(key)` (held as a wrench).

## Opening Prompt (Given Upfront)

Build an in-memory request coalescing loader that prevents thundering herds when many concurrent callers miss a cache for the same key at the same time. When multiple threads call the loader simultaneously with the same key, only one upstream load should execute while the other callers wait and receive the same outcome. Once that load finishes, later calls for the same key should trigger a fresh load.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys are arbitrary hashable values (for example, strings or tuples) compared by standard equality.
  - Each `do(key, loader_fn)` call passes a zero-argument callable `loader_fn` returning any value (including `None`).
  - Independent keys never block one another; coalescing applies strictly per key.
- **Core Business Rules & Limits**
  - If no load is currently in flight for `key`, the arriving thread becomes the leader, runs `loader_fn()`, and publishes the result to any waiters that joined before completion.
  - If a load is already in flight for `key`, arriving threads do not call their own `loader_fn`; they wait for the active leader's call to finish and receive its outcome.
  - Results are never cached after completion: once the active load completes and clears, a subsequent call for `key` starts a new load.
  - `loader_fn` must execute outside any global lock so calls for different keys run concurrently and slow upstream calls do not stall unrelated operations.
- **Exact Boundaries & Edge Cases**
  - `None` is a valid return value from `loader_fn` and must be returned to all waiters, not treated as an error or missing result.
  - If `loader_fn` raises an exception, the same exception (or an equivalent failure signal) is propagated to the leader and all joined waiters, and the in-flight state for `key` is cleaned up so the next call can retry.
  - If the leader's `loader_fn` raises a fatal or unexpected error, waiters must still be woken up rather than hanging forever.
  - Re-entrant calls (a `loader_fn` calling `do` with the exact same `key` on the same thread) are out of scope to support gracefully; document or avoid deadlocking if asked, and focus on distinct threads.
  - Distinct callers passing different `loader_fn` instances for the same `key` while a load is active still share the leader's `loader_fn` outcome.
- **API, Return Values & Error Contracts**
  - Primary method: `do(key, loader_fn)` returns the loaded value (default plain value; if the candidate asks to expose coalescing observability, confirm returning `(value, shared)` or an optional `do_shared(key, loader_fn)` helper consistently).
  - Invalid inputs: raise `TypeError` if `loader_fn` is not callable.
  - Exceptions raised by `loader_fn` are re-raised to the leader and every waiter attached to that flight (waiters must never hang on leader failure).
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no disk persistence or cross-process IPC.
  - Real multi-threaded concurrency is strictly in scope (multiple OS threads calling `do` concurrently on overlapping and disjoint keys).
  - No clock dependency is needed in the baseline (timeouts are a follow-up wrench).
- **Scale & Non-Functional Targets**
  - Expect hundreds of concurrent threads and thousands of distinct keys in stress tests.
  - Registering a flight, joining an active flight, and cleaning up on completion should be O(1) average time.
  - Memory must stay proportional to the number of currently active in-flight keys, with zero leaked entries after calls complete or fail.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- How to coordinate waiting threads for a single in-flight key (per-flight synchronization primitive vs. a shared wait notification mechanism) and how that affects wakeups across unrelated keys.
- Exact cleanup timing: removing the active key before waking waiters vs. after all waiters have read the outcome, and how to prevent a newly arriving call from attaching to a finishing flight.
- Whether `do` returns just `value` or a small result object carrying `(value, shared)` so callers can observe coalescing metrics.
- How to handle exception sharing across threads safely without mutating traceback state or holding references longer than necessary.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Caller-Specific Timeout Without Aborting Others):** Add `do(key, loader_fn, timeout_ms=None)` where an individual waiter can time out and receive a timeout error without canceling the shared upstream load for the leader or other waiters that still have budget.
- **Wrench 2 (Manual Detach via `forget(key)`):** Add `forget(key)` so callers can tell the loader to stop attaching new callers to an existing slow in-flight call for `key`, allowing the next `do(key, ...)` to launch a fresh load while existing waiters on the old call still finish cleanly.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens if thread A starts a 200 ms upstream call for key `"k1"` and thread B calls `do("k2", ...)` 1 ms later. Does your lock allow `"k2"` to proceed immediately?
- **Level 2 (Constraint/Property):** Separating membership lookup from waiting lets the shared registry stay locked only for O(1) bookkeeping while the slow upstream call and thread waits happen per key.
- **Level 3 (Conceptual Pivot):** Represent each in-flight key as a dedicated flight record that holds its own completion signal, result, and error; release the shared table lock before executing `loader_fn` or waiting on the flight record, and always remove the key in a `finally` block before signaling completion.
- **Level 4 (Direct Rescue):** Guard an in-flight map `key -> Flight` with one mutex. Under the mutex, look up `key`: if present, grab the `Flight` and release the mutex before waiting on its completion event; if absent, insert a new `Flight`, release the mutex, run `loader_fn()` in `try/except/finally`, store result or error, remove `key` under the mutex (checking identity so a newer flight is never deleted), and signal the event so all waiters wake and read the outcome.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Caching vs. pure in-flight deduplication:** "Once a flight finishes, should the next call for the same key start a fresh load rather than reading a cached value?" (Default assumption: yes, zero post-completion caching.)
- **2. Failure propagation and cleanup:** "If `loader_fn` raises an exception, should all joined waiters receive that exception and should the key be evicted immediately so the next caller retries?" (Default assumption: yes, re-raise to leader and all waiters, and always clear the flight in `finally`.)
- **3. Return value edge cases (`None` and shared flag):** "Is `None` a valid loader result, and should `do` return just `value` or `(value, shared)`?" (Default assumption: `None` is valid; return `(value, shared)` or plain `value` consistently.)
- **4. Cross-key concurrency and lock scope:** "Must loads for distinct keys run in parallel without waiting on a slow key?" (Default assumption: yes, never hold the shared table lock while invoking `loader_fn` or waiting.)
- **5. Scope cuts (timeouts, `forget`, re-entrancy):** "Are per-waiter timeouts, `forget(key)`, and same-thread re-entrant calls out of scope for the baseline?" (Default assumption: defer timeouts and `forget(key)` as extensions; assume distinct threads.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
SingleflightLoader
  +-- _lock: threading.Lock (guards _flights only)
  +-- _flights: dict[Hashable, _Flight]
  +-- do(key, loader_fn) -> tuple[Any, bool]
  +-- active_count() -> int
        |
        v (0..N active per-key flights)
_Flight
  +-- done: threading.Event
  +-- waiters: int
  +-- value: Any
  +-- error: BaseException | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses one mutex over the in-flight map plus one `threading.Event` per active flight instead of striped locks, lock-free hash tables, or a global `Condition` that triggers thundering-herd wakeups across unrelated keys.
- Omits `async/await` dual APIs, distributed lease coordination, and built-in caching (singleflight composes cleanly in front of a separate cache rather than absorbing cache eviction logic).
- Stores `BaseException` directly on `_Flight` and re-raises it without cloning tracebacks or introducing custom wrapper hierarchies.

### Data Structures, Invariants & Complexity

- **Backing structures:** `dict[Hashable, _Flight]` mapping active keys to per-flight records, protected by a single `threading.Lock`; each `_Flight` holds a `threading.Event` for targeted per-key wait/wake.
- **Key invariants:**
  - `loader_fn()` and `flight.done.wait()` NEVER run while holding `self._lock`.
  - `_flights` contains only currently running loads; the leader deletes `self._flights[key]` in a `finally` block only if `self._flights.get(key) is flight` (identity check makes future `forget(key)` support safe).
  - `flight.done.set()` runs in `finally` AFTER `value`/`error` is written and the key is removed, guaranteeing waiters always see initialized state and never hang even on `BaseException`.
  - `shared` is `True` whenever at least one waiter joined (`flight.waiters > 0`), visible to both leader and waiters once `done` is set.
- **Complexity:** O(1) average time for flight lookup, join, and cleanup; O(F) memory where F is the number of currently in-flight keys.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
from collections.abc import Callable, Hashable
from typing import TypeVar

T = TypeVar("T")


class _Flight:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.waiters = 0
        self.value: object = None
        self.error: BaseException | None = None


class SingleflightLoader:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._flights: dict[Hashable, _Flight] = {}

    def do(self, key: Hashable, loader_fn: Callable[[], T]) -> tuple[T, bool]:
        if not callable(loader_fn):
            raise TypeError("loader_fn must be callable")
        with self._lock:
            flight = self._flights.get(key)
            if flight is not None:
                flight.waiters += 1
                is_leader = False
            else:
                flight = _Flight()
                self._flights[key] = flight
                is_leader = True
        if not is_leader:
            flight.done.wait()
            if flight.error is not None:
                raise flight.error
            return flight.value, True  # type: ignore[return-value]
        try:
            flight.value = loader_fn()
        except BaseException as exc:
            flight.error = exc
            raise
        finally:
            with self._lock:
                if self._flights.get(key) is flight:
                    del self._flights[key]
                shared = flight.waiters > 0
            flight.done.set()
        return flight.value, shared  # type: ignore[return-value]

    def active_count(self) -> int:
        with self._lock:
            return len(self._flights)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Coalescing under burst:** Spawn 20 threads calling `do("k1", slow_loader)` synchronized on a barrier; assert `slow_loader` executes exactly once, all 20 threads return the exact same value with `shared=True`, and `active_count() == 0` afterward.
- **2. Post-completion freshness:** Call `do("k1", counter_loader)` sequentially twice; assert the loader runs twice and returns two distinct values with `shared=False`.
- **3. Independent-key parallelism:** Block `"k1"` inside `loader_fn` on an event while another thread calls `do("k2", fast_loader)`; assert `"k2"` returns immediately before `"k1"` is unblocked (proves global lock is not held during upstream I/O).
- **4. Exception propagation and recovery:** Have `"k1"` raise `RuntimeError("boom")` while 5 waiters are joined; assert all 6 callers receive `RuntimeError`, zero threads hang, `active_count() == 0`, and a subsequent `do("k1", ok_loader)` succeeds.
- **5. `None` return value:** Run concurrent callers where `loader_fn` returns `None`; assert all callers receive `(None, True)` without confusing `None` with an unset result or failure.
