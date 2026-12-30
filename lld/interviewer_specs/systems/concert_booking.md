# Concert Ticket Booking System - Interviewer Spec

- **Source:** lld/systems/todo_concert_booking.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Concert catalog with artist, venue, start date/time, and per-concert seating inventory (named seats with section/tier and price).
  - Searching concerts by artist, venue, and date/time window.
  - Viewing available seats, placing timed seat holds (for checkout fairness), confirming bookings via a mockable payment interface, and canceling confirmed bookings.
  - Per-user ticket cap for fairness and a first-come, first-served waitlist for sold-out concerts that notifies waiting users when seats free up.
  - Mockable notification interface for booking confirmations and waitlist openings.
  - Concurrency safety preventing double-booking across simultaneous requests.
- **Out of scope:**
  - Real payment gateways, card tokenization, fraud/bot/CAPTCHA defenses, and secondary resale markets.
  - Real email/SMS gateways (use an injectable notifier interface).
  - Graphical seat-map rendering, dynamic surge pricing, authentication/login, and database persistence.

## Opening Prompt (Given Upfront)

Design a concert ticket booking system where users can view available concerts and seating arrangements, search concerts by criteria such as artist, venue, date, and time, select seats, and purchase tickets. The system must prevent double-booking under concurrent requests, support fair booking opportunities, handle payment and booking confirmations via email/SMS, and provide a waiting list for sold-out concerts.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Concert:** Unique concert ID, artist, venue, start timestamp, per-user ticket limit (e.g., max 4 seats per user per concert), and its own set of seats.
  - **Seat:** Distinct named seat ID (e.g., `VIP-A1`, `GA-102`) with section/tier, price (integer cents), and status (`AVAILABLE`, `HELD`, `BOOKED`).
  - **Hold / Reservation vs. Booking:** Selecting seats creates a temporary hold with a TTL (default 5 minutes) owned by a user; confirming payment converts the hold into a `CONFIRMED` booking (with booking ID, user ID, concert ID, seats, total price, status).
  - **Waitlist entry:** Associates a user ID, concert ID, requested seat count (default 1), and join timestamp; only available when the concert has zero available seats (or fewer available seats than requested).
- **Core Business Rules & Limits**
  - **Fairness rules:** Enforce a per-user active seat cap per concert (default 4 tickets, counting both active holds and confirmed bookings for that user on that concert) and serve waitlist notifications in strict first-come, first-served order.
  - **Multi-seat selection:** All-or-nothing; if a user requests 3 seats and 1 is already held or booked, reject the entire request without holding the other 2.
  - **Payment confirmation:** Only the hold's owner can confirm it, and only before hold expiration. Payment runs through a mockable payment interface; if payment fails, release the hold immediately so seats return to `AVAILABLE`.
  - **Cancellation:** Users can cancel a confirmed booking before the concert starts (`now < concert.start_time`), releasing those seats back to `AVAILABLE`, triggering a refund via the payment interface, and notifying eligible waitlisted users.
  - **Waitlist behavior:** Joining the waitlist is rejected if enough seats are currently available to book directly, or if the user is already on that concert's waitlist. When seats free up (via cancellation or expired hold), notify the earliest waitlisted user(s) whose requested count can be satisfied via the notifier hook and dequeue them.
  - **Confirmation notification:** Upon confirmed booking, call the mockable notification service with booking summary (recipient user, concert, seats, booking ID).
- **Exact Boundaries & Edge Cases**
  - **Exact hold-expiration boundary:** Use half-open `[created_at, expires_at)` semantics: at `now >= expires_at`, the hold is expired and those seats may be claimed by another user immediately, even if no cleanup job has run yet.
  - **Late confirmation race:** If User A's hold expires at `t = 300`, User B holds and books seat A1 at `t = 301`, and User A tries to confirm their expired hold at `t = 302`, User A's confirmation must be rejected and must never overwrite User B's booking or release User B's seat.
  - **Per-user cap accounting:** Canceled bookings and expired holds no longer count toward the user's per-concert ticket cap; active holds + confirmed bookings do.
  - **Duplicate seat IDs in one request:** Reject requests containing duplicate seat IDs, empty seat selections, or unknown seat/concert IDs without mutating state.
  - **Search filters:** Artist and venue match case-insensitively; date/time range is inclusive and excludes concerts that already started (unless explicitly querying past concerts).
  - **Idempotent cancellation:** Canceling an already-canceled booking fails cleanly without issuing a duplicate refund or re-releasing seats that another user now owns.
