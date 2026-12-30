# Thread-Safe Connection Pool - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Thread-safe bounded pool of reusable connections created lazily via an injected connector callable up to `size_max`, supporting blocking `acquire(timeout_ms)`, `release(conn)`, optional context-manager borrowing, health validation on borrow with broken-connection replacement, idle timeout eviction (governed by an injectable monotonic integer-ms clock), and safe `close()` shutdown.
- **Out of scope:** Real TCP/TLS sockets or SQL wire protocols, background pre-warming threads for `min_idle` (held as a wrench), max connection lifetime rotation (held as a wrench), and distributed pool coordination across processes.

## Opening Prompt (Given Upfront)

Design a thread-safe, bounded connection pool that manages reusable client connections up to a maximum pool size. Callers should be able to borrow a connection with an optional wait timeout and return it when finished, with unhealthy or stale idle connections automatically discarded and replaced. The pool should also support shutting down cleanly without leaking open connections.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The pool manages opaque connection objects created by an injected `create_fn() -> Conn`.
  - Lifecycle callbacks injected at construction: `create_fn()`, optional `validate_fn(conn) -> bool` (defaults to always healthy), and optional `close_fn(conn) -> None` (defaults to calling `conn.close()` if present or no-op).
  - Connections transition through clear lifecycle states: idle in pool, borrowed by a caller, or closed/destroyed.
- **Core Business Rules & Limits**
  - Lazy creation: the pool starts empty (0 open connections) and creates new connections only when `acquire` finds no usable idle connection and total live connections (borrowed + idle + currently-creating) is below `size_max`.
  - Hard capacity invariant: total live plus in-progress connection creations must never exceed `size_max`.
  - Slow `create_fn()`, `validate_fn()`, and `close_fn()` calls must NOT run while holding the pool's main lock, so slow network handshakes do not stall other threads releasing or acquiring healthy connections.
  - Validation on borrow: before handing an idle connection to a caller, check if it exceeded `idle_timeout_ms` (if configured) or fails `validate_fn(conn)`; if stale or unhealthy, close it, free its capacity slot, and either try another idle connection or create a replacement.
  - Safe shutdown (`close()`): marks the pool closed, rejects all new and waiting `acquire` calls, immediately closes all currently idle connections, and closes any currently borrowed connections as soon as callers `release` them.
- **Exact Boundaries & Edge Cases**
  - Constructor validates `size_max > 0` and (when set) `idle_timeout_ms > 0`, raising `ValueError` otherwise; `acquire` raises `ValueError` if `timeout_ms is not None and timeout_ms < 0`.
  - Idle expiry boundary: a connection returned to idle at `idle_since_ms` is considered stale whenever `clock() - idle_since_ms >= idle_timeout_ms`.
  - If `create_fn()` raises an exception during `acquire`, the reserved capacity slot must be released and waiters notified so the pool does not permanently lose a slot (no slot leak).
  - Releasing an unknown connection or double-releasing an already-returned connection must raise an error (for example, `ValueError`) rather than corrupting pool accounting or duplicating an idle handle.
  - Returning a broken connection: if `release(conn, broken=True)` is supported (or if `validate_fn` fails on return/borrow), the broken connection is closed and its slot is freed for a waiting thread.
  - Waiting timeout boundary: `timeout_ms == 0` fails fast if no connection can be immediately obtained or created; spurious wakeups must respect the original deadline.
- **API, Return Values & Error Contracts**
  - `ConnectionPool(create_fn, size_max, validate_fn=None, close_fn=None, idle_timeout_ms=None, clock=None)`
  - `acquire(timeout_ms: int | None = None) -> Conn` (`timeout_ms=None` waits indefinitely; `timeout_ms=0` fails fast; raises `PoolTimeoutError` on timeout, `PoolClosedError` if closed, or propagates `create_fn` errors).
  - `release(conn: Conn, broken: bool = False) -> None` (raises `ValueError` on unknown or double-released connections; optional `borrow(timeout_ms=None)` context manager guarantees release on exit).
  - `close() -> None` (idempotent) and `evict_idle() -> int` (optional explicit idle sweep).
  - Optional stats inspection: `active_count`, `idle_count`, `total_count`.
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency is strictly in scope.
  - Injectable monotonic integer-ms clock (`clock: Callable[[], int] | None = None`) governs idle expiration timestamps; blocking waits use monotonic deadlines so spurious wakeups cannot stretch `timeout_ms`.
  - Purely in-memory resource management; no persistence.
- **Scale & Non-Functional Targets**
  - Fast-path borrow/return of an idle healthy connection should be O(1) time.
  - Must remain deadlock-free and leak-free under high contention (e.g., 50+ threads competing for a pool of size 5 with slow `create_fn` and intermittent failures).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Idle selection order: LIFO (most recently used connection first, keeping hot connections warm and letting cold ones expire) vs. FIFO (spreading load evenly across connections).
