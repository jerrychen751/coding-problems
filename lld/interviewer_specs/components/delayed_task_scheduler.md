# Delayed and Priority Task Scheduler - Interviewer Spec

- **Source:** lld/components/todo_delayed_task_scheduler.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory task scheduler supporting one-shot and fixed-delay recurring tasks, integer priority tie-breaking, FIFO tie-breaking, cancellation, and deterministic polling via an injectable clock.
  - Operations: `schedule_once`, `schedule_recurring`, `cancel`, `poll_due`, `get_next_run_at_ms`, and `__len__`.
  - O(log n) scheduling, O(1) amortized (or O(log n)) cancellation, and O(k log n) polling of k due tasks.
- **Out of scope:**
  - Fixed-rate recurring scheduling with misfire policies, background worker threads sleeping on a condition variable, and interval jitter (save for follow-up wrenches).
  - Persistence, distributed leader election, or executing task payloads inside the scheduler.

## Opening Prompt (Given Upfront)

Design and implement an in-memory delayed and priority task scheduler. Callers should be able to schedule one-shot tasks and recurring tasks with an optional priority, cancel active tasks, inspect when the next task is due, and poll all tasks due at the current time in deterministic order. Clarify time units, ordering ties, recurring behavior, and cancellation rules before designing your API.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Tasks are generic over their payload (`Generic[T]`) and uniquely identified while active by a non-empty string `task_id`.
  - `poll_due()` returns a list of frozen dataclasses `ScheduledTask(task_id: str, run_at_ms: int, priority: int, payload: T)`.
  - Smaller integer `priority` values represent higher priority and run first (default `priority=0`; negative priorities are allowed).
- **Core Business Rules & Limits**
  - A task is due whenever `task.run_at_ms <= clock()`.
  - `poll_due()` returns all currently due tasks ordered by `(run_at_ms, priority, insertion_order)` ascending (earliest timestamp first, then smallest priority integer, then earliest scheduled/rescheduled order).
  - One-shot tasks are removed once returned by `poll_due()`, after which their `task_id` may be scheduled again.
  - Recurring tasks use fixed-delay rescheduling: when due during `poll_due()`, each due recurring task is emitted ONCE during that `poll_due()` call (with the `run_at_ms` that became due) and immediately rescheduled for its next run at `clock() + interval_ms` (fixed delay from the poll time, not from `previous_run_at_ms`).
  - `cancel(task_id)` cancels an active task (one-shot or recurring) and returns `True`; returns `False` if `task_id` is not active. A cancelled `task_id` may be reused immediately in a new schedule call.
  - `get_next_run_at_ms()` returns the earliest `run_at_ms` among currently active (uncancelled) tasks, or `None` if no active tasks exist.
  - `__len__()` returns the exact count of currently active tasks.
- **Exact Boundaries & Edge Cases**
  - Due boundary is inclusive: a task with `run_at_ms == 170` is NOT due at `clock() == 169` and IS due at `clock() == 170`.
  - Empty `task_id` (`""`) or a `task_id` that is already active raises `ValueError` in both `schedule_once` and `schedule_recurring`.
  - `interval_ms <= 0` in `schedule_recurring` raises `ValueError`.
  - Polling a recurring task late (e.g., `first_run_at_ms=100`, `interval_ms=50`, polled at `clock()=120`) emits it once with `run_at_ms=100` and schedules the next run at `120 + 50 = 170` (it must NOT loop infinitely or emit multiple catch-up runs in one `poll_due()` call).
  - Cancelling the earliest task must immediately update `get_next_run_at_ms()` to the next earliest active task (or `None`) and decrement `__len__()`.
  - Reusing a cancelled or completed `task_id` must not accidentally get cancelled or overshadowed by stale records from the earlier task with the same ID.
  - Scheduling a task with `run_at_ms <= clock()` (already due immediately) is allowed; it will be returned on the next `poll_due()`.
- **API, Return Values & Error Contracts**
  - `ScheduledTask(task_id: str, run_at_ms: int, priority: int, payload: T)` (frozen generic dataclass).
  - `DelayedTaskScheduler(clock: Callable[[], int] | None = None)`.
  - `schedule_once(task_id: str, run_at_ms: int, payload: T, priority: int = 0) -> None`: raises `ValueError` on empty or active `task_id`.
  - `schedule_recurring(task_id: str, first_run_at_ms: int, interval_ms: int, payload: T, priority: int = 0) -> None`: raises `ValueError` on empty/active `task_id` or `interval_ms <= 0`.
  - `cancel(task_id: str) -> bool`: returns `True` if active and cancelled, `False` otherwise.
  - `poll_due() -> list[ScheduledTask[T]]`: returns ordered list of due tasks.
  - `get_next_run_at_ms() -> int | None`: returns earliest active `run_at_ms` or `None`.
  - `__len__() -> int`: returns count of active tasks.
