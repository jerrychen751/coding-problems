# Fixed Thread Pool with Futures - Interviewer Spec

- **Source:** lld/components/todo_thread_pool.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Fixed-size worker thread pool executing submitted callables (`fn`, `*args`, `**kwargs`) concurrently across `workers_max` worker threads.
  - `TaskFuture[T]` handle supporting `is_done()` and blocking `get_result(timeout_ms)` with exception propagation.
  - Optional bounded pending queue (`queue_size_max`) for backpressure, worker fault isolation, graceful idempotent `shutdown(wait=True)`, and context manager support.
- **Out of scope:**
  - Cancelling queued `TaskFuture`s (`cancel()`), `shutdown(cancel_pending=True)`, and dynamic worker autoscaling with idle expiry (save for follow-up wrenches).
  - Work stealing, task priorities, or `asyncio` integration.

## Opening Prompt (Given Upfront)

Design and implement a fixed-size worker thread pool with futures. Callers submit callables with arguments, receive a `TaskFuture` to check completion or wait for the result (or exception) with an optional timeout, and shut the pool down gracefully once work is submitted. The pool should also support an optional bound on the pending task queue. Clarify shutdown semantics, exception handling, timeouts, and backpressure before sketching your design.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - `ThreadPool(workers_max, queue_size_max=None)` spawns `workers_max` worker threads pulling from a shared pending task queue.
  - `submit(fn, *args, **kwargs)` accepts any callable `Callable[P, T]` with positional and keyword arguments and returns a `TaskFuture[T]`.
  - Each `TaskFuture[T]` tracks the lifecycle of one submitted task (pending/running -> completed with value or failed with exception).
- **Core Business Rules & Limits**
  - Concurrency: up to `workers_max` submitted tasks execute truly concurrently across worker threads.
  - Exception isolation: if `fn(*args, **kwargs)` raises an exception, the worker catches it, stores it on the `TaskFuture`, marks the future done, and stays alive to execute subsequent tasks. Calling `future.get_result()` re-raises that original exception.
  - `TaskFuture.is_done()` returns `True` once the task has finished (whether with a return value or with an exception), else `False`.
  - `TaskFuture.get_result(timeout_ms=None)` blocks until the task completes or `timeout_ms` elapses. If `timeout_ms` elapses first, raises `FutureTimeoutError` (leaving the task running and `is_done()` still `False`). Once complete, returns the result (even if `None`) or re-raises the task's exception; calling `get_result()` multiple times works consistently.
  - Backpressure: if `queue_size_max` is set and the pending queue is full, `submit()` blocks until a worker dequeues a task (or raises `PoolShutdownError` if shutdown occurs).
  - `shutdown(wait=True)`:
    - Prevents any new `submit()` calls immediately (subsequent `submit()` raises `PoolShutdownError`).
    - Allows ALL already-submitted tasks (running and already queued) to run to completion.
    - When `wait=True`, blocks until all worker threads have exited cleanly.
    - Idempotent: calling `shutdown()` multiple times is safe and must not hang or raise.
  - Context manager: `__enter__` returns `self`; `__exit__` calls `shutdown(wait=True)`.
- **Exact Boundaries & Edge Cases**
  - `workers_max <= 0` in `ThreadPool` raises `ValueError`.
  - `queue_size_max is not None and queue_size_max <= 0` raises `ValueError`.
  - `timeout_ms is not None and timeout_ms < 0` in `TaskFuture.get_result` raises `ValueError`.
  - `timeout_ms == 0` in `get_result` checks immediately without blocking and raises `FutureTimeoutError` if not done.
  - Returning `None` from a submitted function is a valid result (do not confuse `result is None` with "not done").
  - Submitting a task that raises an exception (e.g., `KeyError`) on a 1-worker pool must NOT kill that sole worker; the next submitted task must still run and succeed.
  - Race between `submit()` and `shutdown()`: closing the pool while a producer is blocked waiting on a full bounded queue must wake that producer and raise `PoolShutdownError`, and a `submit()` that succeeds before `shutdown()` must never be lost before workers exit.
  - Calling `shutdown(wait=False)` followed later by `shutdown(wait=True)` should still join any remaining worker threads cleanly.
