"""
Thread-Safe Bounded Blocking Queue

Design a fixed-capacity, thread-safe FIFO blocking queue supporting blocking puts and
gets with optional millisecond timeouts and graceful shutdown via close().

Public API:

- QueueClosedError(Exception): raised when putting into a closed queue, or when
  getting from a closed and empty queue.
- QueueTimeoutError(Exception): raised when put() or get() exceeds timeout_ms.
- BoundedBlockingQueue(capacity: int): creates an empty bounded queue. Raises
  ValueError if capacity <= 0.
- put(item: T, timeout_ms: int | None = None) -> None:
  - Raises ValueError if timeout_ms is not None and timeout_ms < 0.
  - Blocks while the queue is full and open until space becomes available, the queue
    is closed, or timeout_ms elapses.
  - Raises QueueClosedError if the queue is already closed or becomes closed while
    waiting.
  - Raises QueueTimeoutError if timeout_ms elapses before space opens.
- get(timeout_ms: int | None = None) -> T:
  - Raises ValueError if timeout_ms is not None and timeout_ms < 0.
  - Returns the oldest item in FIFO order.
  - If the queue is closed but still holds buffered items, continues draining them in
    FIFO order until empty.
  - Blocks while the queue is empty and open until an item arrives, the queue is
    closed, or timeout_ms elapses.
  - Raises QueueClosedError if the queue is empty and closed (including if closed
    while waiting).
  - Raises QueueTimeoutError if timeout_ms elapses before an item arrives.
- close() -> None: marks the queue closed (idempotent) and wakes all blocked
  producers and consumers.
- is_closed() -> bool: returns True if close() has been called, else False.
- __len__() -> int: returns the current number of buffered items (thread-safe).

Follow-up Extensions:

1. Use separate not_full and not_empty condition variables sharing one lock to avoid
   unnecessary wakeups.
2. Add batch put_many() and get_many(count_max) operations.
3. Add try_put() / try_get() non-blocking variants and queue wait-time metrics.
"""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class QueueClosedError(Exception):
    pass


class QueueTimeoutError(Exception):
    pass


class BoundedBlockingQueue(Generic[T]):
    def __init__(self, capacity: int) -> None:
        raise NotImplementedError

    def put(self, item: T, timeout_ms: int | None = None) -> None:
        raise NotImplementedError

    def get(self, timeout_ms: int | None = None) -> T:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError

    def is_closed(self) -> bool:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError
