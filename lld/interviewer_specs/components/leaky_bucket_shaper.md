# Leaky Bucket Request Shaper - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Deterministic in-memory leaky bucket traffic shaper supporting per-key (or single-bucket) bounded FIFO queuing, constant-rate draining governed by an injectable monotonic millisecond clock, burst smoothing via scheduled release times, overflow rejection when the queue is full, and inspection of queue depth and estimated wait/drain delay.
- **Out of scope:** Multi-tenant priority queues (held as a wrench), dynamic drain rate adjustment based on downstream latency (held as a wrench), real background timer threads or network dispatch, and distributed cross-host shaping.

## Opening Prompt (Given Upfront)

Design a leaky bucket request shaper that smooths bursty incoming requests into a steady, constant output rate for a downstream service. Requests arriving faster than the drain rate should wait in a bounded queue up to capacity, while excess requests beyond the queue limit should be rejected immediately. Callers should be able to submit requests, poll which requests are ready to leave at the current time, and inspect current backpressure.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Shaping is tracked per logical key (for example, per tenant or downstream service ID); each key gets an independent bucket configured with the same `capacity` (max queued items) and `drain_rate_per_sec` (constant output rate, or equivalently `drain_interval_ms`).
  - Each submitted request carries an opaque payload (or request ID) that must be released in strict FIFO arrival order for that key.
- **Core Business Rules & Limits**
  - The bucket drains at a constant rate: at most one request is released every `interval_ms = 1000 / drain_rate_per_sec` milliseconds (if expressed in integer ms or floating-point ms, state the exact rule clearly; exact fractional arithmetic or integer `drain_interval_ms` is fine as long as drift does not accumulate).
  - Submitting a request first accounts for the current clock time against the bucket's queue of undrained items (items still waiting in the bucket until removed by `poll_ready`, or optionally draining/counting only items whose `release_at_ms > now` if the candidate clarifies; default to counting all undrained items in the queue against `capacity` so consumers must call `poll_ready` to free queue slots, or clearly commit to one rule and stay consistent). If the queue is at `capacity`, the submission is rejected without mutating existing queued items.
  - Traffic shaping vs. policing: accepted requests are not dropped; they are queued and become eligible to leave at their scheduled drip time, smoothing a sudden burst into evenly spaced outputs.
  - When a bucket is idle and empty, the first arriving request can either be released immediately at `now` (setting the next release slot to `now + interval_ms`) or scheduled one interval later; default to immediate release when the bucket has been idle for at least one full interval since the last release.
- **Exact Boundaries & Edge Cases**
  - Constructor validates `capacity > 0` and `drain_rate_per_sec > 0` (or `drain_interval_ms > 0`), raising `ValueError` otherwise.
  - Boundary time check: a request scheduled for `release_at_ms` is ready to drain whenever `clock() >= release_at_ms`.
  - If the clock jumps far forward across multiple intervals, `poll_ready(key)` returns all queued items whose `release_at_ms <= now` in FIFO order, and once the queue empties, idle time does not accumulate "credit" for future bursts (unlike a token bucket).
  - Polling an unknown or empty key returns an empty list `[]`.
  - Submitting a request when the queue is full returns a rejected decision (including estimated wait or retry-after ms) and leaves the queue unchanged.
- **API, Return Values & Error Contracts**
  - Constructor: `LeakyBucketShaper(capacity, drain_rate_per_sec, clock=None)` (or `drain_interval_ms`).
  - `submit(key, item)` -> structured result (for example, accepted flag, `release_at_ms` or `wait_ms`, queue position) or raises a dedicated overflow error if candidate prefers exceptions (either is fine if consistent; structured result is preferred for callers inspecting wait time).
  - `poll_ready(key)` -> list of items whose scheduled release time has been reached (`<= now`), in FIFO order.
  - `get_queue_depth(key)` -> current number of pending (not yet polled) items; `get_next_release_ms(key)` -> next scheduled release time or `None` if empty.
- **Time, Persistence & Concurrency Scope**
  - Deterministic injectable monotonic integer-millisecond clock (`clock: Callable[[], int] | None = None`, defaulting to monotonic ms). No sleeps or background timer threads in the baseline.
  - Purely in-memory; single-threaded in the baseline (thread safety can be probed after the baseline works).