- **API, Return Values & Error Contracts**
  - `PoolShutdownError(Exception)`: raised by `submit()` after shutdown begins.
  - `FutureTimeoutError(Exception)`: raised by `TaskFuture.get_result()` on timeout.
  - `TaskFuture(Generic[T])`:
    - `is_done() -> bool`
    - `get_result(timeout_ms: int | None = None) -> T`: raises `ValueError` if `timeout_ms < 0`, `FutureTimeoutError` on timeout, or re-raises task exception.
  - `ThreadPool(workers_max: int, queue_size_max: int | None = None)`: raises `ValueError` on non-positive sizes.
  - `submit(fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> TaskFuture[T]`: raises `PoolShutdownError` if shut down.
  - `shutdown(wait: bool = True) -> None`: idempotent.
  - `__enter__() -> ThreadPool` and `__exit__(...) -> None`.
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency (Python `threading`) is IN SCOPE and core to the problem.
  - Timeouts use real monotonic wall-clock time in integer milliseconds (`timeout_ms`).
  - Purely in-memory; no persistence.
- **Scale & Non-Functional Targets**
  - Avoid spinning/polling loops in workers or `TaskFuture.get_result()`.
  - Clean thread termination on `shutdown(wait=True)` so no orphaned worker threads leak.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Internal queue synchronization vs. poison pills:** Ask how workers know when to exit after draining all submitted tasks: checking a shared `_shutdown` flag plus a condition variable when the queue becomes empty vs. enqueuing `workers_max` sentinel poison pills (and what subtle deadlock poison pills risk when `queue_size_max` is full).
