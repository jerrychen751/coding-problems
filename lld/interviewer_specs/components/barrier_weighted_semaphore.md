# Reusable Barrier and Weighted Fair Semaphore - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Two compact, foundational concurrency primitives from the catalog: (a) a thread-safe cyclic N-thread `ReusableBarrier` supporting repeated multi-generation rendezvous safely without race-through across consecutive phases, and (b) a thread-safe `WeightedFairSemaphore` granting `k` permits in strict FIFO waiter order so large-permit requests cannot starve behind smaller ones, with optional wait timeouts and clean timeout/cancellation cleanup. (In a strict 45-minute slot, the interviewer can have the candidate implement both cleanly if moving fast, or complete one thoroughly and design/code the second.)
- **Out of scope:** Broken-barrier abort propagation across waiting threads on timeout (held as a wrench), dynamic party-count changes mid-flight (Phaser-style registration/deregistration), async/await coroutines, and OS/inter-process semaphores.

## Opening Prompt (Given Upfront)

Design two reusable thread-synchronization primitives from scratch using basic locks and condition variables: first, a cyclic barrier for `N` worker threads that can be reused safely across multiple back-to-back phases; and second, a weighted semaphore that lets threads acquire and release `k` permits at a time in strict FIFO order so large requests never starve behind smaller ones.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - `ReusableBarrier(parties: int)`: synchronizes exactly `parties` participating threads per phase (generation). Each phase completes once the `parties`-th thread arrives, releasing all `parties` threads to proceed and automatically resetting for the next phase.
  - `WeightedFairSemaphore(permits_max: int)`: manages a fixed pool of `permits_max` integer permits. Callers request `k` permits (`1 <= k <= permits_max`) atomically (all `k` or none; never partial acquisition) and later release `k` permits.
- **Core Business Rules & Limits**
  - Cyclic barrier race-through safety: if Thread 1 wakes up from Phase 1 and immediately loops around to call `wait()` for Phase 2 before Thread N has even finished leaving Phase 1, Thread 1 must NOT join Phase 1 or corrupt the arrival count for Phase 1 or Phase 2.
  - Optional barrier action / return index: if asked, `wait()` may return an arrival index (`0 .. parties - 1`) or invoke an optional `action` callback exactly once per completed phase before releasing threads.
  - Weighted semaphore strict FIFO fairness:
    - If there are already waiters queued ahead, a newly arriving caller MUST wait behind them even if enough permits are currently free for its smaller request (for example, 3 permits are available, Waiter A at the head needs 5 permits, and Caller B arrives needing 2 permits: Caller B must queue behind A so A never starves).
    - Waiters are granted permits strictly from the front of the queue: as soon as the head waiter's `k` permits are available, grant them and keep checking the next head waiter in order until the queue is empty or the head waiter needs more permits than remain.
  - Timeout cleanup on weighted semaphore: if a queued waiter times out (including the head waiter), it must remove itself from the queue and immediately check whether subsequent waiters can now be satisfied with the available permits!
- **Exact Boundaries & Edge Cases**
  - Validation: `ReusableBarrier` raises `ValueError` if `parties <= 0`. `WeightedFairSemaphore` raises `ValueError` if `permits_max <= 0`, if `acquire(k)` has `k <= 0` or `k > permits_max`, if `timeout_ms is not None and timeout_ms < 0`, or if `release(k)` has `k <= 0` or would push available permits above `permits_max`.
  - `parties == 1` on `ReusableBarrier`: `wait()` returns immediately on every call without blocking.
  - `timeout_ms == 0` on `WeightedFairSemaphore.acquire(k, timeout_ms=0)`: succeeds immediately only if no earlier waiters are queued AND `available >= k`; otherwise returns `False` immediately without queuing.
  - Head-timeout cascade edge case: suppose `available == 3`, Head Waiter A needs `5` permits, Waiter B behind A needs `2` permits, and Waiter C behind B needs `1` permit. If Waiter A times out and leaves the queue, BOTH Waiter B and Waiter C must immediately wake and acquire their permits (not stay asleep waiting for a future `release()` that may never come!).
  - Spurious wakeups must not release barrier participants early or let semaphore waiters bypass FIFO order.
