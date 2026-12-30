# Fair / Writer-Preference Read-Write Lock - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Thread-safe read-write lock allowing multiple concurrent readers OR one exclusive writer, enforcing writer preference (newly arriving readers block whenever a writer is active or waiting so writers cannot starve under continuous read traffic), exposed via both `acquire_read` / `release_read`, `acquire_write` / `release_write`, and safe `read_lock()` / `write_lock()` context managers that release properly on exceptions.
- **Out of scope:** Strict FIFO turn-taking across all readers and writers (held as a wrench), lock acquisition timeouts (held as a wrench), upgradeable read-to-write locks (held as a wrench), re-entrant recursive read/write locking by the same thread, and cross-process shared-memory locks.

## Opening Prompt (Given Upfront)

Design a thread-safe read-write lock with writer preference. Multiple reader threads should be able to hold the lock at the same time, while a writer thread requires exclusive access with no active readers or other writers. Unlike a naive reader-preference lock, waiting writers must not starve when new reader threads keep arriving continuously.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A single `FairRWLock` instance protects one logical resource.
  - Threads request either shared read access or exclusive write access.
  - Non-reentrant in the baseline: a single thread must not attempt to acquire a write lock while already holding a read lock (or acquire a write lock twice); document clearly rather than silently deadlocking if asked.
- **Core Business Rules & Limits**
  - Mutual exclusion invariants:
    - Multiple readers may hold the lock simultaneously (`active_readers >= 0`).
    - At most one writer may hold the lock (`active_writers in {0, 1}`).
    - Readers and writers are mutually exclusive: never `active_readers > 0` and `active_writers > 0` at the same time.
  - Writer-preference fairness rule:
    - A newly arriving reader may acquire the lock immediately only if no writer is currently active AND no writer is currently waiting.
    - If one or more writers are waiting, newly arriving readers must wait until all waiting writers have finished (while readers already holding the lock finish normally and release).
    - A waiting writer may acquire the lock once `active_readers == 0` and `active_writers == 0`.
  - Context managers (`with rwlock.read_lock(): ...` and `with rwlock.write_lock(): ...`) must guarantee release even if the wrapped code raises an exception.
- **Exact Boundaries & Edge Cases**
  - Calling `release_read()` when no reader holds the lock (or `release_write()` when no writer holds the lock) must raise a `RuntimeError` rather than driving active counters negative.
  - Writer ownership check: recording the owning writer thread ID ensures a thread that does not hold the write lock cannot call `release_write()` (raises `RuntimeError`).
  - Spurious wakeups: waiting threads must re-check the full invariant condition before entering the critical section.
  - When a writer releases the lock and another writer is waiting, a waiting writer must get priority over waiting readers; when no writers are waiting, ALL waiting readers should be woken so they can run concurrently rather than waking only one reader.
  - If a waiting writer is interrupted or fails before acquiring (for example, if timeouts are later added), `waiting_writers` must still be decremented in cleanup so readers are not blocked forever.
- **API, Return Values & Error Contracts**
  - `acquire_read() -> None`, `release_read() -> None`
  - `acquire_write() -> None`, `release_write() -> None`
  - `read_lock()` -> context manager, `write_lock()` -> context manager
  - Optional inspection helpers for testing/diagnostics: `active_readers`, `active_writers`, `waiting_writers`.
  - Raise `RuntimeError` on invalid release (unmatched release or wrong writer thread).
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency is strictly in scope; stress tests run many concurrent reader and writer threads verifying both mutual exclusion and writer progress under continuous reader arrivals.
  - Purely in-memory synchronization primitive; no persistence or clock dependency in the baseline.
- **Scale & Non-Functional Targets**
  - Uncontended acquire and release should be O(1) time.
  - No busy-waiting or `time.sleep` polling loops; blocked threads must suspend cleanly until signaled.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Single condition variable with `notify_all()` vs. separate reader and writer condition variables sharing one lock, and the tradeoff between wake-up storms ("thundering herd") and implementation simplicity.
