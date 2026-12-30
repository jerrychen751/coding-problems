"""
Task Queue with Visibility Timeout and Dead-Letter Queue

Design an SQS-style in-memory task queue with at-least-once delivery semantics:
workers lease messages for a visibility timeout, acknowledge or reject them using a
per-lease token, and automatically route messages that exceed attempts_max to a
dead-letter queue (DLQ).

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- A lease granted at time t with visibility_timeout_ms expires once
  clock() >= t + visibility_timeout_ms.

Public API:

- LeasedMessage(message_id: str, lease_token: str, payload: T, attempt: int): frozen
  dataclass returned by lease().
- DeadLetterMessage(message_id: str, payload: T, attempts: int): frozen dataclass
  returned by get_dead_letters().
- VisibilityTaskQueue(attempts_max: int = 3, clock: Callable[[], int] | None = None):
  raises ValueError if attempts_max <= 0.
- enqueue(payload: T) -> str: appends a new message to the ready queue and returns its
  unique message_id.
- lease(visibility_timeout_ms: int) -> LeasedMessage[T] | None: raises ValueError if
  visibility_timeout_ms <= 0. First reclaims any expired in-flight leases: if a
  reclaimed message has attempt >= attempts_max, moves it to the dead-letter queue;
  otherwise returns it to the ready queue. Then leases the next ready message in FIFO
  order, incrementing attempt (starting at 1 on first lease), generating a fresh unique
  lease_token, and setting expiry to clock() + visibility_timeout_ms. Returns None if
  no ready message is available.
- ack(message_id: str, lease_token: str) -> bool: first reclaims expired leases. If
  message_id is currently leased with matching lease_token, permanently removes it and
  returns True; otherwise returns False.
- nack(message_id: str, lease_token: str) -> bool: first reclaims expired leases. If
  message_id is currently leased with matching lease_token, releases it immediately
  (moving it to the dead-letter queue if attempt >= attempts_max, otherwise back to
  the ready queue) and returns True; otherwise returns False.
- get_dead_letters() -> list[DeadLetterMessage[T]]: reclaims expired leases and returns
  dead-lettered messages in dead-lettering order.
- get_ready_count() -> int: reclaims expired leases and returns count of ready items.
- get_in_flight_count() -> int: reclaims expired leases and returns count of leased
  items.

Follow-up Extensions:

1. Add extend_lease(message_id, lease_token, extra_ms) for long-running job heartbeats.
2. Add exponential retry backoff so redelivered messages stay invisible for a cooldown
   before becoming ready again.
3. Make the queue thread-safe for concurrent worker pools.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class LeasedMessage(Generic[T]):
    message_id: str
    lease_token: str
    payload: T
    attempt: int


@dataclass(frozen=True)
class DeadLetterMessage(Generic[T]):
    message_id: str
    payload: T
    attempts: int


class VisibilityTaskQueue(Generic[T]):
    def __init__(
        self,
        attempts_max: int = 3,
        clock: Callable[[], int] | None = None,
    ) -> None:
        raise NotImplementedError

    def enqueue(self, payload: T) -> str:
        raise NotImplementedError

    def lease(self, visibility_timeout_ms: int) -> LeasedMessage[T] | None:
        raise NotImplementedError

    def ack(self, message_id: str, lease_token: str) -> bool:
        raise NotImplementedError

    def nack(self, message_id: str, lease_token: str) -> bool:
        raise NotImplementedError

    def get_dead_letters(self) -> list[DeadLetterMessage[T]]:
        raise NotImplementedError

    def get_ready_count(self) -> int:
        raise NotImplementedError

    def get_in_flight_count(self) -> int:
        raise NotImplementedError
