"""
Circuit Breaker

Design a resilience Circuit Breaker with Closed, Open, and Half-Open states that
protects a downstream dependency from cascading failures and probes recovery after a
cooldown window.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- When the circuit trips to OPEN at timestamp opened_at_ms, it remains OPEN while
  clock() < opened_at_ms + open_duration_ms, and transitions to HALF_OPEN once
  clock() >= opened_at_ms + open_duration_ms.

Public API:

- CircuitState(Enum): CLOSED = "closed", OPEN = "open", HALF_OPEN = "half_open".
- CircuitOpenError(Exception): raised by call() when the circuit is OPEN.
- CircuitBreaker(failure_threshold: int, open_duration_ms: int,
  half_open_success_threshold: int = 1, clock: Callable[[], int] | None = None):
  raises ValueError if any threshold or duration is <= 0. Starts in CLOSED state.
- get_state() -> CircuitState: returns current state (reflecting automatic transition
  from OPEN to HALF_OPEN once the cooldown has elapsed).
- call(fn: Callable[[], T]) -> T:
  - In OPEN (before cooldown elapses): raises CircuitOpenError without invoking fn.
  - In CLOSED: invokes fn(). On success, resets consecutive failure count to 0 and
    returns the result. On exception, increments consecutive failure count; if count
    reaches failure_threshold, transitions to OPEN recording opened_at_ms = clock();
    always re-raises the original exception unchanged.
  - In HALF_OPEN: invokes fn(). On success, increments consecutive half-open successes;
    once count reaches half_open_success_threshold, transitions to CLOSED with zeroed
    counters and returns the result. On exception, immediately transitions back to OPEN
    recording a fresh opened_at_ms = clock(), and re-raises the original exception.
- reset() -> None: manually transitions to CLOSED and clears all failure/success
  counters.

Follow-up Extensions:

1. Replace consecutive-failure counting with a rolling time-window failure-rate
   threshold plus minimum request volume.
2. Cap concurrent probe calls allowed in HALF_OPEN and make all transitions thread-safe.
3. Accept an ignored_exceptions predicate so caller/validation errors (e.g., 4xx) do
   not trip the breaker.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from typing import TypeVar

T = TypeVar("T")


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    pass


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int,
        open_duration_ms: int,
        half_open_success_threshold: int = 1,
        clock: Callable[[], int] | None = None,
    ) -> None:
        raise NotImplementedError

    def get_state(self) -> CircuitState:
        raise NotImplementedError

    def call(self, fn: Callable[[], T]) -> T:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError
