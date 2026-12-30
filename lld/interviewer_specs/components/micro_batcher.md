# Micro-Batcher / Write Coalescer - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Thread-safe micro-batcher that collects individual submitted items and invokes a single `batch_fn(items) -> list[results]` whenever either `batch_size_max` items accumulate or `linger_ms` elapses since the first item entered the current batch; returns a per-item future/handle so each caller gets its corresponding result or exception; supports explicit `flush()` and graceful `shutdown()` that flushes remaining items.
- **Out of scope:** Byte-size flush thresholds (held as a wrench), bounded pending queue backpressure rejecting or blocking producers when downstream flushes fall behind (held as a wrench), distributed batching, and async/await event loops.

## Opening Prompt (Given Upfront)

Design a thread-safe micro-batcher that groups individual incoming requests into batches before invoking a downstream batch processor, reducing per-RPC or per-fsync overhead. A batch should flush as soon as it reaches a maximum item count or after a short linger timeout from when the batch started accumulating, whichever comes first. Each caller should receive a future representing its own individual result from the batch.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Callers submit individual items of arbitrary type `T` via `submit(item) -> Future[R]`.
  - The downstream processor is an injected callable `batch_fn(items: list[T]) -> list[R]` that returns a result list aligned positionally (1-to-1, same length and order) with `items`.
  - Each `Future` represents one submitted item's outcome (either its result `R` or an exception).
- **Core Business Rules & Limits**
  - Dual flush trigger: flush the buffered batch as soon as either (a) `len(buffer) == batch_size_max`, or (b) `linger_ms` milliseconds have elapsed since the first item was added to that non-empty batch.
  - Empty batches never invoke `batch_fn`.
  - `batch_fn` must run outside the submission lock so new callers can keep submitting items for the next batch while the previous batch is executing.
  - Positional result mapping: `results[i]` resolves the future for `items[i]`.
  - Graceful `shutdown(wait=True)`: rejects subsequent `submit` calls with a closed error, immediately flushes any buffered items without waiting for `linger_ms`, and waits for in-flight batches to finish when `wait=True`.
- **Exact Boundaries & Edge Cases**
  - Constructor validates `batch_size_max > 0`, `linger_ms >= 0` (`0` flushes immediately), and callable `batch_fn`, raising `ValueError`/`TypeError` otherwise.
  - If `batch_fn` raises an exception, every future in that batch must fail with that exception (none may hang forever), and the background flusher must survive and process subsequent batches.
  - If `batch_fn` returns a list whose length does not match `len(items)`, fail every future in that batch with a clear error (for example, `BatchResultMismatchError` or `RuntimeError`) rather than crashing the worker or leaving trailing futures unresolved.
  - `batch_size_max == 1` triggers an immediate flush on every single submission without waiting for `linger_ms`.
  - Explicit `flush()` immediately triggers dispatch of currently buffered items (if any) without waiting for `linger_ms`.
  - Calling `shutdown()` multiple times is idempotent.
  - `future.result(timeout_ms=None)` blocks until resolved or raises a timeout error if `timeout_ms` elapses first.
- **API, Return Values & Error Contracts**
  - `MicroBatcher(batch_fn, batch_size_max, linger_ms)`
  - `submit(item: T) -> BatchFuture[R]` (raises `BatcherClosedError` after shutdown)
  - `flush() -> None`
  - `shutdown(wait: bool = True) -> None`
  - `BatchFuture`: `is_done() -> bool`, `result(timeout_ms: int | None = None) -> R` (re-raises batch error on failure, raises `TimeoutError` on timeout).
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency is strictly in scope: multiple producer threads calling `submit` concurrently while a background flusher thread dispatches batches on size or `linger_ms` expiration.
  - Uses monotonic time for `linger_ms` deadline calculations (an optional injectable clock or tight `linger_ms` values make tests fast and deterministic).
  - Purely in-memory; no persistence.
- **Scale & Non-Functional Targets**
  - `submit` should be O(1) time and never block on slow downstream `batch_fn` execution in the baseline.
  - No busy-wait polling loops when the buffer is idle: the background flusher sleeps until either a new item arrives or the current batch's linger deadline expires.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Single background flusher thread (preserving batch execution order) vs. handing flushed batches to a worker pool (higher throughput if `batch_fn` is slow, but batches may complete out of order).