- Writer-preference fairness (can starve readers under continuous write arrivals) vs. strict FIFO phase/ticket fairness (prevents both reader and writer starvation while still batching adjacent readers).
- Enforcing per-thread reader ownership tracking (to catch mismatched `release_read` by a thread that never acquired) vs. simple integer counter tracking.
- Supporting optional re-entrancy vs. explicitly keeping the primitive non-reentrant and failing fast on self-deadlock detection.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Strict FIFO Fairness Across Readers and Writers):** Under heavy write traffic, pure writer-preference can now starve readers indefinitely. Upgrade the lock to strict FIFO fairness: requests are served in arrival order, while consecutive queued readers still run together as a batch once they reach the front of the line.
- **Wrench 2 (Acquisition Timeouts and Upgradeable Read Locks):** Add `timeout_ms` to `acquire_read(timeout_ms)` and `acquire_write(timeout_ms)` (returning `bool`), ensuring timed-out waiting writers clean up their waiting state without stranding readers. Then probe: why does upgrading a standard shared read lock to a write lock deadlock when two readers try simultaneously, and how would an explicit upgradeable read lock prevent it?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose 3 readers are currently inside the lock, writer W1 arrives and starts waiting, and then reader R4 arrives. Under your current code, can R4 sneak in ahead of W1?
- **Level 2 (Constraint/Property):** Tracking `waiting_writers` separately from `active_writers` lets arriving readers check both conditions before entering, and waking waiting threads properly on release ensures waiting readers can resume concurrently once `waiting_writers` hits zero.
- **Level 3 (Conceptual Pivot):** Guard `active_readers`, `active_writers`, and `waiting_writers` under a single monitor lock and condition variable(s); have `acquire_read` wait while `active_writers > 0 or waiting_writers > 0`, and have `acquire_write` increment `waiting_writers` before waiting while `active_readers > 0 or active_writers > 0` (always decrementing `waiting_writers` in a `finally` block).
- **Level 4 (Direct Rescue):** Use one `Lock` and one `Condition` (or two `Condition`s `read_cond`/`write_cond` sharing that `Lock`). In `acquire_read`: under lock, loop `while active_writers > 0 or waiting_writers > 0: cond.wait()`, then `active_readers += 1`. In `release_read`: validate `active_readers > 0`, decrement `active_readers`, and if `active_readers == 0`, call `cond.notify_all()` (or `write_cond.notify()`). In `acquire_write`: increment `waiting_writers`, in `try` loop `while active_readers > 0 or active_writers > 0: cond.wait()`, set `active_writers = 1` and record owner thread, and in `finally` decrement `waiting_writers`. In `release_write`: validate owner, set `active_writers = 0`, and call `cond.notify_all()` (or notify one writer if `waiting_writers > 0`, else `read_cond.notify_all()`).

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Fairness policy (writer-preference vs. strict FIFO):** "Should newly arriving readers block whenever a writer is active or waiting (writer preference), leaving strict FIFO turn-taking as a follow-up?" (Default assumption: yes, writer preference prevents writer starvation under continuous reads.)
- **2. Re-entrancy and lock upgrades:** "Is the lock non-reentrant with no read-to-write upgrade in the baseline?" (Default assumption: yes, document non-reentrancy clearly.)
- **3. Release validation:** "Should unmatched `release_read()` or `release_write()` by a non-owner raise `RuntimeError` rather than driving counters negative?" (Default assumption: yes, track writer owner thread ID and guard `active_readers > 0`.)
- **4. Wakeup efficiency:** "Should we use separate reader and writer condition variables sharing one lock so waking one writer does not wake sleeping readers, while releasing the last writer wakes all waiting readers together?" (Default assumption: yes, two conditions on one lock is clean and avoids wasted wakeups.)
- **5. Context manager exception safety:** "Should `read_lock()` and `write_lock()` context managers guarantee release even when the body raises?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
FairRWLock
  +-- _lock: threading.Lock
  +-- _read_cond: threading.Condition(_lock)
  +-- _write_cond: threading.Condition(_lock)
  +-- _active_readers: int
  +-- _active_writers: int
  +-- _waiting_writers: int
  +-- _writer_tid: int | None
  +-- acquire_read() / release_read() -> None
  +-- acquire_write() / release_write() -> None
  +-- read_lock() / write_lock() -> ContextManager[None]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses two `threading.Condition` objects sharing one `threading.Lock` (targeted wakeups without thundering herd) in ~50 lines, rather than a custom linked waiter queue or OS futex bindings.
