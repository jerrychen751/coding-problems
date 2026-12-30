# Thread-Safe Bounded Blocking Queue - Interviewer Spec

- **Source:** lld/components/todo_bounded_blocking_queue.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Fixed-capacity, thread-safe FIFO blocking queue supporting multiple concurrent producers and consumers.
  - Blocking `put` and `get` with optional millisecond timeouts and graceful shutdown via `close()`.
  - Operations: `put`, `get`, `close`, `is_closed`, and `__len__`.
- **Out of scope:**
  - Separate `not_full`/`not_empty` condition variable optimization, batch `put_many`/`get_many`, non-blocking `try_put`/`try_get`, and wait-time telemetry (save for follow-up wrenches).
  - Priority ordering, persistence, or inter-process IPC.

## Opening Prompt (Given Upfront)

Design and implement a fixed-capacity, thread-safe FIFO blocking queue for concurrent producers and consumers. `put` should block when the queue is full, `get` should block when the queue is empty, both should support an optional millisecond timeout, and `close` should shut the queue down gracefully. Clarify close/drain behavior, timeout contracts, and exception semantics before designing your synchronization logic.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The queue is generic over item type (`Generic[T]`) and bounded to a fixed positive integer `capacity`.
  - Ordering is strict FIFO (first-in, first-out).
  - `None` may be stored as a valid payload item, so `None` cannot be returned to mean empty or closed.
- **Core Business Rules & Limits**
  - `put(item, timeout_ms=None)`:
    - If the queue is already closed, raises `QueueClosedError` immediately.
    - While the queue is full (`len == capacity`) and still open, blocks until space becomes available, the queue is closed, or `timeout_ms` elapses.
    - If the queue becomes closed while a producer is blocked in `put`, wakes up and raises `QueueClosedError`.
    - If `timeout_ms` elapses before space opens, raises `QueueTimeoutError`.
  - `get(timeout_ms=None)`:
    - Returns the oldest buffered item in FIFO order.
    - Graceful drain on close: if the queue is closed but STILL holds buffered items, `get()` continues returning those buffered items in FIFO order until the buffer is empty.
    - While the queue is empty and open, blocks until an item arrives, the queue is closed, or `timeout_ms` elapses.
    - If the queue is empty and closed (either already closed or closed while a consumer is blocked waiting), raises `QueueClosedError`.
    - If `timeout_ms` elapses before an item arrives, raises `QueueTimeoutError`.
  - `close()`: marks the queue closed (idempotent: calling `close()` multiple times is a safe no-op after the first) and wakes ALL currently blocked producers and consumers.
  - `is_closed()`: thread-safely returns `True` if `close()` has been called, else `False`.
  - `__len__()`: thread-safely returns the current number of buffered items.
- **Exact Boundaries & Edge Cases**
  - `capacity <= 0` in the constructor raises `ValueError`.
  - `timeout_ms < 0` in `put` or `get` raises `ValueError`.
  - `timeout_ms == 0` is valid (immediate check: succeeds if space/item is available right now, otherwise raises `QueueTimeoutError` or `QueueClosedError`).
  - `timeout_ms is None` waits indefinitely until unblocked by state change or `close()`.
  - Spurious wakeups and concurrent multi-producer/multi-consumer contention must NOT corrupt capacity bounds, double-consume items, or allow timed waits to stretch far past `timeout_ms`.
  - After `close()`, `put()` ALWAYS raises `QueueClosedError` (even if space is available or `timeout_ms == 0`), while `get()` drains remaining items first and only raises `QueueClosedError` once empty.
  - All items produced by N producer threads before `close()` must be consumed exactly once across M consumer threads with zero lost or duplicated items.
- **API, Return Values & Error Contracts**
  - `QueueClosedError(Exception)`.
  - `QueueTimeoutError(Exception)`.
  - `BoundedBlockingQueue(capacity: int)`: raises `ValueError` if `capacity <= 0`.
  - `put(item: T, timeout_ms: int | None = None) -> None`: raises `ValueError`, `QueueClosedError`, or `QueueTimeoutError`.
  - `get(timeout_ms: int | None = None) -> T`: raises `ValueError`, `QueueClosedError`, or `QueueTimeoutError`.
  - `close() -> None`: idempotent.
  - `is_closed() -> bool`.
  - `__len__() -> int`.
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency (Python `threading`) is IN SCOPE and core to the problem.
  - Timeouts use real monotonic wall-clock timing (`time.monotonic()`), measured in integer milliseconds (`timeout_ms`).
  - Purely in-memory; no persistence.
