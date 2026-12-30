# Ticket Reservation Component - Interviewer Spec

- **Source:** `lld/systems/ticket_reservation.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad (PracHub Amazon LLD Spec)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Single-event in-memory ticket reservation component supporting `hold`, `buy`, and `available`, distinct named seats initialized upfront, 10-minute (600-second) hold expiry with half-open interval semantics, 4-ticket per-user cap across active holds and completed purchases combined, multi-ticket holds and multiple concurrent holds per user, all-or-nothing holds, safe stale-hold reclamation without clobbering newer holds, bounded memory under expired holds, and thread safety.
- **Out of scope:** Multiple events (kept as mid-round wrench), payment gateway integration, seat pricing tiers/sections, waitlists, ticket transfers/refunds, user authentication, and persistent databases.

## Opening Prompt (Given Upfront)

Implement an in-memory ticket reservation component for a single event supporting three core operations: `hold()`, `buy()`, and `available()`. A hold temporarily reserves tickets for a user for 10 minutes (600 seconds); if the user purchases the tickets before the hold expires, they are permanently sold, otherwise the hold expires and the tickets become available again. Each user is limited to at most 4 tickets for the event. Expired holds must be reclaimed reliably so released tickets can be reserved again without interfering with newer holds and without unbounded memory growth, and concurrent requests must never double-book tickets or exceed per-user limits.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Single event, distinct named seats:** Model one event initialized with a fixed collection of distinct seat IDs (unique non-empty strings, e.g. `["A1", "A2", "B1"]`). Tickets are specific named seats, not interchangeable anonymous counts.
  - **Hold granularity:** A single `hold()` call can request one or more specific seat IDs (e.g., `["A1", "A2"]`), and returns a unique `hold_id` identifying that hold.
  - **Multiple holds per user:** A single user may have multiple active holds at the same time, as long as their combined total does not exceed the per-user cap.
  - **Hold ownership:** Every hold belongs to exactly one `user_id` and reserves its requested seats until purchased or expired.
- **Core Business Rules & Limits**
  - **Per-user 4-ticket cap:** Each user may have at most `4` tickets total across active (unexpired) holds and completed purchases combined (`active_held_seats + purchased_seats + requested_seats <= 4`). Once a hold expires without purchase, those seats no longer count toward the user's cap, so the user can hold again.
  - **All-or-nothing hold:** If a `hold()` requests multiple seats and any seat is unknown, already held (unexpired), or already sold, reject the entire request and hold zero seats.
  - **Purchase rules:** A user can only `buy()` a hold that they own and that has not expired. Buying converts all seats in that hold to permanently sold in one atomic step (no partial purchase of a hold in baseline) and ends the hold.
  - **Hold expiry duration & exact boundary:** Holds expire after `600` seconds (10 minutes) using a half-open validity interval `[created_at, expires_at)` where `expires_at = created_at + 600`. At `now < expires_at`, the hold is active; at `now >= expires_at` (including exact equality `now == expires_at`), the hold is expired and cannot be bought.
  - **Stale cleanup safety:** Each hold carries a unique `hold_id`. When an expired hold is cleaned up or reclaimed, cleanup must verify that the expired `hold_id` is still the active hold on each seat so stale expiry work can never release or overwrite a newer hold or a completed purchase on that same seat.
  - **Memory reclamation:** Expired holds must be removed from memory so long-running traffic with abandoned holds does not leak memory unboundedly.
- **Exact Boundaries & Edge Cases**
  - **Duplicate seat IDs in one hold request:** Reject a `hold()` call containing duplicate seat IDs (e.g., `["A1", "A1"]`) cleanly without reserving anything.
  - **Duplicate seat IDs at initialization:** Reject duplicate or empty seat IDs passed to the constructor (or empty seat list if invalid; zero seats can optionally be allowed with empty availability).
  - **Empty seat request or invalid IDs:** Reject `hold()` with an empty seat list, empty `user_id`, or any unknown `seat_id`.
  - **Exact expiry timestamp (`now == expires_at`):** At `now == created_at + 600`, `buy()` must fail as expired, `available()` must include those seats, and another user's `hold()` on those seats must succeed.
  - **Double buy / wrong user buy:** Calling `buy()` twice on the same `hold_id` fails on the second call (already completed/consumed). Calling `buy()` with a `user_id` that does not own `hold_id` fails without modifying the hold.
  - **Re-holding the same seat after expiry:** If User A's hold `H1` on `"A1"` expires and User B holds `"A1"` under `H2`, later cleanup processing `H1` must leave `H2` completely intact.
- **API, Return Values & Error Contracts**
  - **Core operations:**
    - `__init__(seats, hold_ttl_seconds=600, max_tickets_per_user=4, clock=...)`
    - `hold(user_id, seat_ids, now=None) -> hold_id`
    - `buy(user_id, hold_id, now=None) -> sold_seat_ids` (or `None` / receipt)
    - `available(now=None) -> list_or_set_of_available_seat_ids`
  - **Error handling:** Raise explicit domain errors (e.g., `ValueError` or custom exceptions for seat unavailable, quota exceeded, hold expired, unauthorized user, invalid/duplicate seat IDs). Never silently drop seats or partially fulfill a hold.
  - **Read isolation:** `available()` must return a fresh copy/snapshot of available seat IDs so callers cannot mutate internal seat state.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process component.
  - **Time:** Support deterministic time via an injected clock or explicit monotonic timestamp parameter (seconds) so tests can check `expires_at - 1`, `expires_at`, and `expires_at + 1` without sleeping 10 minutes.
  - **Concurrency:** Multiple threads invoke `hold`, `buy`, and `available` concurrently. Must guarantee zero double-booking, zero quota overshoot (even when the same user sends two concurrent `hold()` requests for 3 seats each), atomic all-or-nothing multi-seat holds, and safe interaction between cleanup and concurrent `hold`/`buy`.
- **Scale & Non-Functional Targets**
  - **Event scale:** Up to ~100,000 seats per event and thousands of concurrent `hold`/`buy`/`available` calls per second during on-sale spikes.
  - **Performance target:** Avoid scanning all seats or all active holds on every `hold()` or `buy()` call; expired-hold reclamation should process only expired holds rather than linearly scanning every unexpired hold.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Expiry reclamation mechanism:** Lazy cleanup on every operation vs. a background reaper thread vs. hybrid (lazy check for correctness + periodic/bounded cleanup for memory), and how each guarantees both strict boundary correctness and bounded memory.
- **Tracking expirations efficiently:** Scanning all active holds on every call vs. ordering active holds by expiration time so only holds with `expires_at <= now` are popped.
- **Locking strategy:** Single component-level lock vs. finer-grained locks across seats and users (probe deadlock risk on overlapping multi-seat holds like `["A1", "A2"]` and `["A2", "A1"]`, plus how `available()` stays consistent).
- **Explicit `release(hold_id)` or `buy()` signature:** Whether `buy` takes `(user_id, hold_id)` vs. `(hold_id)` alone, and how ownership verification and idempotency work if a purchase request is retried.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Multi-event support & tiered VIP quotas:** Extend the component to manage multiple events simultaneously where each event has its own seat inventory and per-user cap (e.g., 4 for general, 2 for VIP), and some users hold VIP status with a 15-minute hold window. Ask what breaks if all holds no longer share a fixed 600-second FIFO expiry order.
- **Stale cleanup under high contention / non-monotonic expiry:** Suppose holds can now have custom TTLs (e.g., 2 min vs. 10 min) or an explicit `cancel_hold(user_id, hold_id)` is added. Trace how their expiry structure handles out-of-order expirations and cancelled hold tombstones without leaking memory or releasing a re-held seat.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace two cases in your code: first, User A calls `hold("A", ["A1", "A2"])` when `"A1"` is free and `"A2"` is already held; second, User A's hold expires at `t = 600`, User B holds `"A1"` at `t = 600`, and then stale expiry cleanup runs for User A's old hold.
- **Level 2 (Constraint or property reminder):** Checking correctness at `now >= expires_at` is separate from efficiently reclaiming expired holds in memory. If 50,000 holds are active and only 2 are expired, what work is your cleanup doing?
- **Level 3 (Conceptual pivot):** Separate seat state (`AVAILABLE`, `HELD` with current `hold_id`, `SOLD`) from the expiration schedule, verify that a seat's current `hold_id` matches before releasing on expiry, and check all seats plus the user's `active_held + purchased` quota before mutating any seat.
- **Level 4 (Direct rescue):** Keep a seat status table (`seat_id -> status + active hold_id`), an active holds map (`hold_id -> Hold(user_id, seat_ids, expires_at)`), per-user active-held and purchased counts, and an expiry queue/min-heap of `(expires_at, hold_id)` protected by a lock (with lazy expiry at the start of `hold`/`buy`/`available` popping entries while `expires_at <= now` and releasing seats only when `seat.hold_id == hold_id`).

## Optimal Clarifying Questions (Candidate Checklist)

- **Distinct named seats vs. anonymous counts:** "Are tickets distinct named seats (like `A1`, `A2`) requested explicitly in `hold(user_id, seat_ids)`, or interchangeable counts?" (Default: distinct named seats initialized upfront.)
- **4-ticket cap across holds + purchases:** "Does the 4-ticket per-user limit count active unexpired holds plus completed purchases combined, freeing quota once a hold expires?" (Default: yes, `active_held + purchased + requested <= 4`, and users may hold multiple concurrent holds.)
- **All-or-nothing hold & exact 600s boundary:** "If any seat in a multi-seat `hold()` is unavailable, do we reject the whole hold, and does a hold expire at exact `now == created_at + 600` (half-open `[created_at, expires_at)`)?" (Default: yes to both.)
- **Purchase ownership & partial buy:** "Must `buy(user_id, hold_id)` verify that `user_id` owns the unexpired hold and purchase all seats in that hold atomically?" (Default: yes.)
- **Scale, memory & concurrency:** "Should expiry avoid scanning all 100k seats or all active holds on every call, reclaim expired holds to bound memory, and stay thread-safe under concurrent spikes?" (Default: yes, `deque`/min-heap expiry + single coarse lock + injectable clock.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
TicketReservationSystem (1)
  -> _seats: dict[str, SeatRecord(seat_id, status: AVAILABLE|HELD|SOLD, hold_id: str | None)]
  -> _available_seats: set[str]              (O(1) add/remove for fast available() snapshot)
  -> _holds: dict[str, Hold(hold_id, user_id, seat_ids: tuple[str, ...], expires_at: float)]
  -> _expiry_queue: deque[tuple[float, str]] (or heapq min-heap if variable TTLs are supported)
  -> _user_held_count: dict[str, int]        (deleted when 0 to bound memory)
  -> _user_bought_count: dict[str, int]
  -> _lock: threading.Lock, _clock: Callable[[], float]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Fix the two gaps noted in `lld/systems/ticket_reservation.py` feedback:** The repo's earlier draft mixed anonymous `ct: int` parameters with UUID sets and linearly scanned `self.sessions.items()` inside `_expire(ts)`. The ground truth cleanly standardizes on distinct `seat_ids: list[str]` everywhere, adds a `hold_id` guard on seat reclamation, and replaces the O(H) full-session scan with an O(expired) `deque`/min-heap pop!
- **Single coarse `threading.Lock` over fine-grained seat+user locks:** Every `hold()` touches multiple arbitrary seats AND a user's quota AND the expiry queue. A single coarse lock prevents deadlocks on overlapping multi-seat requests (`["A1", "A2"]` vs. `["A2", "A1"]`), keeps `available()` snapshot-consistent, and runs in microseconds (well over 100k ops/sec in-memory).
- **Use `heapq` (or `deque` for fixed 600s TTL) with lazy reclamation at operation entry:** Popping `expires_at <= now` at the start of `hold`, `buy`, and `available` guarantees exact half-open `[created_at, expires_at)` correctness with zero background-thread race conditions and bounds memory cleanly (deleting zeroed `_user_held_count` entries too).

### Data Structures, Invariants & Complexity

- **Expiry schedule:** Because fixed `hold_ttl_seconds = 600` produces monotonically non-decreasing `expires_at`, a `collections.deque[(expires_at, hold_id)]` achieves O(1) append and O(1) amortized pop (switching to `heapq` takes 2 lines and supports per-hold custom TTLs in the mid-round wrench!).
- **Stale-cleanup guard:** Every `SeatRecord` stores its current `hold_id`. When `_expire_locked(now)` pops `(exp, hold_id)` and deletes the hold from `_holds`, it only transitions a seat back to `AVAILABLE` if `seat.status == HELD and seat.hold_id == hold_id` - guaranteeing stale cleanup can NEVER clobber a newer hold or a `SOLD` seat.
- **Key invariants:**
  - `seat_id in _available_seats` iff `_seats[seat_id].status == AVAILABLE`.
  - `_user_held_count[u] + _user_bought_count[u] <= max_tickets_per_user` (4) for every user `u`.
  - Every `hold()` validates ALL seat IDs and user quota BEFORE mutating a single seat (all-or-nothing).
- **Complexity:** `hold(user, seats)` O(K + E_pop) amortized O(K); `buy(user, hold_id)` O(K + E_pop) amortized O(K); `available()` O(A + E_pop) to return a safe snapshot of A available seats.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import heapq, threading, time, uuid
from typing import Callable, Iterable

class SeatStatus(str, Enum):
    AVAILABLE, HELD, SOLD = "AVAILABLE", "HELD", "SOLD"

@dataclass
class SeatRecord:
    seat_id: str
    status: SeatStatus = SeatStatus.AVAILABLE
    hold_id: str | None = None

@dataclass(frozen=True)
class Hold:
    hold_id: str
    user_id: str
    seat_ids: tuple[str, ...]
    expires_at: float

class TicketReservationSystem:
    def __init__(self, seats: Iterable[str], hold_ttl_seconds: float = 600.0, max_tickets_per_user: int = 4, clock: Callable[[], float] = time.monotonic) -> None:
        seat_list = list(seats)
        if any(not s for s in seat_list) or len(set(seat_list)) != len(seat_list):
            raise ValueError("Seats must be unique non-empty strings")
        self._ttl, self._cap, self._clock, self._lock = hold_ttl_seconds, max_tickets_per_user, clock, threading.Lock()
        self._seats: dict[str, SeatRecord] = {s: SeatRecord(s) for s in seat_list}
        self._available: set[str] = set(seat_list)
        self._holds: dict[str, Hold] = {}
        self._expiry_heap: list[tuple[float, str]] = []
        self._held_cnt: dict[str, int] = {}
        self._bought_cnt: dict[str, int] = {}

    def _expire_locked(self, now: float) -> None:
        while self._expiry_heap and self._expiry_heap[0][0] <= now:
            _, hold_id = heapq.heappop(self._expiry_heap)
            hold = self._holds.pop(hold_id, None)
            if hold is None:
                continue
            for sid in hold.seat_ids:
                rec = self._seats[sid]
                if rec.status == SeatStatus.HELD and rec.hold_id == hold_id:
                    rec.status, rec.hold_id = SeatStatus.AVAILABLE, None
                    self._available.add(sid)
            rem = self._held_cnt.get(hold.user_id, 0) - len(hold.seat_ids)
            if rem <= 0:
                self._held_cnt.pop(hold.user_id, None)
            else:
                self._held_cnt[hold.user_id] = rem

    def hold(self, user_id: str, seat_ids: list[str], now: float | None = None) -> str:
        if not user_id or not seat_ids or len(set(seat_ids)) != len(seat_ids):
            raise ValueError("Invalid user_id or duplicate/empty seat_ids")
        ts = self._clock() if now is None else now
        with self._lock:
            self._expire_locked(ts)
            if self._held_cnt.get(user_id, 0) + self._bought_cnt.get(user_id, 0) + len(seat_ids) > self._cap:
                raise ValueError("Per-user ticket cap exceeded")
            if any(sid not in self._seats or self._seats[sid].status != SeatStatus.AVAILABLE for sid in seat_ids):
                raise ValueError("One or more seats unavailable")
            hold_id, expires_at = str(uuid.uuid4()), ts + self._ttl
            for sid in seat_ids:
                self._seats[sid].status, self._seats[sid].hold_id = SeatStatus.HELD, hold_id
                self._available.remove(sid)
            self._holds[hold_id] = Hold(hold_id, user_id, tuple(seat_ids), expires_at)
            heapq.heappush(self._expiry_heap, (expires_at, hold_id))
            self._held_cnt[user_id] = self._held_cnt.get(user_id, 0) + len(seat_ids)
            return hold_id

    def buy(self, user_id: str, hold_id: str, now: float | None = None) -> tuple[str, ...]:
        ts = self._clock() if now is None else now
        with self._lock:
            self._expire_locked(ts)
            hold = self._holds.get(hold_id)
            if hold is None or hold.user_id != user_id:
                raise ValueError("Hold expired, unknown, or unauthorized")
            del self._holds[hold_id]
            for sid in hold.seat_ids:
                self._seats[sid].status, self._seats[sid].hold_id = SeatStatus.SOLD, None
            rem = self._held_cnt[user_id] - len(hold.seat_ids)
            if rem <= 0:
                self._held_cnt.pop(user_id, None)
            else:
                self._held_cnt[user_id] = rem
            self._bought_cnt[user_id] = self._bought_cnt.get(user_id, 0) + len(hold.seat_ids)
            return hold.seat_ids

    def available(self, now: float | None = None) -> set[str]:
        ts = self._clock() if now is None else now
        with self._lock:
            self._expire_locked(ts)
            return set(self._available)
```