- Waiter wake-up policy: FIFO fair handoff vs. non-fair condition notification, and whether a failing `validate_fn` or `create_fn` loops within the remaining `timeout_ms` budget or fails immediately.
- Validating on `acquire` vs. validating on `release` (or both), and the latency vs. stale-connection tradeoff.
- Leak detection: whether to track checkout timestamps or caller metadata to flag connections held past a threshold, vs. relying on context-manager discipline.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Max Connection Lifetime Rotation):** Downstream databases recycle connections behind a load balancer, so every connection must be retired once its total age exceeds `max_lifetime_ms` even if it is constantly busy and never goes idle. Ask where the age check happens and how to avoid thundering-herd simultaneous expiry of connections created together.
- **Wrench 2 (Minimum Idle Warm Pool):** Add a `min_idle` target so the pool proactively keeps at least `min_idle` healthy connections warm without blocking caller `acquire` calls. Ask how a background maintainer coordinates with `size_max`, `close()`, and failing `create_fn()` calls.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** What happens to your `total_connections` count if `create_fn()` throws a `ConnectionRefusedError` after you unlocked the pool to run it?
- **Level 2 (Constraint/Property):** Reserving a capacity slot before unlocking to run `create_fn()` prevents exceeding `size_max`, and returning that slot in an error handler prevents permanently shrinking the pool.
- **Level 3 (Conceptual Pivot):** Track exact pool accounting under one lock (`idle` connections, `in_use` set, and `creating` count, enforcing `len(idle) + len(in_use) + creating <= size_max`), and perform all I/O callbacks (`create_fn`, `validate_fn`, `close_fn`) strictly outside the lock.
- **Level 4 (Direct Rescue):** Under `lock`: (1) pop an idle entry, move its slot to `creating`/validating, release `lock`, check idle expiry and `validate_fn`; if healthy, re-acquire `lock`, add to `in_use`, return it; if unhealthy, close it outside `lock`, re-acquire `lock`, decrement count, notify waiters, and loop. (2) If no idle entry and `total < size_max`, increment `creating`, release `lock`, call `create_fn()` inside `try/except`; on failure, re-acquire `lock`, decrement `creating`, notify waiters, and re-raise; on success, move from `creating` to `in_use` (or close it if pool closed mid-creation). (3) Otherwise wait on condition variable until deadline.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Lock scope during slow callbacks:** "Must `create_fn`, `validate_fn`, and `close_fn` execute outside the pool lock so one slow handshake does not stall other callers?" (Default assumption: yes, reserve a slot under the lock and run all callbacks unlocked.)
- **2. Slot accounting on `create_fn` failure:** "If `create_fn()` raises an exception, should the reserved capacity slot be freed immediately and waiters notified?" (Default assumption: yes, never leak a pool slot on error.)
- **3. Idle expiration and validation timing:** "Should stale idle connections (`now - idle_since_ms >= idle_timeout_ms`) and `validate_fn(conn)` checks happen on `acquire`, with invalid connections closed and replaced?" (Default assumption: yes, check lazily on borrow plus optional `evict_idle()`.)
- **4. Double-release and unknown handles:** "How should `release(conn)` handle an unknown or already-returned connection?" (Default assumption: track checked-out connections by identity and raise `ValueError`.)
- **5. Shutdown semantics (`close()`):** "When `close()` runs while connections are checked out, should idle connections close immediately, new/waiting acquires fail with `PoolClosedError`, and borrowed connections close as they are released?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
PoolClosedError / PoolTimeoutError (Exceptions)

_IdleEntry
  +-- conn: Conn
  +-- idle_since_ms: int

ConnectionPool
  +-- _cond: threading.Condition
  +-- _size_max: int
  +-- _idle_timeout_ms: int | None
  +-- _idle: deque[_IdleEntry]      (LIFO pop for warm reuse)
  +-- _in_use: dict[int, Conn]      (id(conn) -> conn)
  +-- _creating: int                (reserved slots for create/validate)
  +-- _closed: bool
  +-- acquire(timeout_ms=None) -> Conn
  +-- release(conn, broken=False) -> None
  +-- borrow(timeout_ms=None) -> ContextManager[Conn]
  +-- close() -> None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Keeps all state in one `Condition` + `deque` + `dict[int, Conn]` + `_creating` integer instead of building a multi-state connection wrapper class hierarchy or background eviction daemon.
- Uses LIFO idle selection (`pop()`) to keep hot connections warm and let cold ones expire naturally, skipping configurable eviction strategy plugins.
- Leaves `min_idle` pre-warming, `max_lifetime_ms` jittered rotation, and leak-detection stack traces out of the baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** `collections.deque[_IdleEntry]` for idle connections, `dict[int, Conn]` keyed by `id(conn)` for checked-out validation, integer `_creating` for in-flight creation/validation slots, all guarded by one `threading.Condition`.
- **Key invariants:**
  - `len(_idle) + len(_in_use) + _creating <= _size_max` holds at every instant.
  - Every `create_fn`, `validate_fn`, and `close_fn` call runs strictly outside `self._cond`.
  - If `close()` runs while a thread is inside `create_fn` or `validate_fn`, that thread detects `self._closed` upon re-acquiring `self._cond`, releases its `_creating` slot, closes the connection outside the lock, and raises `PoolClosedError`.
  - `id(conn)` lookup in `_in_use` catches both unknown handles and double-release in O(1).