- **Scale & Non-Functional Targets**
  - `submit` should be O(1) time; `poll_ready` should be O(k) where k is the number of items drained in that call.
  - Support thousands of keys and high submission rates without background timers or per-millisecond polling loops.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Whether to model the shaper as a metered queue that buffers actual request payloads (`submit` + `poll_ready`) vs. a pure virtual-schedule admission controller (leaky bucket as a meter returning scheduled dispatch timestamps without holding payloads).
- Integer millisecond interval vs. floating-point rate arithmetic, and how to avoid rounding drift across long bursts.
- Whether `poll_ready` should drain all overdue items when the clock jumps forward vs. strictly capping output to one item per poll call if the consumer fell behind.
- How to evict idle empty keys so long-running processes with ephemeral tenants do not leak memory.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Per-Tenant Priority Classes):** Add priority levels (for example, `HIGH` and `NORMAL`) within a single bucket's shared capacity and constant drain rate. Ask how higher-priority requests preempt waiting lower-priority ones, whether full queues drop the lowest-priority queued item to admit a `HIGH` item, and how to prevent starvation.
- **Wrench 2 (Dynamic Drain Rate Based on Downstream Latency):** Downstream latency spikes and an external feedback loop calls `set_drain_rate(key, new_rate)`. Ask how already-queued items' scheduled release times should adjust without violating FIFO order or causing a burst during the transition.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens if the bucket is empty for 10 seconds and then 5 requests arrive at the exact same timestamp `t = 10_000`. When should each of the 5 requests leave?
- **Level 2 (Constraint/Property):** Unlike a token bucket, idle time never banks burst credits: once the queue is empty, the next request only resets the drip schedule starting from `now`, and every queued item behind it is spaced by one drain interval.
- **Level 3 (Conceptual Pivot):** Track `next_release_at_ms` per bucket lazily on `submit` and `poll_ready` instead of running a background ticker; advance it only when scheduling an accepted item, clamping `start = max(now, next_release_at_ms)`.
- **Level 4 (Direct Rescue):** Store a bounded FIFO buffer and `next_release_at_ms` per key. On `submit`, if the queue has items already due and you want capacity freed by elapsed time, either count only undrained items (`release_at_ms > now`) or require `poll_ready` first; assign the new item `slot = max(now, next_release_at_ms)`, set `next_release_at_ms = slot + interval_ms`, append `(slot, item)`, and on `poll_ready` pop from the front while `front.slot <= now`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Metered queue vs. virtual admission controller:** "Should the shaper buffer the actual submitted payloads and expose `poll_ready(key)`, or only return scheduled dispatch times without storing payloads?" (Default assumption: buffer payloads in a bounded FIFO queue and release them via `poll_ready(key)`.)
- **2. First request on an idle bucket:** "When a bucket has been idle for at least one full drain interval, should the first arriving request be eligible to release immediately at `now`?" (Default assumption: yes, `release_at_ms = now`, and the next slot starts at `now + interval_ms`.)
- **3. Capacity accounting before `poll_ready`:** "Does `capacity` cap all currently buffered (not yet polled) items, and what should `submit` return on overflow?" (Default assumption: cap all buffered items; return a rejected decision with `retry_after_ms` instead of dropping or overwriting queued items.)
- **4. Clock jumps and idle credit:** "If the clock stays idle for 10 seconds, does the bucket bank burst credit, and if the clock jumps ahead while items are queued, should `poll_ready` return all due items?" (Default assumption: never bank idle credit; `poll_ready` drains all items with `release_at_ms <= now` in FIFO order.)
- **5. Fractional rate arithmetic:** "Should drain rate be configured as `drain_rate_per_sec` or integer `drain_interval_ms`?" (Default assumption: accept `drain_rate_per_sec: float` or `drain_interval_ms: int`; track floating/rational next slot cleanly so bursts do not drift.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
SubmitDecision (dataclass, frozen)
  +-- accepted: bool
  +-- release_at_ms: int | None
  +-- wait_ms: int
  +-- queue_depth: int

_BucketState
  +-- queue: deque[tuple[float, T]]   (scheduled_release_ms, item)
  +-- next_release_ms: float

LeakyBucketShaper
  +-- _capacity: int
  +-- _interval_ms: float
  +-- _clock: Callable[[], int]
  +-- _buckets: dict[str, _BucketState]
  +-- submit(key, item) -> SubmitDecision
  +-- poll_ready(key) -> list[T]
  +-- get_queue_depth(key) -> int
  +-- get_next_release_ms(key) -> int | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses lazy schedule timestamps driven by an injectable monotonic clock instead of spawning background timer threads or `sched` loops, keeping behavior 100% deterministic.
- Keeps a single flat FIFO queue per key instead of building a hierarchical traffic class scheduler (priority classes and dynamic rate changes belong to follow-up wrenches).
- Computes `next_release_ms` in float milliseconds (`1000.0 / drain_rate_per_sec`) and exposes integer `ceil` wait times rather than pulling in `fractions.Fraction` or nanosecond fixed-point libraries.

### Data Structures, Invariants & Complexity

- **Backing structures:** `dict[str, _BucketState]` mapping each key to a `collections.deque[tuple[float, T]]` and a `next_release_ms: float` watermark.
- **Key invariants:**
  - `len(bucket.queue) <= self._capacity` at all times.
  - Scheduled timestamps in `bucket.queue` are strictly increasing with spacing `_interval_ms`.
  - On `submit` at `now`, `slot = max(float(now), bucket.next_release_ms)` ensures idle time never banks burst credits; `bucket.next_release_ms = slot + self._interval_ms`.
  - On `poll_ready(key)` at `now`, every head item with `slot <= now` is popped in FIFO order.
- **Complexity:** O(1) for `submit`, `get_queue_depth`, and `get_next_release_ms`; O(k) for `poll_ready` where k is the number of drained items; O(K * capacity) worst-case space across K active keys.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class SubmitDecision:
    accepted: bool
    release_at_ms: int | None
    wait_ms: int
    queue_depth: int


class LeakyBucketShaper(Generic[T]):
    def __init__(self, capacity: int, drain_rate_per_sec: float, clock: Callable[[], int] | None = None) -> None:
        if capacity <= 0 or drain_rate_per_sec <= 0:
            raise ValueError("capacity and drain_rate_per_sec must be positive")
        self._capacity = capacity
        self._interval_ms = 1000.0 / drain_rate_per_sec
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._queues: dict[str, deque[tuple[float, T]]] = {}
        self._next_release: dict[str, float] = {}

    def submit(self, key: str, item: T) -> SubmitDecision:
        now = self._clock()
        q = self._queues.setdefault(key, deque())
        if len(q) >= self._capacity:
            retry_ms = max(0, math.ceil(q[0][0] - now))
            return SubmitDecision(False, None, retry_ms, len(q))
        slot = max(float(now), self._next_release.get(key, 0.0))
        self._next_release[key] = slot + self._interval_ms
        q.append((slot, item))
        release_int = math.ceil(slot)
        return SubmitDecision(True, release_int, max(0, release_int - now), len(q))

    def poll_ready(self, key: str) -> list[T]:
        q = self._queues.get(key)
        if not q:
            return []
        now = self._clock()
        ready: list[T] = []
        while q and q[0][0] <= now:
            ready.append(q.popleft()[1])
        return ready

    def get_queue_depth(self, key: str) -> int:
        return len(self._queues.get(key, ()))

    def get_next_release_ms(self, key: str) -> int | None:
        q = self._queues.get(key)
        return math.ceil(q[0][0]) if q else None
```

### Must-Pass Verification & Edge-Case Tests

- **1. Burst smoothing with zero banked credit:** Keep bucket idle from `t=0` to `t=10_000` (`capacity=3`, `drain_rate_per_sec=10`, so `interval=100 ms`), then submit 4 items at `t=10_000`; assert items 1..3 are scheduled at `10_000`, `10_100`, `10_200` and item 4 is rejected without mutating the queue.
- **2. Boundary release timing:** With items scheduled at `10_000` and `10_100`, `poll_ready` at `t=10_099` returns only item 1; `poll_ready` at `t=10_100` returns item 2.
- **3. Large clock jump:** Submit 3 items at `t=0`, advance clock to `t=5_000`, call `poll_ready`; assert all 3 return in strict FIFO order, and a 4th item submitted at `t=5_000` releases at `5_000` (not earlier).
- **4. Independent per-key isolation:** Fill tenant A's queue to capacity and confirm tenant B can still submit and poll normally.
- **5. Unknown key and invalid config:** Polling or querying depth for an unknown key returns `[]` / `0` / `None`; non-positive capacity or rate raises `ValueError`.