- **API, Return Values & Error Contracts**
  - `ReusableBarrier(parties: int, action: Callable[[], None] | None = None)` with `wait() -> int` (returns 0-based arrival index `0 .. parties - 1`, running optional `action()` once on the last arriving thread before releasing).
  - `WeightedFairSemaphore(permits_max: int)` with `acquire(k: int = 1, timeout_ms: int | None = None) -> bool`, `release(k: int = 1) -> None`, `available_permits() -> int`, and optional context manager `permits(k: int = 1, timeout_ms: int | None = None)`.
  - Raise `ValueError` on invalid arguments or over-release (`available + k > permits_max`).
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency is strictly in scope for both primitives.
  - Timeouts on `WeightedFairSemaphore` use monotonic deadlines so spurious wakeups cannot extend `timeout_ms`.
  - Purely in-memory synchronization primitives; no persistence.
- **Scale & Non-Functional Targets**
  - Barrier `wait()` is O(1) per thread; semaphore `acquire`/`release` is O(1) uncontended and O(W) worst case when waking a chain of satisfied waiters.
  - Zero busy-waiting; must pass multi-round stress tests (e.g., 10 threads x 200 barrier phases; 20 threads with mixed weights 1..8 and tight timeouts).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Cyclic barrier implementation strategy: generation-counter check under one condition variable vs. two-phase turnstile barrier, and how each prevents fast threads from lapping slow threads across consecutive phases.
- Semaphore wake-up strategy: per-waiter condition/event object (targeted wakeups, zero thundering herd) vs. single shared condition variable with `notify_all()` (simpler, wakes all waiters on every change).
- Permit handoff model on `WeightedFairSemaphore`: reserving/transferring permits directly to the waking head waiter inside `release()`/`timeout()` before waking it (guaranteed no barging by newly arriving threads) vs. letting woken waiters re-check `available` on wakeup.
- Behavior if a barrier's optional `action` callback raises an exception (does it break the barrier or leave other threads hanging).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Broken-Barrier Exception Propagation):** Add `timeout_ms` and `abort()` to `ReusableBarrier`. If any single participant times out or aborts while waiting in a generation, the barrier enters a `broken` state, immediately wakes all other waiting threads in that generation with `BrokenBarrierError`, and rejects future `wait()` calls until `reset()` is explicitly called.
- **Wrench 2 (Dynamic Permit Adjustment or Priority Boost):** On `WeightedFairSemaphore`, allow an emergency high-priority caller (`acquire(k, priority=HIGH)`) or allow reducing `permits_max` at runtime while permits are checked out. Ask how to preserve starvation freedom and avoid over-release accounting bugs.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens in `ReusableBarrier` if you only check `while count < parties: cond.wait()` and reset `count = 0` when the last thread arrives. What if Thread 1 wakes up last, after Thread 2 already finished Phase 1 and called `wait()` again for Phase 2?
- **Level 2 (Constraint/Property):** On the barrier, each phase needs a unique identity that waking threads compare against; on the semaphore, whenever the head of the waiter queue leaves (either by acquiring or timing out), newly exposed waiters behind it may now fit in `available`.
- **Level 3 (Conceptual Pivot):** Use a monotonic `generation` integer for `ReusableBarrier` so threads wait while `my_gen == self._generation`. For `WeightedFairSemaphore`, keep a FIFO waiter queue of request nodes and run a single helper `_drain_waiters()` after every `release()` AND after every timed-out removal so permits are handed off directly to satisfied head waiters in order.
- **Level 4 (Direct Rescue):** For `ReusableBarrier`, capture `gen = self._gen`, increment `self._count`; if `self._count == self._parties`, reset `self._count = 0`, increment `self._gen += 1`, run optional `action()`, and `cond.notify_all()`; else loop `while self._gen == gen: cond.wait()`. For `WeightedFairSemaphore`, keep `available` and a FIFO deque of `Waiter(k, granted=False, event/cond)`. In `acquire(k, timeout_ms)`, if queue is empty and `available >= k`, subtract `k` and return `True`; if `timeout_ms == 0`, return `False`; else append `Waiter` and wait until `waiter.granted` or deadline; on timeout, remove `waiter` (unless already granted!), call `_drain_waiters()`, and return `False`. In `_drain_waiters()`, while queue non-empty and `available >= queue[0].k`, pop head, subtract `head.k`, set `head.granted = True`, and signal `head`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Multi-generation barrier race-through:** "Must the barrier safely allow a fast thread exiting phase `g` to immediately call `wait()` for phase `g+1` while slow threads from phase `g` are still waking up?" (Default assumption: yes, track a monotonic generation counter.)
- **2. Strict FIFO anti-starvation on semaphore:** "If 3 permits are free, Waiter A at the head needs 5, and Caller B arrives needing 2, must B queue behind A rather than barging ahead?" (Default assumption: yes, strict FIFO prevents large-request starvation.)
- **3. Head-timeout cascade:** "If Head Waiter A (needing 5) times out while 3 permits are free, must queued Waiter B (needing 2) and Waiter C (needing 1) wake immediately without waiting for another `release()`?" (Default assumption: yes, drain satisfied head waiters on both `release()` and timeout cleanup.)
- **4. Over-release and invalid weights:** "Should `acquire(k)` reject `k <= 0` or `k > permits_max`, and should `release(k)` reject `available + k > permits_max` with `ValueError`?" (Default assumption: yes.)
- **5. Scope cuts (broken barrier and priority boost):** "Are `BrokenBarrierError` propagation on barrier timeout and priority semaphore lanes deferred as follow-up wrenches?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ReusableBarrier
  +-- _parties: int
  +-- _action: Callable[[], None] | None
  +-- _cond: threading.Condition
  +-- _count: int
  +-- _generation: int
  +-- wait() -> int