- **TaskFuture synchronization primitive:** Ask whether `TaskFuture` is cleaner with a `threading.Event` vs. a `threading.Condition` (and whether multiple threads calling `get_result()` on the same future all wake cleanly).
- **Atomic check-and-enqueue on `submit()` vs. `shutdown()`:** Ask how they prevent a race where `submit()` sees `_shutdown == False`, then `shutdown()` runs and wakes workers, and then `submit()` enqueues a task nobody will ever run.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Future cancellation & fast shutdown):** "Add `TaskFuture.cancel() -> bool` (succeeding only if the task has not started running yet) and `shutdown(wait=True, cancel_pending=False)` to drop queued tasks without running them. How do you avoid races between a worker starting a task and a caller cancelling it at the same instant?"
- **Wrench 2 (Dynamic autoscaling pool):** "Instead of always keeping `workers_max` threads alive, scale dynamically between `workers_min` and `workers_max`, spawning workers when tasks queue up and letting idle threads above `workers_min` exit after `idle_timeout_ms`. What races appear around spawning and exiting workers during shutdown?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens with `queue_size_max=4` and `workers_max=2` if the main thread submits 10 tasks and immediately calls `shutdown(wait=True)`. If you used poison pills on a bounded queue, could `shutdown()` deadlock or could a worker exit before all 10 tasks finish?"
- **Level 2 (Constraint/Property):** "Protect the pending queue and `_is_shutdown` flag under the same lock so `submit()` and `shutdown()` never race, and make sure workers only exit when BOTH `_is_shutdown` is True AND the pending queue is empty."
- **Level 3 (Conceptual Pivot):** "Give `TaskFuture` a `threading.Event` plus `_result` and `_exception` fields set by private `_set_result` / `_set_exception` methods before `event.set()`. In `ThreadPool`, guard a `deque` and `_shutdown` boolean with a `Lock` and two `Condition`s (`_not_empty`, `_not_full`) so `shutdown()` sets `_shutdown = True`, calls `notify_all()` on both conditions, and joins all worker threads when `wait=True`."
- **Level 4 (Direct Rescue):** "In `_worker_loop`: under `_lock`, wait on `_not_empty` while `not _queue and not _shutdown`; if `not _queue and _shutdown`, break; else popleft `(fn, args, kwargs, future)` and `_not_full.notify()`. Outside `_lock`, run `fn(*args, **kwargs)` inside `try/except Exception as exc`, calling `future._set_result(res)` or `future._set_exception(exc)`. In `TaskFuture.get_result`, wait on `_done_event.wait(timeout)` (converting ms to seconds), raise `FutureTimeoutError` if not set, re-raise `_exception` if present, else return `_result`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Shutdown drain vs. reject semantics:** "When `shutdown(wait=True)` is called, should new `submit()` calls immediately raise `PoolShutdownError` while all already-submitted tasks finish executing?" (Default: yes, and `shutdown()` must be idempotent.)
- **Worker fault isolation:** "If a task raises an exception, should the worker capture it into the `TaskFuture` and stay alive for subsequent tasks, re-raising the original exception on `future.get_result()`?" (Default: yes.)
- **Bounded queue backpressure:** "When `queue_size_max` is set and the pending queue is full, should `submit()` block until space opens (or raise `PoolShutdownError` if shutdown starts)?" (Default: yes.)
- **Future timeout and `None` return values:** "Should `get_result(timeout_ms)` raise `FutureTimeoutError` without cancelling the running task, raise `ValueError` on negative `timeout_ms`, and treat `None` as a valid return value?" (Default: yes.)
- **Cancellation and autoscaling scope:** "Are `TaskFuture.cancel()` and dynamic worker autoscaling out of scope for the baseline?" (Default: yes; fixed `workers_max` pool with context manager support.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
PoolShutdownError (Exception)
FutureTimeoutError (Exception)

TaskFuture[T]
  - _done_event: threading.Event
  - _result: T | None
  - _exception: Exception | None
  --------------------------------
  + is_done() -> bool
  + get_result(timeout_ms=None) -> T
  ~ _set_result(value) -> None
  ~ _set_exception(exc) -> None

ThreadPool
  - _queue_size_max: int | None
  - _queue: deque[tuple[Callable[..., Any], tuple[Any, ...], dict[str, Any], TaskFuture[Any]]]
  - _shutdown: bool
  - _lock: threading.Lock
  - _not_empty: threading.Condition
  - _not_full: threading.Condition
  - _workers: list[threading.Thread]
  --------------------------------
  + submit(fn, *args, **kwargs) -> TaskFuture[T]
  + shutdown(wait=True) -> None
  + __enter__() -> ThreadPool
  + __exit__(exc_type, exc_val, exc_tb) -> None
  - _worker_loop() -> None
      |
      +--> creates & completes --> TaskFuture[T]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Guarding `_queue` and `_shutdown` under one lock with `_not_empty` / `_not_full` avoids the bounded-queue poison-pill deadlock while keeping `ThreadPool` + `TaskFuture` together in ~85 clean lines.
- Using `threading.Event` inside `TaskFuture` allows arbitrary threads to call `get_result()` repeatedly and cleanly distinguishes a valid `None` return value from incomplete state.
- Skip work-stealing deques, priority queues, future callbacks, and dynamic autoscaling until follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** Shared FIFO `_queue: deque` guarded by `_lock` with `_not_empty` and `_not_full` conditions; fixed list `_workers` of `workers_max` threads; each `TaskFuture` owns a `threading.Event` set only AFTER writing `_result` or `_exception`.
- **Invariants:** Checking `_shutdown` and appending to `_queue` happen atomically under `_lock` so no submitted task is ever orphaned after workers exit; a worker exits only when `_shutdown and not _queue`; `fn(*args, **kwargs)` always runs outside `_lock`; `shutdown()` is idempotent and joins workers whenever `wait=True`.
- **Thread safety:** Fully thread-safe across concurrent `submit()`, `shutdown()`, worker threads, and `TaskFuture.get_result()` callers.
- **Complexity:** `submit` and worker dequeue are O(1) (excluding backpressure wait); `TaskFuture.is_done` and `get_result` are O(1); `shutdown(wait=True)` is O(workers + draining tasks); space is O(queued tasks + workers_max).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import deque
from collections.abc import Callable
import threading
from types import TracebackType
from typing import Any, Generic, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


class PoolShutdownError(Exception):
    pass


class FutureTimeoutError(Exception):
    pass


class TaskFuture(Generic[T]):
    def __init__(self) -> None:
        self._done = threading.Event()
        self._result: T | None = None
        self._exception: Exception | None = None

    def _set_result(self, value: T) -> None:
        self._result = value
        self._done.set()

    def _set_exception(self, exc: Exception) -> None:
        self._exception = exc
        self._done.set()

    def is_done(self) -> bool:
        return self._done.is_set()

    def get_result(self, timeout_ms: int | None = None) -> T:
        if timeout_ms is not None and timeout_ms < 0:
            raise ValueError("timeout_ms must be non-negative")
        timeout = None if timeout_ms is None else timeout_ms / 1000.0
        if not self._done.wait(timeout=timeout):
            raise FutureTimeoutError("future timed out")
        if self._exception is not None:
            raise self._exception
        return self._result  # type: ignore[return-value]


class ThreadPool:
    def __init__(self, workers_max: int, queue_size_max: int | None = None) -> None:
        if workers_max <= 0 or (queue_size_max is not None and queue_size_max <= 0):
            raise ValueError("workers_max and queue_size_max must be positive")
        self._queue_size_max = queue_size_max
        self._queue: deque[tuple[Callable[..., Any], tuple[Any, ...], dict[str, Any], TaskFuture[Any]]] = deque()
        self._shutdown = False
        self._lock = threading.Lock()
        self._not_empty = threading.Condition(self._lock)
        self._not_full = threading.Condition(self._lock)
        self._workers = [threading.Thread(target=self._worker_loop) for _ in range(workers_max)]
        for worker in self._workers:
            worker.start()

    def _worker_loop(self) -> None:
        while True:
            with self._lock:
                while not self._queue and not self._shutdown:
                    self._not_empty.wait()
                if not self._queue and self._shutdown:
                    return
                fn, args, kwargs, future = self._queue.popleft()
                self._not_full.notify()
            try:
                future._set_result(fn(*args, **kwargs))
            except Exception as exc:
                future._set_exception(exc)

    def submit(self, fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> TaskFuture[T]:
        future: TaskFuture[T] = TaskFuture()
        with self._lock:
            while not self._shutdown and self._queue_size_max is not None and len(self._queue) >= self._queue_size_max:
                self._not_full.wait()
            if self._shutdown:
                raise PoolShutdownError("thread pool is shut down")
            self._queue.append((fn, args, kwargs, future))
            self._not_empty.notify()
        return future

    def shutdown(self, wait: bool = True) -> None:
        with self._lock:
            self._shutdown = True
            self._not_empty.notify_all()
            self._not_full.notify_all()
        if wait:
            for worker in self._workers:
                worker.join()

    def __enter__(self) -> ThreadPool:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.shutdown(wait=True)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_thread_pool`.
- **Invalid configuration:** `workers_max <= 0` and `queue_size_max <= 0` raise `ValueError`.
- **True parallel execution with args/kwargs:** Two tasks synchronizing on a 2-thread `threading.Barrier` complete concurrently and return exact results with `is_done() is True`.
- **Exception isolation:** A task raising `KeyError` on a 1-worker pool propagates `KeyError` on `get_result()`, marks `is_done() is True`, and leaves the worker alive for the next task.
- **Future timeouts:** `timeout_ms < 0` raises `ValueError`; timing out raises `FutureTimeoutError` while leaving `is_done() is False`; once signaled, `get_result()` returns the value.
- **Bounded-queue graceful shutdown:** Submitting 10 tasks with `queue_size_max=4` and calling `shutdown(wait=True)` twice drains all 10 results and raises `PoolShutdownError` on subsequent `submit()`.