- Tracks only writer thread ownership (`_writer_tid`) and integer reader count instead of per-thread reader maps (sufficient to reject invalid releases cleanly without per-acquire dict overhead).
- Leaves strict FIFO reader/writer batching, timeouts, and upgradeable locks as follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** One `threading.Lock` shared by `_read_cond` and `_write_cond`, plus integer counters `_active_readers`, `_active_writers`, `_waiting_writers`, and `_writer_tid`.
- **Key invariants:**
  - Mutual exclusion: `not (_active_readers > 0 and _active_writers > 0)` and `_active_writers in (0, 1)` always hold.
  - Writer preference: `acquire_read` waits while `_active_writers > 0 or _waiting_writers > 0`.
  - `_waiting_writers` is ALWAYS decremented in a `finally` block inside `acquire_write` so interrupted waits never permanently block readers.
  - On `release_read`, wake one writer only when `_active_readers == 0 and _waiting_writers > 0`; on `release_write`, wake one writer if `_waiting_writers > 0`, else `notify_all()` on `_read_cond` so all waiting readers run concurrently.
- **Complexity:** O(1) time for uncontended acquire and release; O(1) memory.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager


class FairRWLock:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._read_cond = threading.Condition(self._lock)
        self._write_cond = threading.Condition(self._lock)
        self._active_readers = 0
        self._active_writers = 0
        self._waiting_writers = 0
        self._writer_tid: int | None = None

    def acquire_read(self) -> None:
        with self._lock:
            while self._active_writers > 0 or self._waiting_writers > 0:
                self._read_cond.wait()
            self._active_readers += 1

    def release_read(self) -> None:
        with self._lock:
            if self._active_readers <= 0:
                raise RuntimeError("release_read called with no active readers")
            self._active_readers -= 1
            if self._active_readers == 0 and self._waiting_writers > 0:
                self._write_cond.notify()

    def acquire_write(self) -> None:
        tid = threading.get_ident()
        with self._lock:
            self._waiting_writers += 1
            try:
                while self._active_readers > 0 or self._active_writers > 0:
                    self._write_cond.wait()
                self._active_writers = 1
                self._writer_tid = tid
            finally:
                self._waiting_writers -= 1

    def release_write(self) -> None:
        tid = threading.get_ident()
        with self._lock:
            if self._active_writers == 0 or self._writer_tid != tid:
                raise RuntimeError("current thread does not hold write lock")
            self._active_writers = 0
            self._writer_tid = None
            if self._waiting_writers > 0:
                self._write_cond.notify()
            else:
                self._read_cond.notify_all()

    @contextmanager
    def read_lock(self) -> Iterator[None]:
        self.acquire_read()
        try:
            yield
        finally:
            self.release_read()

    @contextmanager
    def write_lock(self) -> Iterator[None]:
        self.acquire_write()
        try:
            yield
        finally:
            self.release_write()
```

### Must-Pass Verification & Edge-Case Tests

- **1. Concurrent readers overlap:** Spawn 5 readers that wait on a 5-party barrier while holding `read_lock()`; assert all 5 pass the barrier simultaneously (proves shared read concurrency).
- **2. Writer exclusivity:** Run 8 reader threads and 4 writer threads updating a shared non-atomic pair `(a, b)` where writers set `a = b = next_val`; assert readers NEVER observe `a != b` and active writers never exceed 1 or overlap any reader.
- **3. Writer preference prevents starvation:** Hold `read_lock()` in R1, start writer W1 (so `waiting_writers == 1`), then start reader R2; release R1 and assert W1 enters and completes strictly BEFORE R2 acquires the read lock.
- **4. All waiting readers wake concurrently after writer finishes:** Hold `write_lock()` in W1 while 4 readers block; release W1 and assert all 4 readers enter concurrently via a 4-party barrier.
- **5. Invalid release and exception cleanup:** Assert unmatched `release_read()`, `release_write()` from a non-owner thread raise `RuntimeError`, and an exception inside `with rwlock.write_lock():` still releases the lock cleanly.