- **Complexity:** O(1) fast path for acquiring a healthy idle connection and for `release`; O(size_max) worst case for `close()`; O(size_max) space.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Generic, TypeVar

C = TypeVar("C")


class PoolClosedError(Exception):
    pass


class PoolTimeoutError(Exception):
    pass


class ConnectionPool(Generic[C]):
    def __init__(
        self,
        create_fn: Callable[[], C],
        size_max: int,
        validate_fn: Callable[[C], bool] | None = None,
        close_fn: Callable[[C], None] | None = None,
        idle_timeout_ms: int | None = None,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if size_max <= 0 or (idle_timeout_ms is not None and idle_timeout_ms <= 0):
            raise ValueError("invalid pool configuration")
        self._create_fn = create_fn
        self._validate_fn = validate_fn or (lambda _c: True)
        self._close_fn = close_fn or (lambda c: getattr(c, "close", lambda: None)())
        self._size_max, self._idle_timeout_ms = size_max, idle_timeout_ms
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._cond = threading.Condition(threading.Lock())
        self._idle: deque[tuple[C, int]] = deque()
        self._in_use: dict[int, C] = {}
        self._creating = 0
        self._closed = False

    def _finish_slot(self, conn: C | None) -> C | None:
        with self._cond:
            self._creating -= 1
            if conn is not None and not self._closed:
                self._in_use[id(conn)] = conn
                return conn
            self._cond.notify_all()
        if conn is not None:
            self._close_fn(conn)
        return None

    def acquire(self, timeout_ms: int | None = None) -> C:
        if timeout_ms is not None and timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        deadline = None if timeout_ms is None else time.monotonic() + timeout_ms / 1000.0
        while True:
            with self._cond:
                while not self._closed and not self._idle and (len(self._in_use) + self._creating) >= self._size_max:
                    rem = None if deadline is None else deadline - time.monotonic()
                    if rem is not None and rem <= 0:
                        raise PoolTimeoutError("timed out")
                    self._cond.wait(timeout=rem)
                if self._closed:
                    raise PoolClosedError("pool is closed")
                candidate = self._idle.pop() if self._idle else None
                self._creating += 1  # reserve slot before running I/O unlocked
            if candidate is not None:
                conn, idle_since = candidate
                stale = self._idle_timeout_ms is not None and (self._clock() - idle_since) >= self._idle_timeout_ms
                if not stale and self._validate_fn(conn):
                    acquired = self._finish_slot(conn)
                    if acquired is not None:
                        return acquired
                    raise PoolClosedError("pool closed during validation")
                self._close_fn(conn)
                self._finish_slot(None)
                continue
            try:
                conn = self._create_fn()
            except BaseException:
                self._finish_slot(None)
                raise
            acquired = self._finish_slot(conn)
            if acquired is not None:
                return acquired
            raise PoolClosedError("pool closed during creation")

    def release(self, conn: C, broken: bool = False) -> None:
        with self._cond:
            if id(conn) not in self._in_use:
                raise ValueError("unknown or already released connection")
            del self._in_use[id(conn)]
            close_after = broken or self._closed
            if not close_after:
                self._idle.append((conn, self._clock()))
            self._cond.notify()
        if close_after:
            self._close_fn(conn)

    @contextmanager
    def borrow(self, timeout_ms: int | None = None) -> Iterator[C]:
        conn = self.acquire(timeout_ms=timeout_ms)
        try:
            yield conn
        finally:
            self.release(conn)

    def close(self) -> None:
        with self._cond:
            self._closed = True
            to_close = [c for c, _ in self._idle]
            self._idle.clear()
            self._cond.notify_all()
        for conn in to_close:
            self._close_fn(conn)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Hard `size_max` cap under concurrent slow creation:** Set `size_max=3` with a 30 ms `create_fn` and spawn 12 threads; assert `create_fn` runs at most 3 times total, active connections never exceed 3, and all threads eventually borrow and release cleanly.
- **2. Zero slot leak when `create_fn` fails:** Make `create_fn` fail twice then succeed on `size_max=1`; assert the first two `acquire` calls propagate the error and the third succeeds without deadlocking.
- **3. Stale idle eviction and unhealthy replacement:** Return a connection at `t=0`, advance fake clock to `t=idle_timeout_ms` (or flip `validate_fn` to `False`), call `acquire()`; assert the old connection is closed via `close_fn` and a fresh connection is created and returned.
- **4. Double-release and unknown-handle rejection:** Call `release(conn)` twice and call `release(foreign_conn)`; assert both raise `ValueError` without corrupting `idle` or `in_use`.
- **5. Graceful `close()` with active borrowers and blocked waiters:** Borrow all connections, block a waiter on `acquire(timeout_ms=500)`, call `close()`; assert the waiter immediately receives `PoolClosedError`, idle connections close right away, and active connections close when released.