### Must-Pass Verification & Edge-Case Tests

- **Exact half-open 600s boundary:** Hold created at `t=0` succeeds on `buy` at `t=599.999`; at exact `t=600.0`, `buy` raises `ValueError`, `available(600.0)` includes the seats, and User B can immediately `hold` them.
- **Stale-cleanup guard:** User A holds `"A1"` (`H1`) at `t=0`; at `t=600`, User B holds `"A1"` (`H2`); any stale processing of `H1` verifies `rec.hold_id == H1`, leaves `H2` untouched, and User B completes `buy` cleanly.
- **Combined 4-ticket quota across multiple holds + expiry recovery:** User A holds 2 seats (`H1`), buys them, holds 2 more (`H2`), fails trying to hold 1 more (cap 4), then after `H2` expires at `t+600`, successfully holds 2 new seats.
- **All-or-nothing & duplicate/wrong-user guards:** `hold("u1", ["A1", "A1"])` or `hold("u2", ["A2", "A1"])` (when `"A1"` is held) leaves `"A2"` available; `buy` by wrong user fails without consuming the hold; double `buy` fails on second call.
- **Concurrent quota & seat-contention stress test:** Same user fires two concurrent threads calling `hold(u, ["A1", "A2", "A3"])` and `hold(u, ["B1", "B2", "B3"])` -> at most one succeeds (never 6 tickets); 20 threads race on `["A1", "A2"]` and `["A2", "A1"]` -> at most one wins, zero deadlocks.