- **Time, Persistence & Concurrency Scope**
  - Optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds; default `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; polling-driven (no background threads).
  - Single-threaded baseline; background dispatch thread is a follow-up.
- **Scale & Non-Functional Targets**
  - `schedule_once`, `schedule_recurring`: O(log n) time.
  - `cancel`: O(1) amortized (or O(log n)).
  - `poll_due`: O(k log n) where k is the number of due tasks polled.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Cancellation mechanics in an ordered schedule:** If asked whether to use lazy deletion (version tokens / tombstones skipped on peek/pop) vs. an indexed removable heap, bounce back: ask how lazy deletion affects `get_next_run_at_ms()`, `__len__()`, and memory if a caller schedules and cancels many tasks without calling `poll_due()`.
- **Rescheduling recurring tasks inside `poll_due()`:** Ask whether to push rescheduled recurring tasks back immediately during the pop loop (and why that stays safe given `interval_ms > 0` and fixed-delay `now + interval_ms > now`) vs. buffering and re-inserting after draining due tasks.
- **Task ID reuse safety:** Ask how they ensure cancelling `"t1"` and immediately scheduling a brand-new `"t1"` never mixes up old and new scheduled entries.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Fixed-rate scheduling & misfire policies):** "Some cron-like jobs need fixed-rate scheduling (`previous_run_at_ms + interval_ms`) instead of fixed-delay so they do not drift. If the process pauses for 10 intervals, how do you prevent a catch-up storm using configurable misfire policies (skip-missed vs. run-once-and-realign vs. catch-up), plus optional jitter to avoid thundering herds?"
- **Wrench 2 (Background worker thread):** "Add a background worker thread that wakes up right at `get_next_run_at_ms()` instead of busy-polling. What happens when a new task is scheduled earlier than the current sleep deadline, or when the scheduler shuts down?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens when you schedule `first` at t=50 and `second` at t=150, cancel `first`, then immediately schedule a new `first` at t=200 and call `get_next_run_at_ms()`."
- **Level 2 (Constraint/Property):** "To hit O(log n) scheduling and O(k log n) polling while supporting O(1) amortized `cancel`, you need both fast lookup by `task_id` and ordering by `(run_at_ms, priority, insertion_seq)`, while discarding stale cancelled entries before inspecting the earliest task."
- **Level 3 (Conceptual Pivot):** "Assign every scheduled task instance a unique monotonic sequence number stored in an active-tasks map; when cancelling, remove it from the active map (leaving any queued entry stale) and skip stale entries at the front whenever peeking `get_next_run_at_ms()` or popping in `poll_due()`."
- **Level 4 (Direct Rescue):** "Maintain a min-heap of `(run_at_ms, priority, seq, task_id)` and `active: dict[str, _Entry]` holding the active `seq` and metadata. A helper `_discard_stale()` pops heap tops whose `(task_id, seq)` no longer matches `active`. `get_next_run_at_ms()` calls `_discard_stale()` and returns `heap[0][0]`; `poll_due()` pops while `heap[0][0] <= now`, removes one-shot entries from `active`, and pushes recurring entries back with `next_run = now + interval_ms` and a fresh `seq`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Due boundary and deterministic ordering:** "Is a task due at `run_at_ms <= clock()`, and should `poll_due()` sort ties by `(run_at_ms, priority, insertion_order)` where smaller integer priority runs first?" (Default: yes.)
- **Recurring task rescheduling policy:** "When a recurring task is polled late (e.g., due at 100, polled at 120 with interval 50), does it fire once and reschedule at `clock() + interval_ms` (fixed delay) rather than firing multiple catch-up runs?" (Default: yes, fixed delay from poll time, emitted once per `poll_due()`.)
- **Task ID uniqueness and reuse:** "Must active `task_id`s be unique (raising `ValueError` on duplicate or empty ID), and can a cancelled or completed one-shot `task_id` be scheduled again immediately?" (Default: yes.)
- **Cancellation visibility:** "Must `cancel(task_id)` immediately update `__len__()` and `get_next_run_at_ms()`, returning `True` if active and `False` otherwise?" (Default: yes.)
- **Execution model and concurrency:** "Is the scheduler purely polling-driven and single-threaded with an injectable millisecond clock?" (Default: yes; background worker threads and fixed-rate misfire policies are follow-ups.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ScheduledTask[T] (frozen dataclass)
  - task_id: str
  - run_at_ms: int
  - priority: int
  - payload: T

_TaskEntry[T] (internal mutable record)
  - seq: int
  - run_at_ms: int
  - priority: int
  - payload: T
  - interval_ms: int | None

DelayedTaskScheduler[T]
  - _clock: Callable[[], int]
  - _active: dict[str, _TaskEntry[T]]
  - _heap: list[tuple[int, int, int, str]]   ((run_at_ms, priority, seq, task_id))
  - _seq: int
  --------------------------------
  + schedule_once(task_id, run_at_ms, payload, priority=0) -> None
  + schedule_recurring(task_id, first_run_at_ms, interval_ms, payload, priority=0) -> None
  + cancel(task_id) -> bool
  + poll_due() -> list[ScheduledTask[T]]
  + get_next_run_at_ms() -> int | None
  + __len__() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A standard `heapq` min-heap paired with an `_active` map and monotonic sequence tokens (`seq`) achieves O(1) `cancel`, O(log n) schedule, and O(k log n) `poll_due` in ~60 lines without implementing an indexed binary heap.
- Using `seq` to validate heap pops cleanly solves immediate `task_id` reuse after `cancel()` or completion, because any stale heap entry carries an older `seq`.
- Skip background daemon dispatchers, cron parsers, and `TaskStrategy` class hierarchies for the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_active: dict[str, _TaskEntry[T]]` stores live tasks and their current `seq`; `_heap: list[tuple[int, int, int, str]]` orders tuples by `(run_at_ms, priority, seq, task_id)`.
- **Invariants:** A heap item `(run_at, prio, seq, tid)` is live iff `tid in _active and _active[tid].seq == seq`; `_discard_stale()` always runs before inspecting `_heap[0]`; recurring tasks have `interval_ms >= 1`, so rescheduling at `now + interval_ms > now` can never re-trigger within the same `poll_due()` call; `len(_active)` is always exact.
- **Thread safety:** Single-threaded baseline; adding a background runner thread uses a `threading.Condition` notified whenever a newly scheduled task becomes earlier than the previous heap top.
- **Complexity:** `schedule_once` and `schedule_recurring` are O(log n); `cancel` and `__len__` are O(1); `poll_due` is O(k log n) amortized over popped due and stale entries; space is O(active + unpopped cancelled entries).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import heapq
import time
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class ScheduledTask(Generic[T]):
    task_id: str
    run_at_ms: int
    priority: int
    payload: T