- **API, Return Values & Error Contracts**
  - **Search and seat view:** Return matching concerts and live available seat views (reflecting expired holds accurately on read).
  - **Hold and confirm:** `hold_seats` returns a hold ID, locked seats, total price, and expiration time; `confirm_booking` returns the confirmed booking ID and summary. Reject conflicts, cap violations, expired holds, or payment failures with clear typed errors.
  - **Waitlist:** `join_waitlist` returns waitlist confirmation/position; fails cleanly if seats are currently available or user is already waitlisted.
  - **Monetary precision:** Use integer cents for seat prices and totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock (or pass timestamps) so hold TTLs, expiry boundaries, and concert start checks are fully deterministic in tests.
  - **Concurrency:** Single-process multithreaded; concurrent holds/confirmations on overlapping seat subsets must never double-book or deadlock.
- **Scale & Non-Functional Targets**
  - **Target scale:** Hundreds of concerts, up to ~20,000 seats per concert, thousands of concurrent requests during an on-sale drop.
  - **Latency expectations:** Seat status check, hold creation, and confirmation should be O(requested_seats) rather than scanning all 20,000 seats on every booking.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Hold expiry strategy:** If asked whether to expire holds lazily on access or with a background cleanup thread, reflect back: "What happens to correctness vs. timely waitlist notifications under each approach, and which combination do you recommend?"
- **Waitlist fulfillment policy:** If asked whether freeing a seat should only notify the next waitlisted user or automatically create a short-lived hold for them, ask what user-experience and starvation tradeoffs they see.
- **Concurrency control on multi-seat holds:** If asked whether to lock per-concert or per-seat, ask how contention and deadlock behave when two users request overlapping seat subsets (`[A1, A2]` vs. `[A2, A1]`).
- **Payment outside vs. inside the lock:** If asked whether to hold the concert/seat lock during external payment processing, ask what happens to other users booking unrelated seats while payment takes 2 seconds.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Stale expiry vs. re-booked seat):** Suppose a background expiration timer fires for Hold #1 right after Seat A1's hold expired and User B already acquired Hold #2 on Seat A1. How do you guarantee Hold #1's cleanup cannot accidentally release User B's active hold?
- **Wrench 2 (Contiguous-seat "best available" allocation):** Instead of picking exact seat IDs, users can now request "N adjacent seats in section X (or any section under $P)". How does your seating representation and concurrency model adapt?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens if Hold #1 expires at `t = 300`, User B immediately takes Seat A1 under Hold #2, and then a delayed confirm or cleanup runs for Hold #1.
- **Level 2 (Constraint or property reminder):** Seat availability is tied to a specific hold ID and expiration timestamp, not just a bare `HELD` flag; a hold should only transition seats it still owns while unexpired.
- **Level 3 (Conceptual pivot):** Tie each held seat to its active `hold_id` and `expires_at`, validate expiration lazily against the injected clock before mutating or reading availability, and perform external payment/notifications outside the seat lock using hold ownership to guard the final commit.
- **Level 4 (Direct rescue):** Guard per-concert seat transitions with a per-concert lock (or sorted per-seat locks); store `hold_id` and `expires_at` on each seat (or active hold record); on `hold_seats`, check `now >= expires_at` to treat expired seats as available; on `confirm_booking`, verify `hold_id` ownership and `now < expires_at`, mark seats `BOOKED` atomically, and only release seats on cancel/expiry if the seat's current `hold_id` matches.

## Optimal Clarifying Questions (Candidate Checklist)

