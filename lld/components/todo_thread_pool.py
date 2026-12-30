"""
Fixed Thread Pool with Futures

Design a fixed-size worker thread pool that executes submitted callables concurrently,
returns a TaskFuture for each submission, supports optional bounded queue backpressure,
isolates task exceptions, and shuts down gracefully.

Public API:

- PoolShutdownError(Exception): raised by submit() after shutdown() has been called.
- FutureTimeoutError(Exception): raised by TaskFuture.get_result() when timeout_ms
  expires before the task completes.
- TaskFuture(Generic[T]):
  - is_done() -> bool: returns True once the task has finished (with a result or an
    exception), else False.
  - get_result(timeout_ms: int | None = None) -> T: raises ValueError if timeout_ms is
    not None and timeout_ms < 0. Blocks until the task completes or timeout_ms elapses
    (raising FutureTimeoutError). If the task raised an exception, re-raises that
    exception; otherwise returns the task's return value.
- ThreadPool(workers_max: int, queue_size_max: int | None = None):
  - Raises ValueError if workers_max <= 0, or if queue_size_max is not None and
    queue_size_max <= 0.
  - Spawns workers_max worker threads that pull tasks from a shared queue.
- submit(fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> TaskFuture[T]:
  - Raises PoolShutdownError if shutdown() has already been initiated.
  - Enqueues the task (blocking if queue_size_max is set and the pending queue is full)
    and returns its TaskFuture[T].
- shutdown(wait: bool = True) -> None:
  - Prevents new submissions immediately.
  - Allows all already-submitted tasks to finish executing.
  - When wait=True, blocks until all worker threads have exited.
  - Idempotent (safe to call multiple times).
- Supports the context manager protocol (__enter__ / __exit__ calling
  shutdown(wait=True)).

Follow-up Extensions:

1. Support cancel() on a TaskFuture that has not yet started executing.
2. Add shutdown(wait=True, cancel_pending=False) to drop queued tasks on fast shutdown.
3. Support dynamic autoscaling between workers_min and workers_max with idle expiry.
"""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType
from typing import Generic, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


class PoolShutdownError(Exception):
    pass


class FutureTimeoutError(Exception):
    pass


class TaskFuture(Generic[T]):
    def is_done(self) -> bool:
        raise NotImplementedError

    def get_result(self, timeout_ms: int | None = None) -> T:
        raise NotImplementedError


class ThreadPool:
    def __init__(
        self,
        workers_max: int,
        queue_size_max: int | None = None,
    ) -> None:
        raise NotImplementedError

    def submit(
        self,
        fn: Callable[P, T],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> TaskFuture[T]:
        raise NotImplementedError

    def shutdown(self, wait: bool = True) -> None:
        raise NotImplementedError

    def __enter__(self) -> ThreadPool:
        raise NotImplementedError

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        raise NotImplementedError
