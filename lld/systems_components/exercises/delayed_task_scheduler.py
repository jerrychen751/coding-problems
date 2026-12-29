"""
Delayed and Priority Task Scheduler

Design an in-memory task scheduler supporting one-shot and fixed-delay recurring tasks,
priority ordering, cancellation, and deterministic polling via an injectable clock.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- A task is due whenever task.run_at_ms <= clock().

Public API:

- ScheduledTask(task_id: str, run_at_ms: int, priority: int, payload: T): frozen
  dataclass returned by poll_due().
- DelayedTaskScheduler(clock: Callable[[], int] | None = None): creates an empty
  scheduler.
- schedule_once(task_id: str, run_at_ms: int, payload: T, priority: int = 0) -> None:
  schedules a one-shot task. Raises ValueError if task_id is empty or currently active.
- schedule_recurring(task_id: str, first_run_at_ms: int, interval_ms: int, payload: T,
  priority: int = 0) -> None: schedules a recurring task. Raises ValueError if task_id
  is empty, currently active, or interval_ms <= 0.
- cancel(task_id: str) -> bool: cancels an active task and returns True, or returns
  False if task_id is not active. A cancelled task_id may be scheduled again later.
- poll_due() -> list[ScheduledTask[T]]: returns all currently due tasks ordered by
  (run_at_ms, priority, insertion_order), where smaller priority integers run first.
  - One-shot tasks are removed once returned (their task_id may then be reused).
  - Each due recurring task is emitted ONCE during this poll_due() call and rescheduled
    for its next run at clock() + interval_ms (fixed delay from poll time).
- get_next_run_at_ms() -> int | None: returns the earliest run_at_ms among currently
  active tasks, or None if no active tasks remain.
- __len__() -> int: returns the number of currently active tasks.

Complexity Targets:

- schedule_once, schedule_recurring: O(log n).
- cancel: O(1) amortized (or O(log n)).
- poll_due: O(k log n) where k is the number of due tasks polled.

Follow-up Extensions:

1. Support fixed-rate recurring mode (previous_run_at_ms + interval_ms) alongside
   fixed-delay mode with a configurable misfire policy.
2. Add a background worker thread that sleeps on a Condition until get_next_run_at_ms().
3. Add jitter bounds on recurring intervals to avoid synchronized thundering herds.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class ScheduledTask(Generic[T]):
    task_id: str
    run_at_ms: int
    priority: int
    payload: T


class DelayedTaskScheduler(Generic[T]):
    def __init__(self, clock: Callable[[], int] | None = None) -> None:
        raise NotImplementedError

    def schedule_once(
        self,
        task_id: str,
        run_at_ms: int,
        payload: T,
        priority: int = 0,
    ) -> None:
        raise NotImplementedError

    def schedule_recurring(
        self,
        task_id: str,
        first_run_at_ms: int,
        interval_ms: int,
        payload: T,
        priority: int = 0,
    ) -> None:
        raise NotImplementedError

    def cancel(self, task_id: str) -> bool:
        raise NotImplementedError

    def poll_due(self) -> list[ScheduledTask[T]]:
        raise NotImplementedError

    def get_next_run_at_ms(self) -> int | None:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError
