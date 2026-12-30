"""
API Idempotency Key Store

Design a Stripe-style API idempotency key store that ensures retried requests with the
same idempotency key execute at most once, rejects mismatched payloads under the same
key, replays stored responses once completed, and expires stale keys after ttl_ms.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- A record created or completed at time t expires at t + ttl_ms (expired when
  clock() >= expires_at_ms).

Public API:

- IdempotencyStatus(Enum): IN_PROGRESS = "in_progress", COMPLETED = "completed".
- IdempotencyConflictError(Exception): raised when an active key is started with a
  different payload_hash than the recorded request.
- StartOutcome(is_new: bool, status: IdempotencyStatus, response: T | None): frozen
  dataclass returned by start_request().
- IdempotencyStore(ttl_ms: int, clock: Callable[[], int] | None = None): raises
  ValueError if ttl_ms <= 0.
- start_request(key: str, payload_hash: str) -> StartOutcome[T]:
  - Raises ValueError if key is empty.
  - If key is absent or expired: claims key as IN_PROGRESS with payload_hash and
    expiration clock() + ttl_ms, returning
    StartOutcome(is_new=True, status=IdempotencyStatus.IN_PROGRESS, response=None).
  - If key is active with a different payload_hash: raises IdempotencyConflictError.
  - If key is active with the same payload_hash and status IN_PROGRESS: returns
    StartOutcome(is_new=False, status=IdempotencyStatus.IN_PROGRESS, response=None).
  - If key is active with the same payload_hash and status COMPLETED: returns
    StartOutcome(is_new=False, status=IdempotencyStatus.COMPLETED, response=stored).
- complete_request(key: str, response: T) -> None: transitions an active IN_PROGRESS
  record to COMPLETED storing response and resetting expiration to clock() + ttl_ms.
  Raises KeyError if key is absent or expired, and ValueError if already COMPLETED.
- fail_request(key: str) -> None: deletes an active IN_PROGRESS record so the client
  may retry cleanly. Raises KeyError if key is absent or expired, and ValueError if
  already COMPLETED.
- purge_expired() -> int: deletes all expired records and returns how many were purged.

Follow-up Extensions:

1. Make start_request thread-safe with an optional wait-for-completion mode for
   concurrent identical retries.
2. Add a shorter separate in_progress_lease_ms so crashed workers do not leave a key
   stuck in IN_PROGRESS for the full completed-response TTL.
3. Persist records to a WAL or backing store.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar

T = TypeVar("T")


class IdempotencyStatus(Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class IdempotencyConflictError(Exception):
    pass


@dataclass(frozen=True)
class StartOutcome(Generic[T]):
    is_new: bool
    status: IdempotencyStatus
    response: T | None


class IdempotencyStore(Generic[T]):
    def __init__(
        self,
        ttl_ms: int,
        clock: Callable[[], int] | None = None,
    ) -> None:
        raise NotImplementedError

    def start_request(self, key: str, payload_hash: str) -> StartOutcome[T]:
        raise NotImplementedError

    def complete_request(self, key: str, response: T) -> None:
        raise NotImplementedError

    def fail_request(self, key: str) -> None:
        raise NotImplementedError

    def purge_expired(self) -> int:
        raise NotImplementedError
