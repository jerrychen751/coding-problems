# Concurrency Limiter / Bulkhead - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Thread-safe per-dependency (or per-tenant) bulkhead capping simultaneous in-flight operations per partition, supporting both fail-fast rejection (`timeout_ms=0`) and bounded blocking waits (`timeout_ms > 0`), guaranteed permit release via a context manager (plus explicit `acquire`/`release`), and live per-partition utilization metrics.
- **Out of scope:** Adaptive concurrency limits based on RTT (held as a wrench), weighted multi-permit requests (held as a wrench), distributed cross-host concurrency quotas, and async/await coroutines.

## Opening Prompt (Given Upfront)

Design an in-memory concurrency limiter using the bulkhead pattern so a slow downstream dependency or noisy tenant cannot exhaust all threads in a shared service. Callers should be able to configure independent concurrency caps per named partition, acquire a slot with either fail-fast rejection or a bounded wait timeout, and release slots safely even when work fails with an exception.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A bulkhead manager tracks named partitions (for example, `"payments-api"`, `"search-db"`, or a tenant ID), each with its own independent concurrency cap `max_concurrent`.
  - Optionally supports a default concurrency cap for unknown partitions or explicit `configure_partition(name, max_concurrent)` registration; explicit registration (with optional default) is clean and avoids silent typo bugs.
  - Each acquired slot is one unit of concurrency (1 permit per operation in the baseline).
- **Core Business Rules & Limits**
  - At no point may the number of active in-flight operations in a partition exceed its `max_concurrent` limit.
  - Isolation guarantee: saturating one partition's slots must never block or slow down acquisitions on another partition.
  - Fail-fast mode (`timeout_ms == 0` or `try_acquire`): if no slot is immediately available, reject immediately without blocking.
  - Bounded wait mode (`timeout_ms > 0`): block until a slot frees up or `timeout_ms` elapses; if `timeout_ms is None`, wait indefinitely until a slot is available.
  - Guaranteed release: releasing a permit via a context manager must happen even if the caller's wrapped work raises an exception.
  - Optional cap on waiting callers (`max_waiters`): if the candidate asks about unbounded waiting queues, confirm that either an optional `max_waiters` cap (rejecting immediately when too many threads are already queued) or simple timeout-bounded waiting is in scope.
- **Exact Boundaries & Edge Cases**
  - Raise `ValueError` if `max_concurrent <= 0` or if `timeout_ms is not None and timeout_ms < 0`.
  - Releasing a permit more than once (double-release) or releasing an unowned/invalid handle must never inflate available permits above `max_concurrent`; reject with an error or make the handle's `release()` safely idempotent (prefer a leased permit handle whose `release()` is idempotent so caller mistakes cannot corrupt the counter).
  - Spurious wakeups while waiting must never allow a thread to bypass the cap or reset its remaining timeout budget.
  - `timeout_ms == 0` checks immediate availability once and rejects if full.
  - Inspecting stats for a partition should report at least `in_flight`, `available`, `waiting`, `accepted_count`, and `rejected_count`.