- **Scale & Non-Functional Targets**
  - O(1) enqueue and dequeue per item.
  - Zero busy-waiting/spin-loops while blocked (threads must sleep on synchronization primitives and wake promptly on handoff or `close()`).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **One Condition variable vs. two Conditions (`not_full` and `not_empty`):** Ask what happens if producers and consumers share a single `Condition` and call `notify()` vs. `notify_all()` (lost wakeup hazard when a producer wakes another producer instead of a consumer!), versus using two separate `Condition(lock)` objects.
- **Buffer storage:** If asked whether to use `collections.deque` vs. a fixed-size circular buffer array, bounce back and ask what tradeoffs exist in Python for O(1) FIFO ops and clarity.
- **Deadline recalculation on wake:** Ask why passing the original `timeout_ms` repeatedly into `cond.wait(timeout)` inside a `while` loop can cause a thread to wait far longer than `timeout_ms` under contention, and how using a monotonic deadline fixes it.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Avoiding thundering herd wakeups):** "If you used one `Condition` with `notify_all()`, 50 waiting producers and 50 waiting consumers wake up on every single `put` or `get`. How do you split into separate `not_full` and `not_empty` conditions sharing one lock while still making sure `close()` wakes everyone cleanly?"
- **Wrench 2 (Batch APIs & fairness):** "Add `put_many(items, timeout_ms=None)` and `get_many(count_max, timeout_ms=None)` (or non-blocking `try_put`/`try_get` plus queue wait-time metrics). Should `put_many` be atomic (all-or-nothing) or incremental, and what deadlock happens if `len(items) > capacity`?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if 2 producers are waiting on a full queue and 1 consumer calls `get()` followed by `cond.notify()` on a single shared condition variable. Could a consumer wake another consumer or a producer wake another producer and stall the system?"
- **Level 2 (Constraint/Property):** "Condition waits must always live inside a `while` loop (never an `if`) to guard against spurious wakeups and racing threads stealing the slot, and timeouts must track remaining time against a fixed monotonic deadline."
- **Level 3 (Conceptual Pivot):** "Protect the buffer and `_closed` flag with one `threading.Lock`, create two `threading.Condition(lock)` variables (`_not_full` for producers, `_not_empty` for consumers), notify `_not_empty` after `put` and `_not_full` after `get`, and call `notify_all()` on both inside `close()`."
- **Level 4 (Direct Rescue):** "Use `lock = threading.Lock()`, `not_full = threading.Condition(lock)`, `not_empty = threading.Condition(lock)`, `buf = deque()`, and `closed = False`. In `put`, loop `while not closed and len(buf) == capacity:` waiting on `not_full` with `remaining = deadline - time.monotonic()`, raising `QueueTimeoutError` if `remaining <= 0`; after loop raise `QueueClosedError` if `closed`, else append and `not_empty.notify()`. In `get`, loop `while not buf and not closed:` waiting on `not_empty`; after loop if `buf` popleft and `not_full.notify()`, else raise `QueueClosedError`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Close vs. drain semantics:** "After `close()` is called, should `put()` fail immediately with `QueueClosedError` while `get()` continues draining buffered items in FIFO order before raising `QueueClosedError`?" (Default: yes, graceful drain on consumers, immediate reject on producers.)
- **Waiting threads during `close()`:** "Must `close()` wake every blocked producer and consumer so waiting producers and empty-queue consumers raise `QueueClosedError` instead of hanging?" (Default: yes, and `close()` is idempotent.)
- **Timeout boundaries (`None`, `0`, `< 0`):** "Does `timeout_ms=None` wait indefinitely, `timeout_ms=0` attempt an immediate non-blocking check, and `timeout_ms < 0` raise `ValueError`?" (Default: yes.)
- **Storing `None` payloads:** "Can `None` be enqueued as a valid item, meaning we must signal closed/timeout via exceptions rather than returning `None`?" (Default: yes, `QueueClosedError` and `QueueTimeoutError`.)
- **Multi-producer / multi-consumer concurrency:** "Must the queue support multiple concurrent producer and consumer threads with zero busy-waiting?" (Default: yes, condition-variable blocking.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
QueueClosedError (Exception)
QueueTimeoutError (Exception)

BoundedBlockingQueue[T]
  - _capacity: int
  - _buf: deque[T]
  - _closed: bool
  - _lock: threading.Lock
  - _not_full: threading.Condition     (shares _lock; producers wait here)
  - _not_empty: threading.Condition    (shares _lock; consumers wait here)
  --------------------------------
  + put(item, timeout_ms=None) -> None
  + get(timeout_ms=None) -> T
  + close() -> None
  + is_closed() -> bool
  + __len__() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Sharing a single `threading.Lock` between two `Condition` objects (`_not_full` and `_not_empty`) over a `collections.deque` eliminates lost wakeups and unnecessary producer-wakes-producer churn in ~60 lines.
- Using `while` predicate loops with a monotonic `deadline = time.monotonic() + timeout_ms / 1000.0` handles spurious wakeups and stolen slots cleanly without custom semaphores or ring-buffer pointer arithmetic.
- Skip batch `put_many`/`get_many`, metrics collectors, and fairness queues until follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_buf: deque[T]` bounded by `_capacity`; `_lock` protects `_buf` and `_closed`; `_not_full` and `_not_empty` share `_lock`.
- **Invariants:** `0 <= len(_buf) <= _capacity` at all times; once `_closed` becomes `True`, it never reverts to `False`; `put()` checks `_closed` before timeout so closed queues always raise `QueueClosedError`; `get()` checks `len(_buf) > 0` before raising `QueueClosedError` so buffered items always drain completely; `close()` calls `notify_all()` on both conditions.
- **Thread safety:** Fully thread-safe across arbitrary producer and consumer threads; zero spin-waiting.
- **Complexity:** `put`, `get`, `close`, `is_closed`, and `__len__` are O(1) time (excluding blocking wait); space is O(capacity).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import deque
import threading
import time
from typing import Generic, TypeVar

T = TypeVar("T")


class QueueClosedError(Exception):
    pass


class QueueTimeoutError(Exception):
    pass


class BoundedBlockingQueue(Generic[T]):
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._capacity = capacity
        self._buf: deque[T] = deque()
        self._closed = False
        self._lock = threading.Lock()
        self._not_full = threading.Condition(self._lock)
        self._not_empty = threading.Condition(self._lock)

    def put(self, item: T, timeout_ms: int | None = None) -> None:
        if timeout_ms is not None and timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        deadline = None if timeout_ms is None else time.monotonic() + timeout_ms / 1000.0
        with self._lock:
            while not self._closed and len(self._buf) >= self._capacity:
                if deadline is None:
                    self._not_full.wait()
                else:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise QueueTimeoutError("put timed out")
                    self._not_full.wait(timeout=remaining)
            if self._closed:
                raise QueueClosedError("cannot put into a closed queue")
            self._buf.append(item)
            self._not_empty.notify()

    def get(self, timeout_ms: int | None = None) -> T:
        if timeout_ms is not None and timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        deadline = None if timeout_ms is None else time.monotonic() + timeout_ms / 1000.0
        with self._lock:
            while not self._buf and not self._closed:
                if deadline is None:
                    self._not_empty.wait()
                else:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise QueueTimeoutError("get timed out")
                    self._not_empty.wait(timeout=remaining)
            if not self._buf:
                raise QueueClosedError("queue is closed and empty")
            item = self._buf.popleft()
            self._not_full.notify()
            return item

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._not_full.notify_all()
            self._not_empty.notify_all()

    def is_closed(self) -> bool:
        with self._lock:
            return self._closed

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_bounded_blocking_queue`.
- **Validation and timeouts:** `capacity <= 0` and `timeout_ms < 0` raise `ValueError`; putting on a full queue or getting from an empty queue raises `QueueTimeoutError` after `timeout_ms`.
- **Blocking producer-consumer handoff:** A producer blocked on a full capacity-1 queue unblocks immediately when a consumer calls `get()`, preserving strict FIFO order.
- **Close wakes waiters and drains buffered items:** Calling `close()` (idempotently) wakes blocked producers and empty-queue consumers with `QueueClosedError`, while already-buffered items drain in FIFO order before `get()` raises `QueueClosedError`.
- **Multi-producer / multi-consumer integrity:** 4 producers writing 150 items each and 4 consumers draining until `QueueClosedError` receive all 600 items with zero loss, duplication, or deadlock.
