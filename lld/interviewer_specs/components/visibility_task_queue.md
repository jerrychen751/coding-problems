# Visibility Timeout Task Queue with Dead-Letter Queue - Interviewer Spec

- **Source:** lld/components/todo_visibility_task_queue.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - SQS-style in-memory task queue with at-least-once delivery: workers lease messages for a visibility timeout, acknowledge (`ack`) or reject (`nack`) with a per-lease token, and automatically move messages exceeding `attempts_max` to a dead-letter queue (DLQ).
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `enqueue`, `lease`, `ack`, `nack`, `get_dead_letters`, `get_ready_count`, and `get_in_flight_count`.
- **Out of scope:**
  - Lease heartbeats (`extend_lease`), exponential retry backoff delays, and multi-threaded synchronization (save for follow-up wrenches).
  - Persistence, batch APIs, or network protocols.

## Opening Prompt (Given Upfront)

Design and implement an SQS-style in-memory task queue with visibility timeouts and a dead-letter queue (DLQ). Producers enqueue payloads, workers lease messages for a visibility window, and workers acknowledge or reject a message using a lease token. Messages whose lease expires or that get rejected should be redelivered until they hit a maximum attempt limit, at which point they move to the DLQ. Clarify lease token rules, timing boundaries, ordering, and state counts before designing your API.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The queue is generic over payload type (`Generic[T]`).
  - `enqueue(payload)` assigns a unique string `message_id`.
  - `lease(visibility_timeout_ms)` returns a frozen dataclass `LeasedMessage(message_id: str, lease_token: str, payload: T, attempt: int)` (or `None` if no ready message exists).
  - `get_dead_letters()` returns a list of frozen dataclasses `DeadLetterMessage(message_id: str, payload: T, attempts: int)` in the order messages were dead-lettered.
  - Each message is in exactly one state at a time: ready, in-flight (leased), acked (removed), or dead-lettered.
- **Core Business Rules & Limits**
  - `lease(visibility_timeout_ms)` first reclaims any expired in-flight leases:
    - If a reclaimed message has `attempt >= attempts_max`, move it to the DLQ.
    - Otherwise return it to the ready queue.
  - After reclaiming, `lease` pops the next ready message in FIFO order, increments its `attempt` counter (starting at `1` on first lease), generates a fresh unique `lease_token` (distinct from any prior lease of the same message), sets its expiry to `clock() + visibility_timeout_ms`, marks it in-flight, and returns `LeasedMessage`. Returns `None` if no ready message exists.
  - `ack(message_id, lease_token)` first reclaims expired leases. If `message_id` is currently in-flight with the exact matching `lease_token`, permanently removes the message and returns `True`; otherwise returns `False`.
  - `nack(message_id, lease_token)` first reclaims expired leases. If `message_id` is currently in-flight with the exact matching `lease_token`, releases it immediately (moving it to the DLQ if `attempt >= attempts_max`, otherwise returning it to the ready queue) and returns `True`; otherwise returns `False`.
  - `get_dead_letters()`, `get_ready_count()`, and `get_in_flight_count()` all reclaim expired leases before returning their results so counts and DLQ contents always reflect the current `clock()`.
- **Exact Boundaries & Edge Cases**
  - Lease expiry boundary is half-open: a lease granted at time `t` with `visibility_timeout_ms` is still active at `t + visibility_timeout_ms - 1` and expires once `clock() >= t + visibility_timeout_ms`.
  - `attempts_max <= 0` in the constructor raises `ValueError`.
  - `visibility_timeout_ms <= 0` in `lease` raises `ValueError`.
  - Stale lease fencing: if lease 1 expires (whether the message is now ready, re-leased under lease 2, or in the DLQ), calling `ack` or `nack` with lease 1's token MUST return `False` and NOT affect lease 2 or the message's current state.
  - Double `ack`, double `nack`, wrong `lease_token`, or unknown `message_id` all return `False` (never raise).
  - Exact DLQ threshold: with `attempts_max = 2`, attempt 1 expires or is nacked -> requeued; attempt 2 expires or is nacked -> moved to DLQ with `attempts=2` (not leased a 3rd time).
  - `attempts_max = 1`: failing/expiring on the very first lease moves the message directly to the DLQ with `attempts=1`.
- **API, Return Values & Error Contracts**
  - `LeasedMessage(message_id: str, lease_token: str, payload: T, attempt: int)` (frozen generic dataclass).
  - `DeadLetterMessage(message_id: str, payload: T, attempts: int)` (frozen generic dataclass).
  - `VisibilityTaskQueue(attempts_max: int = 3, clock: Callable[[], int] | None = None)`: raises `ValueError` if `attempts_max <= 0`.
  - `enqueue(payload: T) -> str`: returns unique `message_id`.
  - `lease(visibility_timeout_ms: int) -> LeasedMessage[T] | None`: raises `ValueError` if `visibility_timeout_ms <= 0`; returns `LeasedMessage` or `None`.
  - `ack(message_id: str, lease_token: str) -> bool`.
  - `nack(message_id: str, lease_token: str) -> bool`.
  - `get_dead_letters() -> list[DeadLetterMessage[T]]`.
  - `get_ready_count() -> int`.
  - `get_in_flight_count() -> int`.
- **Time, Persistence & Concurrency Scope**
  - Optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds; default `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; lazy lease reclamation on method calls (no background threads required).
  - Single-threaded baseline; concurrency is a follow-up.
- **Scale & Non-Functional Targets**
  - `enqueue`, `ack`, and `nack` should be O(1) (excluding reclaiming due leases); lease reclamation should avoid scanning all non-expired in-flight leases when the in-flight set is large.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Tracking in-flight expiry order:** If asked whether to scan all in-flight leases on every call vs. track expiry timestamps in an ordered priority structure (e.g., min-heap with stale-token skipping), bounce back: ask how each scales when 10,000 messages are in-flight and only 2 have expired.
- **Requeue position on nack/expiry:** Ask whether reclaimed/nacked messages should go to the back of the ready queue (standard FIFO) or front, and what starvation risk front-requeueing creates for poison messages.
- **Token and ID generation:** Ask whether deterministic counter-based IDs vs. UUIDs are cleaner for uniqueness and debugging, and why a per-lease token is essential even when `message_id` is unique.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Long-running job heartbeats & retry backoff):** "A legitimate video-encoding job needs 5 minutes while the default visibility timeout is 30 seconds, and flaky jobs need exponential backoff before becoming visible again. How do you add `extend_lease(message_id, lease_token, extra_ms)` and delayed redelivery backoff without breaking stale-token fencing?"
- **Wrench 2 (Concurrent worker pools):** "20 worker threads call `lease`, `ack`, and `nack` simultaneously. Where are the race conditions between reclaiming expired leases and a slow worker calling `ack` right at the expiry boundary, and how do you lock cleanly?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens with `attempts_max = 2` when lease 1 expires at t=500, worker 2 gets lease 2 at t=500, and then slow worker 1 calls `ack(msg_id, lease1.lease_token)` at t=510. What must happen to worker 2's active lease?"
- **Level 2 (Constraint/Property):** "Every read and state-changing method (`lease`, `ack`, `nack`, `get_dead_letters`, `get_ready_count`, `get_in_flight_count`) must reclaim expired leases first, and `ack`/`nack` must succeed only if the message is still in-flight under that exact `lease_token`."
- **Level 3 (Conceptual Pivot):** "Separate messages across three buckets: a FIFO ready queue, an in-flight map keyed by `message_id` holding `(message, lease_token, expires_at_ms)`, and a DLQ list, plus an expiration order index so reclaiming expired leases only inspects entries with `expires_at_ms <= now`."
- **Level 4 (Direct Rescue):** "Use `ready: deque[_Msg]`, `in_flight: dict[str, tuple[_Msg, str, int]]`, `expiry_heap: list[tuple[int, str, str]]` of `(expires_at_ms, message_id, lease_token)`, and `dlq: list[DeadLetterMessage[T]]`. A `_reclaim()` helper pops heap entries with `expires_at <= now`, verifies the `message_id` is still in `in_flight` with the same `lease_token`, pops it from `in_flight`, and routes it to `dlq` if `msg.attempts >= attempts_max` else appends to `ready`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Lease expiry boundary and lazy reclamation:** "Does a lease expire at `clock() >= t + visibility_timeout_ms`, and should every operation (`lease`, `ack`, `nack`, counts, DLQ) reclaim expired leases before acting?" (Default: yes, half-open visibility window with lazy reclamation on every method.)
- **Stale lease fencing:** "If worker 1's lease expires and worker 2 leases the same message, must `ack`/`nack` using worker 1's old `lease_token` return `False` without touching worker 2's lease?" (Default: yes, fresh unique `lease_token` per lease; stale tokens always return `False`.)
- **DLQ attempt threshold:** "With `attempts_max = 2`, does a message move to the DLQ after its 2nd attempt expires or is nacked (never leased a 3rd time)?" (Default: yes; `attempt >= attempts_max` routes to DLQ on expiry or `nack`.)
- **Ready ordering and DLQ ordering:** "Should ready messages be leased in FIFO order (with reclaimed/nacked messages appended to the ready queue) and dead letters returned in dead-lettering order?" (Default: yes.)
- **Validation and concurrency scope:** "Should `attempts_max <= 0` or `visibility_timeout_ms <= 0` raise `ValueError`, while unknown IDs/tokens in `ack`/`nack` return `False` in a single-threaded baseline?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
LeasedMessage[T] (frozen dataclass)
  - message_id: str
  - lease_token: str
  - payload: T
  - attempt: int

DeadLetterMessage[T] (frozen dataclass)
  - message_id: str
  - payload: T
  - attempts: int

_Item[T] (internal mutable record)
  - message_id: str
  - payload: T
  - attempts: int

VisibilityTaskQueue[T]
  - _attempts_max: int
  - _clock: Callable[[], int]
  - _ready: deque[_Item[T]]
  - _in_flight: dict[str, tuple[_Item[T], str, int]]   (msg_id -> (item, token, exp_ms))
  - _expiry_heap: list[tuple[int, str, str]]           ((exp_ms, msg_id, token))
  - _dlq: list[DeadLetterMessage[T]]
  --------------------------------
  + enqueue(payload) -> str
  + lease(visibility_timeout_ms) -> LeasedMessage[T] | None
  + ack(message_id, lease_token) -> bool
  + nack(message_id, lease_token) -> bool
  + get_dead_letters() -> list[DeadLetterMessage[T]]
  + get_ready_count() -> int
  + get_in_flight_count() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Splitting message lifecycle cleanly into `_ready` (`deque`), `_in_flight` (`dict`), `_expiry_heap` (`heapq`), and `_dlq` (`list`) guarantees every message sits in exactly one state and avoids O(in-flight) scans on every call.
- Monotonic counter IDs (`msg-1`, `lease-1`) are deterministic, fast, and guarantee fresh tokens on every re-lease without UUID entropy overhead.
- Skip background reaper threads, exponential backoff timers, and persistence plugins until the follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_ready: deque[_Item[T]]` for FIFO dispatch; `_in_flight: dict[str, tuple[_Item[T], str, int]]` for O(1) fenced `ack`/`nack`; `_expiry_heap: list[tuple[int, str, str]]` for O(log m) expiry reclamation; `_dlq: list[DeadLetterMessage[T]]` for dead-letter order.
- **Invariants:** Every heap tuple `(exp, msg_id, token)` is live iff `msg_id in _in_flight` and `_in_flight[msg_id][1] == token`; `_reclaim()` runs at the start of every read/lease/ack/nack method so counts and DLQ state never lag behind `clock()`; `ack`/`nack` only mutate when the exact `lease_token` matches.
- **Thread safety:** Single-threaded baseline; concurrent worker pools wrap all methods with a `threading.Lock` (or `Condition` if blocking `lease` is added).
- **Complexity:** `enqueue` is O(1); `lease`, `ack`, `nack` are O(1) + O(r log m) for `r` reclaimed expired leases; `get_dead_letters` is O(d + r log m); space is O(live + DLQ + unpopped heap entries).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
import heapq
import time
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


