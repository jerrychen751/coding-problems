# Movie Ticket Booking System (BookMyShow) - Interviewer Spec

- **Source:** `lld/systems/todo_movie_booking.py`
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Theater administration: adding, updating, and removing movies, theaters/screens (with seat layouts and seat categories like `NORMAL`, `PREMIUM`, `VIP`), and showtimes.
  - Browsing movies playing across theaters, selecting a movie -> theater -> showtime, and viewing the live seat map (seat IDs, categories, prices, and availability).
  - Two-step booking flow: temporarily holding/locking selected seats for a checkout window (TTL), completing payment through a mockable payment interface to confirm the booking, and canceling bookings.
  - Seat pricing differentiated by seat type (and optionally show base price).
  - Thread-safe concurrent seat selection and booking with zero double-bookings.
- **Out of scope:**
  - Real payment gateways, card tokenization, coupons/promo codes, loyalty points, and food/beverage add-ons.
  - Dynamic surge pricing, graphical seat-map UI rendering, city/geo radius search, and movie reviews/trailers.
  - User authentication/login, email/SMS ticket delivery infrastructure, and external database persistence.

## Opening Prompt (Given Upfront)

Design a movie ticket booking system like BookMyShow where users can browse movies playing across theaters, pick a movie, theater, and show timing, view the seating arrangement with different seat types and prices (such as normal and premium), select seats, pay, and confirm their booking. Theater administrators must be able to add, update, and remove movies, shows, and seating arrangements, and the system must handle concurrent bookings cleanly with real-time seat availability.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Movie:** Unique movie ID, title, duration (minutes), genre/language metadata.
  - **Theater & Screen (Auditorium):** A theater has a unique ID, name, city/location, and one or more screens. Each screen has a fixed physical seat layout (rows and columns / seat IDs like `A1`, `B4`, each with a seat type such as `NORMAL`, `PREMIUM`, `VIP`).
  - **Show (Showtime):** Binds one movie to one screen at a specific `[start_time, end_time)`. Each show instantiates its own independent seat availability and pricing from the screen's layout, so Seat `A1` in the 2:00 PM show is independent of Seat `A1` in the 5:00 PM show.
  - **ShowSeat & Booking:** Each seat in a show has status (`AVAILABLE`, `HELD`, `BOOKED`), price (determined by seat type / show pricing), and optional active hold ownership + expiry. A booking has a unique booking ID, user ID, show ID, seat IDs, total price (integer cents), and status (`CONFIRMED`, `CANCELED`).
- **Core Business Rules & Limits**
  - **Seat hold TTL:** Selecting seats places a temporary hold valid for 5 minutes (configurable TTL) so the user can complete payment without another user grabbing those seats mid-checkout.
  - **All-or-nothing multi-seat booking:** Requesting multiple seats (`[A1, A2, A3]`) succeeds only if every requested seat is currently available; if even one is held or booked, reject the whole request without locking any seats.
  - **Payment confirmation:** Only the user who owns an unexpired hold can confirm it. Payment runs via a mockable payment interface; on success, seats transition `HELD -> BOOKED` and a `CONFIRMED` booking is created; on payment failure, release the hold cleanly back to `AVAILABLE` so other users are not blocked.
  - **Cancellation:** A user can cancel a `CONFIRMED` booking before the show starts (`now < show.start_time`), releasing those seats back to `AVAILABLE` and triggering a refund via the payment interface.
  - **Admin scheduling constraints:** Two shows on the same screen cannot overlap in `[start_time, end_time)`. Admin cannot remove a movie, screen, or show that has active non-canceled bookings (default: reject removal while active bookings exist).
  - **Updating screen layout:** Editing a screen's seating layout affects future shows created on that screen and does not corrupt already-scheduled shows with existing bookings.