- **API, Return Values & Error Contracts**
  - Context manager: `with bulkhead.limit(partition, timeout_ms=0): ...` raises a dedicated `BulkheadFullError` (or `BulkheadTimeoutError`) when rejected.
  - Explicit API: `acquire(partition, timeout_ms=0) -> Permit` and `permit.release()` (or `release(partition)` if permit tokens are not used, with strict double-release protection).
  - `configure(partition, max_concurrent)` (updating an existing partition's cap applies to future acquisitions without aborting active work) and `get_stats(partition)`. Calling `acquire` or `limit` on an unconfigured partition raises `KeyError` (unless a positive `default_max_concurrent` was configured at construction).
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency is strictly in scope; multiple threads concurrently acquiring, holding, timing out, and releasing across multiple partitions.
  - Timeouts use monotonic time (`time.monotonic()` or an optional injectable monotonic integer-ms clock for deterministic unit checks of deadline calculations and stats).
  - Purely in-memory; no persistence.
- **Scale & Non-Functional Targets**
  - Acquire and release without waiting should be O(1) time.
  - Partitions should not contend on a single global lock while threads are blocked waiting for a slot.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Permit ownership model: returning a single-use `Permit` object with idempotent `release()` vs. passing `partition` into `release(partition)` directly, and how each prevents double-release bugs.
- Lock granularity: one lock per partition vs. a single global lock across all partitions, and how dynamic partition registration interacts with per-partition synchronization.
- Waiter wake-up policy: arbitrary wakeup vs. FIFO fairness among blocked threads waiting on the same partition.
- Dynamic resizing: what should happen if `max_concurrent` is lowered below the current `in_flight` count (block new acquisitions until active work drains naturally).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Weighted Permits):** Expensive operations need `weight` permits (for example, a batch query costs 4 permits while a point lookup costs 1). Ask how to prevent a large-weight waiter from starving indefinitely behind a steady stream of 1-permit requests, and how to handle a request whose `weight > max_concurrent`.
- **Wrench 2 (Adaptive Concurrency Limit):** Instead of a fixed static cap, adjust `max_concurrent` dynamically within `[limit_min, limit_max]` based on observed latency (growing slowly when latency stays near baseline RTT, shrinking when queueing latency rises). Ask what metrics each permit needs to capture on release and how to update the cap safely under concurrency.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** What happens if a caller calls `release()` twice after acquiring a single slot, or if the code inside the `with` block throws a `RuntimeError`?
- **Level 2 (Constraint/Property):** Separating partition lookup from per-partition wait coordination ensures slow waiting threads on `"payments"` never stall fast threads on `"search"`, and computing an absolute deadline once before waiting keeps spurious wakeups from extending the timeout.
- **Level 3 (Conceptual Pivot):** Give each partition its own lock, condition, and counters (`in_flight`, `limit`, `waiting`), and issue a lightweight lease handle whose `release()` guards against double-release with a released flag.
- **Level 4 (Direct Rescue):** Map `partition_name -> PartitionState` under a short-lived registry lock. Inside `PartitionState.acquire(timeout_ms)`, compute `deadline = now + timeout_ms` once, loop `while in_flight >= max_concurrent` calling `cond.wait(remaining)`, increment `in_flight` on success, and return a `Permit` object whose `__exit__` / `release()` atomically flips `_released = True` once, decrements `in_flight`, and calls `cond.notify()`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Unknown partition handling:** "Should acquiring on an unconfigured partition raise an error, or fall back to a default concurrency cap?" (Default assumption: explicit `configure(partition, max_concurrent)` with an optional `default_max_concurrent` fallback.)
- **2. Permit ownership and double-release safety:** "Should `acquire` return a single-use `Permit` handle whose `release()` is idempotent so a caller releasing twice cannot inflate capacity?" (Default assumption: yes, return a `Permit` context manager with idempotent `release()`.)
- **3. Fail-fast vs. bounded wait semantics:** "Does `timeout_ms=0` fail immediately when full, `timeout_ms > 0` wait up to that monotonic deadline, and `timeout_ms=None` wait indefinitely?" (Default assumption: yes, raising `BulkheadFullError` on rejection/timeout.)
- **4. Cross-partition isolation:** "Must threads waiting on a saturated partition avoid blocking acquisitions or releases on unrelated partitions?" (Default assumption: yes, use per-partition locks/conditions.)
- **5. Scope cuts (weights and adaptive limits):** "Is every operation 1 permit with a static cap in the baseline, leaving weighted permits and adaptive RTT sizing as follow-ups?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
BulkheadFullError (Exception)

PartitionStats (dataclass, frozen)
  +-- in_flight: int
  +-- max_concurrent: int
  +-- available: int
  +-- waiting: int
  +-- accepted_count: int
  +-- rejected_count: int

Permit (context manager)
  +-- _partition: _PartitionState
  +-- _released: bool
  +-- release() -> None

_PartitionState
  +-- _cond: threading.Condition
  +-- max_concurrent: int
  +-- in_flight / waiting / accepted_count / rejected_count: int
  +-- acquire(timeout_ms) -> Permit
  +-- release_once() -> None

BulkheadManager
  +-- _registry_lock: threading.Lock
  +-- _partitions: dict[str, _PartitionState]
  +-- configure(partition, max_concurrent) -> None
  +-- acquire(partition, timeout_ms=0) -> Permit
  +-- limit(partition, timeout_ms=0) -> Permit
  +-- get_stats(partition) -> PartitionStats
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses one `threading.Condition` per partition rather than a single global lock (preserves true fault isolation) and avoids custom lock-free atomics or async semaphore stacks.
- Uses standard non-FIFO `Condition.notify()` in the baseline instead of a custom per-waiter FIFO queue; easy to upgrade if strict waiter ordering is requested later.
- Returning `Permit` as both the explicit handle and the context manager (`with bulkhead.limit("db"):`) avoids duplicate wrapper classes while guaranteeing idempotent release.

### Data Structures, Invariants & Complexity