- Whether `flush()` only enqueues/triggers the flush asynchronously or blocks until the currently buffered items finish running through `batch_fn`.
- Using Python's standard `concurrent.futures.Future` vs. writing a minimal custom `BatchFuture` with lock/condition/event.
- Partial item failure support: requiring `batch_fn` to return per-item result/error wrappers vs. failing the whole batch on an unhandled exception.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Byte-Size Flush Threshold):** Items have variable serialized sizes (`size_fn(item) -> int`). Flush whenever either `batch_size_max` items accumulate, total buffered bytes would exceed `batch_bytes_max`, or `linger_ms` elapses. Ask what happens if a single item's size exceeds `batch_bytes_max` and whether an item that tips the byte cap belongs to the current batch or starts the next one.
- **Wrench 2 (Bounded Pending Queue Backpressure):** If `batch_fn` slows down to 500 ms per call while producers submit 10,000 items/sec, unbounded batch accumulation will OOM the process. Add `max_pending_items` backpressure so `submit(item, timeout_ms=None)` blocks or fails fast when total buffered + in-flight items hit the limit.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose item 1 arrives at `t = 0` with `linger_ms = 50`, and item 2 arrives at `t = 30`. When should the linger timer expire: at `t = 50` or at `t = 80`?
- **Level 2 (Constraint/Property):** Measuring `linger_ms` from the arrival of the first item in the current batch guarantees bounded latency for every caller, and swapping the active buffer out under the lock lets `batch_fn` run concurrently with incoming submissions.
- **Level 3 (Conceptual Pivot):** Have one background flusher loop waiting on a condition variable: sleep indefinitely while the buffer is empty and open; once the first item arrives, compute `batch_deadline = first_item_time + linger_ms` and wait until `len(buf) >= batch_size_max`, `flush_requested`, `closed`, or `now >= batch_deadline`; then swap `buf` for a fresh list, unlock, invoke `batch_fn`, and resolve each future.
- **Level 4 (Direct Rescue):** Under `cond`: `submit` appends `(item, future)` to `pending`; if `len(pending) == 1`, record `batch_start = monotonic()` and `cond.notify()`; if `len(pending) >= batch_size_max`, `cond.notify()`. The flusher thread holds `cond`: while open and `not pending`, `cond.wait()`; once `pending` is non-empty, loop waiting `remaining = (batch_start + linger_ms) - monotonic()` until `len(pending) >= batch_size_max`, `remaining <= 0`, `flush_flag`, or `closed`; slice up to `batch_size_max` entries off `pending`, reset `batch_start` if leftover items remain, release `cond`, run `batch_fn` inside `try/except`, verify `len(results) == len(batch)`, and resolve or fail every future.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Linger timer anchor:** "Should `linger_ms` be measured from when the first item entered the current empty batch, rather than resetting on every new item?" (Default assumption: yes, anchor at first item so latency is strictly bounded.)
- **2. Concurrent submission during `batch_fn`:** "Must `submit()` stay non-blocking while the previous batch is executing inside `batch_fn`?" (Default assumption: yes, slice the buffer under the lock and run `batch_fn` outside the lock.)
- **3. Result length mismatch and batch exceptions:** "If `batch_fn` raises an exception or returns a list whose length differs from `len(items)`, should every future in that batch fail with that error while the worker stays alive for future batches?" (Default assumption: yes, never leave any future unresolved or kill the background flusher.)
- **4. `flush()` and `shutdown(wait=True)` behavior:** "Should `shutdown(wait=True)` reject new submissions, immediately flush remaining buffered items without waiting for `linger_ms`, and join the flusher thread?" (Default assumption: yes, and `shutdown()` is idempotent.)
- **5. Future implementation:** "Can we use `concurrent.futures.Future` to deliver per-item results and timeouts?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
BatcherClosedError / BatchResultMismatchError (Exceptions)

MicroBatcher
  +-- _batch_fn: Callable[[list[T]], list[R]]
  +-- _max_size: int
  +-- _linger_sec: float
  +-- _cond: threading.Condition
  +-- _pending: deque[tuple[T, Future[R]]]
  +-- _batch_start: float | None
  +-- _flush_req / _closed: bool
  +-- _worker: threading.Thread
  +-- submit(item) -> Future[R]
  +-- flush() -> None
  +-- shutdown(wait=True) -> None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Reuses Python's standard `concurrent.futures.Future` instead of hand-coding a custom future state machine, saving 30+ lines and avoiding wait/timeout bugs.