- **Exact Boundaries & Edge Cases**
  - **Exact hold expiration boundary:** Use half-open `[created_at, expires_at)` semantics: at `now >= expires_at`, the hold is expired and another user can immediately claim those seats without waiting for any background cleanup.
  - **Stale hold confirmation / expiry race:** If User A's hold expires at `t = 300`, User B holds and books Seat `A1` at `t = 301`, and User A attempts to confirm Hold #1 at `t = 302`, User A's call must fail and never overwrite or release User B's seat.
  - **Booking after show start:** Reject holding or confirming seats once `now >= show.start_time`.
  - **Duplicate or invalid seats:** Reject empty seat requests, duplicate seat IDs in one request, nonexistent seat IDs, or exceeding a reasonable per-booking cap (e.g., max 10 seats per booking if asked).
  - **Show overlap boundary:** Half-open `[start_time, end_time)` on a screen: a show ending at 17:00 and a show starting at 17:00 do not conflict (cleaning buffer can be added if the candidate asks).
  - **Idempotent cancellation:** Canceling an already-canceled booking fails cleanly without issuing a duplicate refund or releasing seats that another user later booked.
- **API, Return Values & Error Contracts**
  - **Discovery:** `list_movies`, `get_shows(movie_id, theater_id=None)`, and `get_seat_map(show_id)` returning live availability (reflecting expired holds accurately on read, as a read-only snapshot).
  - **Booking:** `hold_seats(user_id, show_id, seat_ids)` returns hold ID, locked seat details, total price, and `expires_at`; `confirm_booking(user_id, hold_id, payment_info)` returns the confirmed `Booking`; `cancel_booking(user_id, booking_id)` returns refund amount and updated booking.
  - **Admin CRUD:** Methods to add/update/remove movies, theaters/screens, and shows with clear validation errors on conflicts.
  - **Monetary precision:** Use integer cents for seat prices and booking totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock so hold TTLs, expiry boundaries, and show start checks are deterministic in tests.
  - **Concurrency:** Single-process multithreaded; concurrent holds, confirmations, cancellations, and admin updates for the same show must never double-book or deadlock.
- **Scale & Non-Functional Targets**
  - **Target scale:** Dozens of theaters, hundreds of screens/shows, ~100-500 seats per screen, and thousands of concurrent users hammering a blockbuster premiere show.
  - **Latency expectations:** Seat holding and confirmation should operate per show (so booking Show X never blocks Show Y) and run in O(requested_seats) time.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Locking granularity (per-show vs. per-seat):** If asked whether to lock per show or per individual show-seat, reflect back: "What throughput vs. deadlock tradeoffs do you see when two users simultaneously pick overlapping seat subsets like `[A1, A2]` and `[A2, A1]`?"
- **Hold expiry cleanup:** If asked whether to expire holds lazily on read/write or via a background cleaner thread, ask how each affects correctness at the exact expiration boundary and memory cleanup.
- **Payment outside vs. inside the show lock:** If asked whether to call the payment service while holding the show lock, ask what happens to unrelated users booking other seats in the same blockbuster show while payment takes 2 seconds.
- **Pricing model location:** If asked whether seat prices belong on the `Screen`'s physical seat template or on the `Show` (e.g., matinee vs. evening show), ask how each handles different pricing for morning vs. weekend shows.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Blockbuster surge + payment timeout recovery):** Payment calls now take up to 3 seconds and occasionally time out with unknown status (did the gateway charge or not?). How do you keep the show lock non-blocking during payment and prevent double-charging or double-booking if the user clicks "Pay" twice?
- **Wrench 2 (Auto-suggest contiguous seats + orphan-seat rule):** Users can ask for "4 adjacent seats in the same row", and the theater introduces a rule prohibiting selections that leave a single isolated empty seat next to an already booked seat in a row. How does your seat-map model support both cleanly?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens when User A's 5-minute hold on Seat `B5` expires, User B immediately holds and books `B5`, and then User A's delayed `confirm_booking` request arrives.
- **Level 2 (Constraint or property reminder):** Each seat in a show needs independent state tied to a specific `hold_id` and `expires_at` (never shared across different shows on the same screen), and slow external payment calls should not block other users from locking unrelated seats.
- **Level 3 (Conceptual pivot):** Model `ShowSeat` per show with `(status, hold_id, expires_at)` guarded by a per-show lock; treat `status == HELD and now >= expires_at` as available lazily; perform payment outside the lock using the active `hold_id` as a lease, then re-acquire the lock to verify the hold is still valid and owned before flipping seats to `BOOKED`.
- **Level 4 (Direct rescue):** Give each `Show` its own lock and per-seat state `(status, hold_id, expires_at)`; in `hold_seats`, check all requested seats are `AVAILABLE` (or expired `HELD`) before assigning a fresh `hold_id` and `expires_at = clock.now() + ttl`; in `confirm_booking`, validate hold ownership/expiry under lock, run payment outside (or with an `IN_PROGRESS` / extended check), then re-acquire the lock to verify `seat.hold_id == hold_id` and `now < expires_at` before marking `BOOKED` (and refunding if the hold expired during payment).