- **Backing structures:** Registry `dict[str, _PartitionState]` guarded by `_registry_lock`; each `_PartitionState` owns its own `threading.Condition(threading.Lock())` and integer counters.
- **Key invariants:**
  - `0 <= in_flight <= max_concurrent` always holds (unless `max_concurrent` was lowered dynamically while calls were active, in which case new acquisitions wait until `in_flight < max_concurrent`).
  - `_registry_lock` is released BEFORE blocking on `_PartitionState._cond`, so a stalled partition never blocks other partitions.
  - Each `Permit` flips `_released` under `_PartitionState._cond`, so calling `permit.release()` multiple times from one or many threads decrements `in_flight` at most once.
  - Waiting computes `deadline = time.monotonic() + timeout_ms / 1000.0` once before the `while` loop so spurious wakeups never extend the timeout.
- **Complexity:** O(1) time for uncontended acquire, release, and stats; O(P) space for P configured partitions.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
import time
from dataclasses import dataclass


class BulkheadFullError(Exception):
    pass


@dataclass(frozen=True)
class PartitionStats:
    in_flight: int
    max_concurrent: int
    available: int
    waiting: int
    accepted_count: int
    rejected_count: int


class Permit:
    def __init__(self, state: _PartitionState) -> None:
        self._state, self._released = state, False

    def release(self) -> None:
        with self._state.cond:
            if not self._released:
                self._released = True
                self._state.in_flight -= 1
                self._state.cond.notify()

    def __enter__(self) -> Permit:
        return self

    def __exit__(self, *_: object) -> None:
        self.release()


class _PartitionState:
    def __init__(self, max_concurrent: int) -> None:
        self.cond = threading.Condition(threading.Lock())
        self.max_concurrent = max_concurrent
        self.in_flight = self.waiting = self.accepted = self.rejected = 0

    def acquire(self, timeout_ms: int | None) -> Permit:
        if timeout_ms is not None and timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        deadline = None if timeout_ms is None else time.monotonic() + timeout_ms / 1000.0
        with self.cond:
            if self.in_flight >= self.max_concurrent:
                if timeout_ms == 0:
                    self.rejected += 1
                    raise BulkheadFullError("partition full")
                self.waiting += 1
                try:
                    while self.in_flight >= self.max_concurrent:
                        rem = None if deadline is None else deadline - time.monotonic()
                        if rem is not None and rem <= 0:
                            self.rejected += 1
                            raise BulkheadFullError("timed out")
                        self.cond.wait(timeout=rem)
                finally:
                    self.waiting -= 1
            self.in_flight += 1
            self.accepted += 1
            return Permit(self)


class BulkheadManager:
    def __init__(self, default_max_concurrent: int | None = None) -> None:
        self._default_max = default_max_concurrent
        self._lock = threading.Lock()
        self._partitions: dict[str, _PartitionState] = {}

    def configure(self, partition: str, max_concurrent: int) -> None:
        if not partition or max_concurrent <= 0:
            raise ValueError("invalid partition config")
        with self._lock:
            state = self._partitions.setdefault(partition, _PartitionState(max_concurrent))
        with state.cond:
            state.max_concurrent = max_concurrent
            state.cond.notify_all()

    def acquire(self, partition: str, timeout_ms: int | None = 0) -> Permit:
        with self._lock:
            state = self._partitions.get(partition)
            if state is None:
                if self._default_max is None:
                    raise KeyError(partition)
                state = self._partitions.setdefault(partition, _PartitionState(self._default_max))
        return state.acquire(timeout_ms)

    limit = acquire

    def get_stats(self, partition: str) -> PartitionStats:
        with self._lock:
            state = self._partitions[partition]
        with state.cond:
            avail = max(0, state.max_concurrent - state.in_flight)
            return PartitionStats(state.in_flight, state.max_concurrent, avail, state.waiting, state.accepted, state.rejected)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Hard cap enforcement under concurrency:** Configure `"payments"` with `max_concurrent=3` and spawn 20 threads performing short work; track peak simultaneous active count and assert `peak <= 3`, `in_flight == 0` at end, and `accepted_count + rejected_count == 20`.
- **2. Cross-partition isolation:** Saturate `"payments"` and block waiters with `timeout_ms=500`; concurrently acquire and release `"search"` 100 times and assert `"search"` completes immediately without waiting on `"payments"`.
- **3. Exception safety and idempotent double-release:** Raise an exception inside `with bulkhead.limit("db"):` and assert `in_flight` returns to 0; call `permit.release()` twice on a manually acquired permit and assert `available` never exceeds `max_concurrent`.
- **4. Bounded wait success vs. timeout:** Hold the single slot on `"slow"` for 30 ms; assert a waiter with `timeout_ms=10` raises `BulkheadFullError` with `waiting == 0` afterward, while a waiter with `timeout_ms=200` succeeds once the slot frees.
- **5. Invalid configuration:** Verify `max_concurrent <= 0`, `timeout_ms < 0`, and unknown partition (when no default is set) raise `ValueError` / `KeyError`.