- Uses one dedicated background flusher thread preserving strict batch order rather than a worker pool with sequence reordering.
- Defers byte-size thresholds and bounded pending-queue backpressure (`max_pending_items`) to follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `collections.deque[tuple[T, Future[R]]]` guarded by a single `threading.Condition`, paired with one flusher `threading.Thread`.
- **Key invariants:**
  - `self._batch_fn` ALWAYS runs outside `self._cond` and inside `try/except BaseException` so the worker loop never dies.
  - Every `Future` returned by `submit()` is guaranteed to finish with `set_result` or `set_exception`.
  - `_batch_start` is anchored when `_pending` transitions from empty to non-empty and updated if leftovers remain after popping `batch_size_max`.
  - Zero busy-waiting: when `_pending` is empty and open, the worker sleeps on `_cond.wait()`.
- **Complexity:** O(1) for `submit`; O(B) per flushed batch of size `B <= batch_size_max`; O(P) memory for P pending items.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from typing import Generic, TypeVar

T, R = TypeVar("T"), TypeVar("R")


class BatcherClosedError(Exception):
    pass


class MicroBatcher(Generic[T, R]):
    def __init__(self, batch_fn: Callable[[list[T]], list[R]], batch_size_max: int, linger_ms: int) -> None:
        if not callable(batch_fn) or batch_size_max <= 0 or linger_ms < 0:
            raise ValueError("invalid config")
        self._batch_fn, self._max_size, self._linger_sec = batch_fn, batch_size_max, linger_ms / 1000.0
        self._cond = threading.Condition(threading.Lock())
        self._pending: deque[tuple[T, Future[R]]] = deque()
        self._batch_start: float | None = None
        self._flush_req = self._closed = False
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def submit(self, item: T) -> Future[R]:
        fut: Future[R] = Future()
        with self._cond:
            if self._closed:
                raise BatcherClosedError("batcher is closed")
            if not self._pending:
                self._batch_start = time.monotonic()
                self._cond.notify()
            self._pending.append((item, fut))
            if len(self._pending) >= self._max_size:
                self._cond.notify()
        return fut

    def flush(self) -> None:
        with self._cond:
            if self._pending:
                self._flush_req = True
                self._cond.notify()

    def shutdown(self, wait: bool = True) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()
        if wait and self._worker.is_alive():
            self._worker.join()

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._pending and not self._closed:
                    self._cond.wait()
                if not self._pending and self._closed:
                    return
                while not self._closed and not self._flush_req and len(self._pending) < self._max_size:
                    rem = (self._batch_start + self._linger_sec) - time.monotonic()  # type: ignore[operator]
                    if rem <= 0:
                        break
                    self._cond.wait(timeout=rem)
                batch = [self._pending.popleft() for _ in range(min(len(self._pending), self._max_size))]
                self._batch_start = time.monotonic() if self._pending else None
                if not self._pending:
                    self._flush_req = False
            try:
                results = self._batch_fn([it for it, _ in batch])
                if len(results) != len(batch):
                    raise RuntimeError("result length mismatch")
            except BaseException as exc:
                for _, fut in batch:
                    fut.set_exception(exc)
            else:
                for (_, fut), res in zip(batch, results):
                    fut.set_result(res)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Size-triggered flush beats linger:** Configure `batch_size_max=4`, `linger_ms=5000`; submit 4 items and assert `batch_fn` is called immediately with all 4 items in order and each future receives its matching positional result.
- **2. Linger-triggered partial flush:** Configure `batch_size_max=10`, `linger_ms=30`; submit 2 items and assert they flush together shortly after 30 ms without waiting for 10 items.
- **3. Exception and length-mismatch resilience:** Make `batch_fn` raise `RuntimeError` on batch 1, return wrong length on batch 2, and succeed on batch 3; assert batches 1 and 2 fail every future cleanly (zero hangs) and batch 3 succeeds normally.
- **4. Concurrent submission during slow `batch_fn`:** Block `batch_fn` on an event for batch 1 while submitting batch 2; assert `submit()` returns futures immediately without waiting for batch 1 to complete.
- **5. Graceful idempotent `shutdown(wait=True)`:** Submit 2 items with `linger_ms=5000`, call `shutdown(wait=True)` twice; assert buffered items flush before `shutdown` returns and a subsequent `submit` raises `BatcherClosedError`.