## Optimal Clarifying Questions (Candidate Checklist)

- **Seat-level vs. show-level isolation:** "Should each showtime instantiate its own independent seat availability and pricing from a screen's seat layout?" (Default: yes, Seat `A1` in the 2:00 PM show is independent of Seat `A1` in the 5:00 PM show.)
- **Two-step checkout & hold TTL:** "Should booking use a temporary hold with a TTL before payment, and what happens on exact expiry `now == expires_at`?" (Default: yes, 5-minute configurable TTL with half-open `[created_at, expires_at)` expiry.)
- **All-or-nothing multi-seat requests:** "If a user requests `[A1, A2, A3]` and `A3` is already held, do we reject the whole request?" (Default: yes, atomic all-or-nothing with a max of 10 seats per booking.)
- **Payment failure & cancellation boundaries:** "Should failed payment immediately release the hold, and can confirmed bookings be canceled up until `show.start_time`?" (Default: release hold on payment failure; allow cancellation strictly before `show.start_time` with full refund.)
- **Concurrency & clock testability:** "Is this single-process multithreaded in-memory with an injectable clock so hold expiry is deterministic in tests?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
MovieBookingService (1)
  -> movies: dict[str, Movie]
  -> theaters: dict[str, Theater]
  -> shows: dict[str, Show]
  -> holds: dict[str, SeatHold]
  -> bookings: dict[str, Booking]
  -> payment_gateway: PaymentGateway (Protocol)
  -> clock: Callable[[], float]

Theater (1) -> screens: dict[str, Screen]
Screen (1)  -> seat_templates: dict[str, SeatTemplate(seat_id, row, col, seat_type)]
Show (1)    -> movie_id, screen_id, start_time, end_time, lock: Lock
            -> seats: dict[str, ShowSeat(seat_id, seat_type, price_cents, status, hold_id, expires_at)]
SeatHold    -> hold_id, user_id, show_id, seat_ids, total_cents, expires_at, active
Booking     -> booking_id, user_id, show_id, seat_ids, total_cents, status (CONFIRMED|CANCELED)
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 19-file boilerplate:** `lld/solutions/python/movieticketbookingsystem/` splits `City`, `Cinema`, `Screen`, `Seat`, `Show`, `MovieObserver`, `SeatLockManager`, `BookingManager`, `PaymentStrategy`, `PricingStrategy`, and a `Singleton` `MovieBookingService` across 19 files. For a 45-minute Python round, collapse this into one clean module with plain `@dataclass` entities, a `PaymentGateway` `Protocol`, and an instantiable `MovieBookingService`.
- **No Singleton or background reaper thread required:** Injecting `clock` and checking `seat.expires_at <= now` lazily under `show.lock` guarantees exact boundary correctness without flaky sleep-based reaper threads or global Singleton state that breaks test isolation.
- **No separate `SeatLockManager` + `BookingManager` indirection:** Storing `(status, hold_id, expires_at)` directly on `ShowSeat` makes stale-hold guards a single comparison (`seat.hold_id == hold_id`) and prevents lock-table drift.

### Data Structures, Invariants & Complexity

- **Per-show seat map:** `show.seats: dict[str, ShowSeat]` guarded by a per-show `threading.Lock` so concurrent bookings on Show X never block Show Y.
- **Key invariants:**
  - Every `ShowSeat` is effectively `AVAILABLE` iff `status == AVAILABLE` or (`status == HELD` and `now >= expires_at`).
  - Two shows on the same `screen_id` never overlap on `[start_time, end_time)`.
  - `confirm_booking` runs external payment outside `show.lock`, then re-acquires `show.lock` and verifies `seat.status == HELD and seat.hold_id == hold.hold_id and now < hold.expires_at` on every seat before flipping to `BOOKED`; if the lease expired during payment, it immediately refunds and raises.
  - All prices are integer cents (`price_cents > 0`).