@dataclass
class _TaskEntry(Generic[T]):
    seq: int
    run_at_ms: int
    priority: int
    payload: T
    interval_ms: int | None


class DelayedTaskScheduler(Generic[T]):
    def __init__(self, clock: Callable[[], int] | None = None) -> None:
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._active: dict[str, _TaskEntry[T]] = {}
        self._heap: list[tuple[int, int, int, str]] = []
        self._seq = 0

    def _schedule(
        self,
        task_id: str,
        run_at_ms: int,
        payload: T,
        priority: int,
        interval_ms: int | None,
    ) -> None:
        if not task_id or task_id in self._active:
            raise ValueError("task_id must be non-empty and not currently active")
        self._seq += 1
        entry = _TaskEntry(self._seq, run_at_ms, priority, payload, interval_ms)
        self._active[task_id] = entry
        heapq.heappush(self._heap, (run_at_ms, priority, self._seq, task_id))

    def schedule_once(
        self, task_id: str, run_at_ms: int, payload: T, priority: int = 0
    ) -> None:
        self._schedule(task_id, run_at_ms, payload, priority, None)

    def schedule_recurring(
        self,
        task_id: str,
        first_run_at_ms: int,
        interval_ms: int,
        payload: T,
        priority: int = 0,
    ) -> None:
        if interval_ms <= 0:
            raise ValueError("interval_ms must be positive")
        self._schedule(task_id, first_run_at_ms, payload, priority, interval_ms)

    def cancel(self, task_id: str) -> bool:
        return self._active.pop(task_id, None) is not None

    def _discard_stale(self) -> None:
        while self._heap:
            _, _, seq, task_id = self._heap[0]
            entry = self._active.get(task_id)
            if entry is not None and entry.seq == seq:
                break
            heapq.heappop(self._heap)

    def poll_due(self) -> list[ScheduledTask[T]]:
        now = self._clock()
        due: list[ScheduledTask[T]] = []
        while True:
            self._discard_stale()
            if not self._heap or self._heap[0][0] > now:
                break
            run_at, prio, _, task_id = heapq.heappop(self._heap)
            entry = self._active[task_id]
            due.append(ScheduledTask(task_id, run_at, prio, entry.payload))
            if entry.interval_ms is None:
                del self._active[task_id]
            else:
                self._seq += 1
                next_run = now + entry.interval_ms
                entry.seq = self._seq
                entry.run_at_ms = next_run
                heapq.heappush(self._heap, (next_run, prio, self._seq, task_id))
        return due

    def get_next_run_at_ms(self) -> int | None:
        self._discard_stale()
        return None if not self._heap else self._heap[0][0]

    def __len__(self) -> int:
        return len(self._active)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_delayed_task_scheduler`.
- **Validation and empty state:** Empty `task_id`, duplicate active `task_id`, and `interval_ms <= 0` raise `ValueError`; empty scheduler returns `len == 0`, `None`, and `[]`.
- **Ordering by `(run_at_ms, priority, FIFO)`:** Earlier timestamps run first regardless of priority; equal timestamps sort by ascending integer priority, then insertion order.
- **Cancellation and ID reuse:** Cancelling the earliest task updates `len` and `get_next_run_at_ms` immediately; re-scheduling the cancelled `task_id` at a later time is not shadowed by stale heap entries.
- **Fixed-delay recurring task:** A task due at `100` with `interval_ms=50` polled late at `120` emits once with `run_at_ms=100` and reschedules at `170` (not `150` and not twice).
- **One-shot ID reuse and recurring cancellation:** Completed one-shot IDs can be re-scheduled; cancelling a recurring task removes it completely.