_Waiter
  +-- needed: int
  +-- granted: bool
  +-- cond: threading.Condition (shares semaphore's lock)

WeightedFairSemaphore
  +-- _permits_max: int
  +-- _available: int
  +-- _lock: threading.Lock
  +-- _queue: deque[_Waiter]
  +-- acquire(k=1, timeout_ms=None) -> bool
  +-- release(k=1) -> None
  +-- available_permits() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses a single generation integer under one `Condition` for `ReusableBarrier` (~20 lines) instead of a two-turnstile double-semaphore design, making multi-phase reasoning trivial.
- Gives each queued `_Waiter` its own `Condition(self._lock)` inside `WeightedFairSemaphore` so `_drain_waiters()` wakes ONLY the exact waiters granted permits (zero thundering herd) and transfers permits directly before waking (zero barging).
- Keeps both primitives self-contained without async event loops or dynamic Phaser party registration.

### Data Structures, Invariants & Complexity

- **Backing structures:** `ReusableBarrier` uses one `threading.Condition` plus `_count` and `_generation`; `WeightedFairSemaphore` uses one `threading.Lock`, `_available: int`, and `collections.deque[_Waiter]` where each `_Waiter` holds `threading.Condition(self._lock)`.
- **Key invariants:**
  - Barrier: threads in phase `g` wait strictly on `while self._generation == g`, so a thread entering phase `g + 1` increments `_count` for `g + 1` without disturbing threads still exiting `g`.
  - Semaphore: `0 <= _available <= _permits_max`; a new caller acquires immediately iff `not self._queue and self._available >= k`.
  - Permit handoff: `_drain_waiters()` subtracts `head.needed` and sets `head.granted = True` under `_lock` BEFORE notifying `head.cond`, preventing any race between grant and timeout.
  - On timeout, a waiter checks `if not waiter.granted` before removing itself from `_queue` and immediately invokes `_drain_waiters()`.
- **Complexity:** O(1) barrier `wait()`; O(1) uncontended semaphore `acquire`/`release`, O(W) worst case when draining W queued waiters; O(W) space for W blocked waiters.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable


class ReusableBarrier:
    def __init__(self, parties: int, action: Callable[[], None] | None = None) -> None:
        if parties <= 0:
            raise ValueError("parties must be positive")
        self._parties, self._action = parties, action
        self._cond = threading.Condition(threading.Lock())
        self._count = self._gen = 0

    def wait(self) -> int:
        with self._cond:
            gen, idx = self._gen, self._count
            self._count += 1
            if self._count == self._parties:
                self._count = 0
                self._gen += 1
                if self._action is not None:
                    self._action()
                self._cond.notify_all()
                return idx
            while self._gen == gen:
                self._cond.wait()
            return idx


class _Waiter:
    def __init__(self, needed: int, lock: threading.Lock) -> None:
        self.needed, self.granted = needed, False
        self.cond = threading.Condition(lock)


class WeightedFairSemaphore:
    def __init__(self, permits_max: int) -> None:
        if permits_max <= 0:
            raise ValueError("permits_max must be positive")
        self._max = self._avail = permits_max
        self._lock = threading.Lock()
        self._queue: deque[_Waiter] = deque()

    def _drain_waiters(self) -> None:
        while self._queue and self._avail >= self._queue[0].needed:
            head = self._queue.popleft()
            self._avail -= head.needed
            head.granted = True
            head.cond.notify()

    def acquire(self, k: int = 1, timeout_ms: int | None = None) -> bool:
        if k <= 0 or k > self._max or (timeout_ms is not None and timeout_ms < 0):
            raise ValueError("invalid acquire arguments")
        deadline = None if timeout_ms is None else time.monotonic() + timeout_ms / 1000.0
        with self._lock:
            if not self._queue and self._avail >= k:
                self._avail -= k
                return True
            if timeout_ms == 0:
                return False
            waiter = _Waiter(k, self._lock)
            self._queue.append(waiter)
            while not waiter.granted:
                rem = None if deadline is None else deadline - time.monotonic()
                if rem is not None and rem <= 0:
                    if not waiter.granted:  # guard race if granted right at deadline
                        self._queue.remove(waiter)
                        self._drain_waiters()
                        return False
                    break
                waiter.cond.wait(timeout=rem)
            return True

    def release(self, k: int = 1) -> None:
        if k <= 0:
            raise ValueError("k must be positive")
        with self._lock:
            if self._avail + k > self._max:
                raise ValueError("over-release exceeds permits_max")
            self._avail += k
            self._drain_waiters()

    def available_permits(self) -> int:
        with self._lock:
            return self._avail
```

### Must-Pass Verification & Edge-Case Tests

- **1. Multi-phase barrier without race-through:** Run 8 threads through 100 back-to-back phases appending `(phase, thread_id)` to a shared list; assert every thread completes phase `p` before ANY thread starts phase `p + 1`, and the optional `action` runs exactly 100 times.
- **2. Single-party barrier:** `ReusableBarrier(1).wait()` returns `0` immediately across repeated calls without blocking.
- **3. Strict FIFO prevents large-request starvation:** With `permits_max=5`, hold 2 permits (3 free), queue Waiter A needing 5 permits, then call `acquire(2, timeout_ms=0)` from B; assert B returns `False` (does not barge ahead of A); release 2 permits and assert A succeeds immediately.
- **4. Head-timeout cascade wakes queued followers:** With `permits_max=5` and 3 free, queue A (needs 5, `timeout_ms=30`), then B (needs 2, `timeout_ms=500`) and C (needs 1, `timeout_ms=500`); assert A returns `False` after 30 ms and BOTH B and C immediately succeed with `available_permits() == 0`.
- **5. Boundary validation:** Verify `parties <= 0`, `k > permits_max`, `k <= 0`, and `release()` exceeding `permits_max` all raise `ValueError`.