- **Complexity:** `hold_seats`, `confirm_booking`, and `cancel_booking` run in O(K) where K is the number of seats in the booking (K <= 10). `get_seat_map(show_id)` is O(S) for S seats on that screen.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import threading
import time
from typing import Callable, Protocol
import uuid


class SeatStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    HELD = "HELD"
    BOOKED = "BOOKED"


class PaymentGateway(Protocol):
    def charge(self, user_id: str, amount_cents: int, idempotency_key: str) -> bool: ...
    def refund(self, user_id: str, amount_cents: int, idempotency_key: str) -> None: ...


@dataclass
class ShowSeat:
    seat_id: str
    seat_type: str
    price_cents: int
    status: SeatStatus = SeatStatus.AVAILABLE
    hold_id: str | None = None
    expires_at: float = 0.0


@dataclass(frozen=True)
class SeatHold:
    hold_id: str
    user_id: str
    show_id: str
    seat_ids: tuple[str, ...]
    total_cents: int
    expires_at: float


class Show:
    def __init__(self, show_id: str, movie_id: str, screen_id: str, start_time: float, end_time: float, seats: dict[str, ShowSeat]) -> None:
        self.show_id, self.movie_id, self.screen_id = show_id, movie_id, screen_id
        self.start_time, self.end_time = start_time, end_time
        self.seats = seats
        self.lock = threading.Lock()


class MovieBookingService:
    def __init__(self, payment_gateway: PaymentGateway, clock: Callable[[], float] = time.monotonic, hold_ttl_sec: float = 300.0) -> None:
        self._payment = payment_gateway
        self._clock = clock
        self._hold_ttl = hold_ttl_sec
        self._shows: dict[str, Show] = {}
        self._holds: dict[str, SeatHold] = {}

    def hold_seats(self, user_id: str, show_id: str, seat_ids: list[str]) -> SeatHold:
        if not seat_ids or len(set(seat_ids)) != len(seat_ids) or len(seat_ids) > 10:
            raise ValueError("Invalid seat selection")
        show = self._shows[show_id]
        now = self._clock()
        if now >= show.start_time:
            raise ValueError("Show already started")
        with show.lock:
            for sid in seat_ids:
                seat = show.seats[sid]
                if seat.status == SeatStatus.BOOKED or (seat.status == SeatStatus.HELD and now < seat.expires_at):
                    raise ValueError(f"Seat {sid} unavailable")
            hold_id = str(uuid.uuid4())
            expires_at = now + self._hold_ttl
            total = 0
            for sid in seat_ids:
                seat = show.seats[sid]
                seat.status, seat.hold_id, seat.expires_at = SeatStatus.HELD, hold_id, expires_at
                total += seat.price_cents
        hold = SeatHold(hold_id, user_id, show_id, tuple(seat_ids), total, expires_at)
        self._holds[hold_id] = hold
        return hold
```

### Must-Pass Verification & Edge-Case Tests

- **All-or-nothing multi-seat conflict:** User A holds `["A1"]`; User B requests `["A2", "A1"]` -> raises error and leaves `"A2"` `AVAILABLE`.
- **Exact half-open expiry & stale confirmation race:** User A holds `"A1"` at `t=0` (`ttl=300`); at `t=300`, User B holds and confirms `"A1"`; at `t=301`, User A calls `confirm_booking` on Hold 1 -> fails without overwriting User B's `BOOKED` seat.
- **Payment failure releases hold cleanly:** Mock payment gateway returns `False` on `confirm_booking` -> hold is released and seats immediately become `AVAILABLE` again.
- **Cancellation before vs. after show start:** Canceling a confirmed booking at `start_time - 1` succeeds, refunds once, and frees seats; canceling a second time or at `start_time` fails without duplicate refund.
- **Concurrent double-book stress test:** 20 threads simultaneously call `hold_seats` for overlapping subsets `["A1", "A2"]` and `["A2", "A1"]` -> at most one thread succeeds, zero deadlocks, zero double-bookings.