- **Two-phase hold-then-confirm vs. direct instant book:** "Should seat selection create a temporary timed hold (e.g., 5 minutes) before payment confirmation, or book directly?" -> Default: 5-minute timed hold with lazy expiry on `[created_at, expires_at)`.
- **Fairness limits and waitlist semantics:** "Is there a per-user ticket limit per concert, and does the waitlist notify users FIFO or auto-hold seats?" -> Default: max 4 active (held + confirmed) seats per user per concert; FIFO waitlist notification when enough seats free up.
- **Multi-seat all-or-nothing rule:** "If a user requests 3 seats and 1 is taken, should the whole request fail cleanly?" -> Default: yes, strictly all-or-nothing.
- **Payment failure and cancellation cutoff:** "Does failed payment release the hold immediately, and until when can a confirmed booking be canceled?" -> Default: failed payment releases the hold; cancellation allowed strictly before `concert.start_time`.
- **Stale hold confirmation race:** "If Hold #1 expires and User B books the same seat before User A tries to confirm Hold #1, must hold ownership prevent User A from clobbering User B?" -> Default: yes, validate both `hold_id` match and `now < expires_at`.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `SeatStatus(Enum)`: `AVAILABLE`, `HELD`, `BOOKED`; `BookingStatus(Enum)`: `CONFIRMED`, `CANCELED`.
  - `Seat`: `seat_id: str`, `section: str`, `price_cents: int`, `status: SeatStatus`, `hold_id: str | None`, `hold_expires_at: datetime | None`.
  - `SeatHold`: `hold_id: str`, `concert_id: str`, `user_id: str`, `seat_ids: tuple[str, ...]`, `total_cents: int`, `expires_at: datetime`, `released: bool = False`.
  - `Booking`: `booking_id: str`, `concert_id: str`, `user_id: str`, `seat_ids: tuple[str, ...]`, `total_cents: int`, `status: BookingStatus`.
  - `WaitlistEntry`: `user_id: str`, `requested_seats: int`, `joined_at: datetime`.
  - `Concert`: `concert_id: str`, `artist: str`, `venue: str`, `start_time: datetime`, `max_per_user: int = 4`, `seats: dict[str, Seat]` (`1 -> *`), `waitlist: deque[WaitlistEntry]`, `lock: Lock`.
  - `PaymentGateway(Protocol)`: `charge(user_id, cents) -> bool`, `refund(user_id, cents) -> bool`; `Notifier(Protocol)`: `notify(user_id, message) -> None`.
  - `ConcertBookingSystem`: owns `concerts: dict[str, Concert]` (`1 -> *`), `holds: dict[str, SeatHold]`, `bookings: dict[str, Booking]`, references `payment`, `notifier`, `clock`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/concertbookingsystem/`) turns `ConcertTicketBookingSystem` into a global `Singleton` and skips timed holds, stale-hold ownership checks, per-user ticket caps, and the FIFO waitlist altogether.
  - For a 45-minute Python interview, drop the Singleton, keep a single per-concert `Lock` (sufficient up to ~20k seats because each hold touches O(S) seats), stamp `hold_id` and `hold_expires_at` directly onto each `Seat`, and run payment/notifications outside the lock.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `concert.seats: dict[str, Seat]`, `concert.waitlist: deque[WaitlistEntry]`, `holds: dict[str, SeatHold]`, `bookings: dict[str, Booking]`, plus `user_active_count: dict[(concert_id, user_id), int]` or on-the-fly count over user's active holds/bookings on that concert.
  - Key invariants: a seat is effectively available iff `status == AVAILABLE` or (`status == HELD` and `now >= hold_expires_at`); a hold can only transition seats whose `seat.hold_id == hold.hold_id`; a user's unexpired held seats + confirmed seats on a concert never exceed `max_per_user`.
  - Concurrency boundary: per-concert `Lock` protects seat state transitions, cap checks, and waitlist pops; external `payment.charge/refund` and `notifier.notify` execute outside the lock, with re-check of `hold_id` and `now < expires_at` before finalizing `BOOKED` (or refunding if the hold expired during slow payment).
  - Complexity: `hold_seats` O(S) in requested seats; `confirm_booking` O(S); `cancel_booking` O(S + W_notified); `search_concerts` O(C).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

class SeatStatus(Enum):
    AVAILABLE = "available"
    HELD = "held"
    BOOKED = "booked"

@dataclass
class Seat:
    seat_id: str
    section: str
    price_cents: int
    status: SeatStatus = SeatStatus.AVAILABLE
    hold_id: str | None = None
    hold_expires_at: datetime | None = None

    def is_free(self, now: datetime) -> bool:
        return self.status == SeatStatus.AVAILABLE or (
            self.status == SeatStatus.HELD and self.hold_expires_at is not None and now >= self.hold_expires_at
        )

@dataclass
class SeatHold:
    hold_id: str
    concert_id: str
    user_id: str
    seat_ids: tuple[str, ...]
    total_cents: int
    expires_at: datetime

@dataclass
class Concert:
    concert_id: str
    artist: str
    venue: str
    start_time: datetime
    seats: dict[str, Seat]
    max_per_user: int = 4
    waitlist: deque[tuple[str, int]] = field(default_factory=deque)
    lock: Lock = field(default_factory=Lock, repr=False)

class PaymentGateway(Protocol):
    def charge(self, user_id: str, amount_cents: int) -> bool: ...
    def refund(self, user_id: str, amount_cents: int) -> bool: ...

class Notifier(Protocol):
    def notify(self, user_id: str, message: str) -> None: ...

class ConcertBookingSystem:
    def __init__(self, payment: PaymentGateway, notifier: Notifier, clock: Callable[[], datetime], ttl_sec: int = 300) -> None:
        self._payment = payment
        self._notifier = notifier
        self._clock = clock
        self._ttl = timedelta(seconds=ttl_sec)
        self._concerts: dict[str, Concert] = {}
        self._holds: dict[str, SeatHold] = {}
        self._seq = 0

    def hold_seats(self, concert_id: str, user_id: str, seat_ids: list[str]) -> SeatHold:
        if not seat_ids or len(set(seat_ids)) != len(seat_ids):
            raise ValueError("Distinct non-empty seat_ids required")
        concert = self._concerts[concert_id]
        with concert.lock:
            now = self._clock()
            if now >= concert.start_time:
                raise ValueError("Concert already started")
            if any(sid not in concert.seats or not concert.seats[sid].is_free(now) for sid in seat_ids):
                raise ValueError("One or more seats unavailable")
            self._seq += 1
            hid = f"HOLD-{self._seq}"
            exp = now + self._ttl
            total = sum(concert.seats[sid].price_cents for sid in seat_ids)
            for sid in seat_ids:
                s = concert.seats[sid]
                s.status, s.hold_id, s.hold_expires_at = SeatStatus.HELD, hid, exp
            hold = SeatHold(hid, concert_id, user_id, tuple(seat_ids), total, exp)
            self._holds[hid] = hold
            return hold

    def confirm_booking(self, hold_id: str, user_id: str) -> str:
        hold = self._holds[hold_id]
        if hold.user_id != user_id:
            raise PermissionError("Not hold owner")
        concert = self._concerts[hold.concert_id]
        with concert.lock:
            now = self._clock()
            if now >= hold.expires_at or any(concert.seats[s].hold_id != hold_id for s in hold.seat_ids):
                raise ValueError("Hold expired or lost")
        if not self._payment.charge(user_id, hold.total_cents):
            self._release_hold(hold)
            raise RuntimeError("Payment failed")
        with concert.lock:
            now = self._clock()
            if now >= hold.expires_at or any(concert.seats[s].hold_id != hold_id for s in hold.seat_ids):
                self._payment.refund(user_id, hold.total_cents)
                raise ValueError("Hold expired during payment")
            for sid in hold.seat_ids:
                s = concert.seats[sid]
                s.status, s.hold_id, s.hold_expires_at = SeatStatus.BOOKED, None, None
        self._notifier.notify(user_id, f"Confirmed {hold.concert_id}: {hold.seat_ids}")
        return f"BK-{hold_id}"

    def _release_hold(self, hold: SeatHold) -> None:
        concert = self._concerts[hold.concert_id]
        with concert.lock:
            for sid in hold.seat_ids:
                s = concert.seats[sid]
                if s.status == SeatStatus.HELD and s.hold_id == hold.hold_id:
                    s.status, s.hold_id, s.hold_expires_at = SeatStatus.AVAILABLE, None, None
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Stale hold confirmation race:** User A holds `VIP-1` until `t = 300`; advance clock to `t = 301`; User B holds and confirms `VIP-1`; User A calls `confirm_booking(hold_A)` at `t = 302`; assert User A fails and `VIP-1` remains booked by User B.
  - **Concurrent overlapping multi-seat holds:** Thread 1 requests `[A1, A2]` while Thread 2 requests `[A2, A3]`; assert exactly 1 succeeds and the loser leaves zero partial holds behind.
  - **Per-user cap accounting:** User books 3 seats and holds 1 more (4 total -> succeeds); requesting 1 more fails; after the 1-seat hold expires, requesting 1 seat succeeds again.
  - **Payment failure release & waitlist dispatch:** Failed payment immediately frees held seats; canceling a confirmed booking refunds payment and notifies the earliest waitlisted user whose seat count fits.
  - **Duplicate cancel & started-concert guard:** Canceling an already-canceled booking fails without a second refund; canceling at `now >= concert.start_time` is rejected.