@dataclass
class _Item(Generic[T]):
    message_id: str
    payload: T
    attempts: int = 0


class VisibilityTaskQueue(Generic[T]):
    def __init__(
        self,
        attempts_max: int = 3,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if attempts_max <= 0:
            raise ValueError("attempts_max must be positive")
        self._attempts_max = attempts_max
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._ready: deque[_Item[T]] = deque()
        self._in_flight: dict[str, tuple[_Item[T], str, int]] = {}
        self._expiry_heap: list[tuple[int, str, str]] = []
        self._dlq: list[DeadLetterMessage[T]] = []
        self._msg_seq = 0
        self._lease_seq = 0

    def _route_failed(self, item: _Item[T]) -> None:
        if item.attempts >= self._attempts_max:
            self._dlq.append(DeadLetterMessage(item.message_id, item.payload, item.attempts))
        else:
            self._ready.append(item)

    def _reclaim(self) -> None:
        now = self._clock()
        while self._expiry_heap and self._expiry_heap[0][0] <= now:
            _, msg_id, token = heapq.heappop(self._expiry_heap)
            active = self._in_flight.get(msg_id)
            if active is not None and active[1] == token:
                item, _, _ = self._in_flight.pop(msg_id)
                self._route_failed(item)

    def enqueue(self, payload: T) -> str:
        self._msg_seq += 1
        msg_id = f"msg-{self._msg_seq}"
        self._ready.append(_Item(msg_id, payload))
        return msg_id

    def lease(self, visibility_timeout_ms: int) -> LeasedMessage[T] | None:
        if visibility_timeout_ms <= 0:
            raise ValueError("visibility_timeout_ms must be positive")
        self._reclaim()
        if not self._ready:
            return None
        item = self._ready.popleft()
        item.attempts += 1
        self._lease_seq += 1
        token = f"lease-{self._lease_seq}"
        expires_at = self._clock() + visibility_timeout_ms
        self._in_flight[item.message_id] = (item, token, expires_at)
        heapq.heappush(self._expiry_heap, (expires_at, item.message_id, token))
        return LeasedMessage(item.message_id, token, item.payload, item.attempts)

    def ack(self, message_id: str, lease_token: str) -> bool:
        self._reclaim()
        active = self._in_flight.get(message_id)
        if active is None or active[1] != lease_token:
            return False
        del self._in_flight[message_id]
        return True

    def nack(self, message_id: str, lease_token: str) -> bool:
        self._reclaim()
        active = self._in_flight.get(message_id)
        if active is None or active[1] != lease_token:
            return False
        item, _, _ = self._in_flight.pop(message_id)
        self._route_failed(item)
        return True

    def get_dead_letters(self) -> list[DeadLetterMessage[T]]:
        self._reclaim()
        return list(self._dlq)

    def get_ready_count(self) -> int:
        self._reclaim()
        return len(self._ready)

    def get_in_flight_count(self) -> int:
        self._reclaim()
        return len(self._in_flight)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_visibility_task_queue`.
- **Validation and empty queue:** `attempts_max <= 0` and `visibility_timeout_ms <= 0` raise `ValueError`; empty `lease` returns `None`; unknown `ack`/`nack` return `False`.
- **FIFO lease and fenced `ack`:** Messages lease in FIFO order with `attempt=1`; wrong token returns `False`; matching token returns `True` once and `False` on repeat `ack`.
- **Exact expiry boundary and stale token fencing:** At `t + timeout - 1` message stays in-flight; at `t + timeout` it returns to ready; old `lease1.lease_token` is rejected both before and after `lease2` is issued.
- **Expiry to DLQ at `attempts_max`:** With `attempts_max=2`, expiring attempt 2 moves the message to `get_dead_letters()` with `attempts=2` and zero ready/in-flight items.
- **`nack` redelivery and DLQ:** First `nack` returns the message to ready (and rejects double `nack`); second `nack` moves it directly to DLQ.
