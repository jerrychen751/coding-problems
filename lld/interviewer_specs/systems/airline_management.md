# Airline Management System - Interviewer Spec

- **Source:** lld/systems/todo_airline_management.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Flight schedule management (flights with origin, destination, departure/arrival times, assigned aircraft, and assigned crew).
  - Searching scheduled flights by origin, destination, and travel date.
  - Passenger profiles with basic baggage metadata, seat selection, booking creation, cancellation, refund calculation, and flight rebooking/changes.
  - Role checks distinguishing passengers, airline staff, and admins via a simple caller role parameter.
  - Thread-safe concurrent seat booking and schedule updates inside a single process.
- **Out of scope:**
  - Multi-leg connecting itineraries, layover routing, and codeshare partner airlines.
  - Real payment gateway integration, PCI handling, and dynamic fare pricing engines.
  - Real authentication, passwords, OAuth/JWT tokens, and UI screens.
  - Frequent-flyer loyalty programs, automated baggage carousel tracking, and database persistence.

## Opening Prompt (Given Upfront)

Design an airline management system that lets users search flights by source, destination, and date, book flights with seat selection and payment, and handle cancellations, refunds, and flight changes. The system must also manage flight schedules, aircraft and crew assignments, passenger details including baggage, and different user roles (passengers, airline staff, administrators), while maintaining consistency under concurrent access and staying extensible.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Flight vs. scheduled instance:** A flight record represents a single scheduled departure on a specific date and time (e.g., AA101 on 2026-05-01), with its own seat inventory.
  - **Seats and classes:** Each aircraft defines a fixed set of named seats (e.g., 1A, 12C) with a cabin class (economy, business, first) and base price; seats are copied/instantiated per scheduled flight.
  - **Passengers and bookings:** One booking can include one or more passengers on the same flight, each assigned a distinct seat.
  - **Baggage:** Track baggage per passenger on a booking as a bag count and total weight (kg), subject to an allowance limit.
  - **Crew and aircraft:** An aircraft has a tail number, model, and seat layout; crew members have an ID, name, and role (pilot, co-pilot, flight attendant).
- **Core Business Rules & Limits**
  - **Role permissions:** Only admins can add/cancel flights and assign aircraft or crew; airline staff can view manifests and assist bookings/changes; passengers can search and manage their own bookings.
  - **Seat reservation:** A seat on a flight can belong to at most one active booking at a time; once canceled, the seat becomes available immediately.
  - **Payment:** Payment is processed through a mockable payment interface that succeeds or fails synchronously; a booking is confirmed only if payment succeeds.
  - **Cancellation and refunds:** Full refund if canceled at least 24 hours before departure; 50% refund if canceled less than 24 hours before departure; no refund after departure.
  - **Flight changes:** Changing a booking to another flight requires seat availability on the target flight, releases the old seat(s), and charges or refunds the fare difference atomically.
  - **Crew and aircraft conflicts:** The same aircraft or crew member cannot be assigned to two overlapping flights.
- **Exact Boundaries & Edge Cases**
  - **Search date matching:** Date search matches flights whose scheduled departure date equals the requested calendar date (UTC), excluding canceled or already-departed flights.
  - **Cancellation cutoff boundary:** Exactly 24 hours before departure (`departure_time - now >= 24 hours`) qualifies for a full refund; `now >= departure_time` rejects cancellation.
  - **Multi-passenger booking failure:** All-or-nothing; if any requested seat is unavailable or payment fails, no seats in that request are held or booked.
  - **Flight cancellation by admin:** Canceling a flight transitions all active bookings on that flight to canceled with a 100% refund regardless of departure time.
  - **Baggage limit:** Per-passenger baggage weight limit is 23 kg; any booking exceeding 23 kg for a passenger is rejected cleanly in v1.
  - **Monetary precision:** Represent all seat fares, totals, and refunds in integer cents to prevent floating-point rounding drift.
  - **Invalid inputs:** Unknown flight ID, nonexistent seat ID, duplicate seat in one request, or unauthorized role must fail cleanly without mutating state.
- **API, Return Values & Error Contracts**
  - **Booking result:** Return a booking confirmation object with booking ID, flight ID, assigned seats, total fare, and status; raise a clear domain error (or return a structured failure) on unavailable seat, payment failure, or authorization error.
  - **Refund and change results:** Return the refund amount or net fare delta so callers can verify billing outcomes.
  - **Search results:** Return matching flights with current available seat counts; empty result returns an empty collection, not an error.
  - **Idempotency:** Duplicate cancellation of an already-canceled booking should fail cleanly (or return a no-op error) without issuing a second refund.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only; no external database required.
  - **Time handling:** Accept an injectable clock or explicit current timestamp so refund cutoffs and departure checks are deterministic in tests.
  - **Concurrency:** Single-process multithreaded access; two concurrent users booking the same seat must result in exactly one success and one clean failure, and concurrent flight changes must not deadlock.
- **Scale & Non-Functional Targets**
  - **Target scale:** Thousands of scheduled flights, hundreds of aircraft and crew, up to ~300 seats per flight, and tens of thousands of bookings in memory.
  - **Latency expectations:** Flight search, seat lookup, and booking confirmation should complete in milliseconds without scanning every historical booking.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Seat-lock granularity:** If asked whether to lock the whole airline system, per-flight, or per-seat, reflect back: "What concurrency bottlenecks or deadlock risks do you see with each locking level, and which would you pick?"
- **Payment and refund abstraction:** If asked how to structure payment methods or refund policies, ask how they would keep billing logic extensible without over-engineering for v1.
- **Flight-change atomicity:** If asked whether a flight change should cancel-then-book or update in place, ask what happens if the target flight fails mid-operation and what tradeoff they prefer.
- **Search indexing:** If asked how to organize flights for fast route/date lookup, ask what access patterns dominate and what tradeoffs they see between simplicity and query speed.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Timed seat holds before payment):** Payments can now take up to 5 minutes to complete. Users should hold chosen seats for 5 minutes during checkout, and unconfirmed holds must expire so other passengers can book them without breaking active checkouts.
- **Wrench 2 (Aircraft swap with different layout):** Operations needs to swap a flight's assigned aircraft to a smaller or differently laid-out plane after some passengers have already booked. How does the system detect impacted seats and handle re-accommodation safely?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Walk through what happens when two passengers try to change flights in opposite directions (Flight A -> Flight B and Flight B -> Flight A) at the same time.
- **Level 2 (Constraint or property reminder):** Booking, payment failure, and flight change all touch seat inventory across one or two flights; what invariants must hold if any step halfway through fails?
- **Level 3 (Conceptual pivot):** Separate flight-level seat inventory state transitions from payment processing and role checks, and enforce a consistent lock ordering whenever an operation spans two flights.
- **Level 4 (Direct rescue):** Keep a per-flight lock, validate seat availability and reserve inside the lock, order locks by flight ID for flight changes, roll back seat reservations if payment fails, and mark bookings with explicit statuses (`CONFIRMED`, `CANCELED`) so duplicate cancellations cannot double-refund.

## Optimal Clarifying Questions (Candidate Checklist)

- **Flight identity vs. recurring schedule:** "Does a flight record represent one dated departure (e.g., AA101 on May 1) with its own seat map, or a recurring route template?" -> Default: single dated departure instance with its own copied seat map.
- **Multi-passenger bookings and failure atomicity:** "Can one booking include multiple passengers/seats on the same flight, and is it all-or-nothing if one seat is taken or payment fails?" -> Default: multi-passenger single-flight bookings, strictly all-or-nothing.
- **Cancellation and flight-change billing rules:** "What is the exact refund cutoff before departure, and how should fare differences work when changing to a new flight?" -> Default: 100% refund at `>= 24h`, 50% under `24h`, rejected at/after departure; flight changes atomically swap seats and settle the net fare delta.
- **Crew and aircraft scheduling conflicts:** "Should the system block assigning the same aircraft or crew member to overlapping flights?" -> Default: yes, reject any time-overlapping assignment (`a.dep < b.arr and b.dep < a.arr`).
- **Role permissions and auth scope:** "Do we need full login/JWT auth, or is passing a caller role (`PASSENGER`, `STAFF`, `ADMIN`) sufficient for authorization checks?" -> Default: caller role parameter enforcing admin/staff/passenger boundaries.
- **Concurrency and external dependencies:** "Is this single-process multithreaded in memory with an injectable clock and mockable payment interface?" -> Default: yes, in-memory with per-flight locking and deterministic clock/payment hooks.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `Role(Enum)`: `PASSENGER`, `STAFF`, `ADMIN`; `CabinClass(Enum)`: `ECONOMY`, `BUSINESS`, `FIRST`; `SeatStatus(Enum)`: `AVAILABLE`, `BOOKED`; `BookingStatus(Enum)`: `CONFIRMED`, `CANCELED`; `FlightStatus(Enum)`: `SCHEDULED`, `CANCELED`.
  - `Aircraft`: `tail_number: str`, `model: str`, `seat_layout: dict[str, tuple[CabinClass, int]]` (seat_id -> cabin + base_price_cents).
  - `CrewMember`: `crew_id: str`, `name: str`, `crew_role: str`.
  - `Seat`: `seat_id: str`, `cabin: CabinClass`, `price_cents: int`, `status: SeatStatus`.
  - `Flight`: `flight_id: str`, `origin: str`, `destination: str`, `departure_utc: datetime`, `arrival_utc: datetime`, `aircraft_tail: str`, `crew_ids: set[str]`, `status: FlightStatus`, `seats: dict[str, Seat]` (composition `1 -> *`), `_lock: RLock`.
  - `PassengerAssignment`: `passenger_id: str`, `name: str`, `seat_id: str`, `bag_count: int`, `bag_weight_kg: float`.
  - `Booking`: `booking_id: str`, `owner_id: str`, `flight_id: str`, `assignments: tuple[PassengerAssignment, ...]`, `total_cents: int`, `status: BookingStatus`.
  - `PaymentGateway(Protocol)`: `charge(owner_id, amount_cents) -> bool`, `refund(owner_id, amount_cents) -> bool`.
  - `AirlineSystem`: owns `aircraft: dict[str, Aircraft]`, `crew: dict[str, CrewMember]`, `flights: dict[str, Flight]` (`1 -> *`), `route_date_index: dict[tuple[str, str, date], list[str]]`, `bookings: dict[str, Booking]` (`1 -> *`), `payment: PaymentGateway`, `clock: Callable[[], datetime]`, `_schedule_lock: Lock`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/airlinemanagementsystem/`) splits trivial dataclasses across 12 files, turns both `BookingManager` and `PaymentProcessor` into global `Singleton`s (which breaks parallel unit tests), adds a separate `FlightSearch` class around a single list filter, and omits crew/aircraft overlap checks and deadlock-safe flight changes.
  - For a 45-minute Python round, collapse into one cohesive `AirlineSystem` service with lightweight `@dataclass` entities, constructor-injected `PaymentGateway` and `clock`, and direct route-date indexing rather than extra manager/singleton layers.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `flights: dict[str, Flight]`, `route_date_index: dict[(origin, dest, dep_date), list[str]]`, `flight.seats: dict[str, Seat]`, `bookings: dict[str, Booking]`, plus `aircraft_flights` / `crew_flights` lists for overlap checks under `_schedule_lock`.
  - Key invariants: each seat on a flight belongs to at most one `CONFIRMED` booking; no aircraft or crew member has overlapping `SCHEDULED` flights; every passenger's baggage is `<= 23 kg`; canceling a `CANCELED` booking never double-refunds.
  - Concurrency boundary: `_schedule_lock` guards flight creation and aircraft/crew overlap checks; each `Flight` has its own lock for seat reservations; `change_flight` acquires locks on `sorted({old_flight_id, new_flight_id})` to prevent AB-BA deadlocks; payment calls run with compensating rollback if they fail.
  - Complexity: `search_flights` O(K) over flights on `(origin, dest, date)`; `book_flight` O(S) in requested seats; `cancel_booking` O(S); `assign_aircraft`/`assign_crew` O(F_assigned) for that asset.
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

class Role(Enum):
    PASSENGER = "passenger"
    STAFF = "staff"
    ADMIN = "admin"

class BookingStatus(Enum):
    CONFIRMED = "confirmed"
    CANCELED = "canceled"

@dataclass
class Seat:
    seat_id: str
    price_cents: int
    booked: bool = False

@dataclass
class Flight:
    flight_id: str
    origin: str
    destination: str
    departure_utc: datetime
    arrival_utc: datetime
    seats: dict[str, Seat]
    canceled: bool = False
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass
class Booking:
    booking_id: str
    owner_id: str
    flight_id: str
    seat_ids: tuple[str, ...]
    total_cents: int
    status: BookingStatus = BookingStatus.CONFIRMED

class PaymentGateway(Protocol):
    def charge(self, owner_id: str, amount_cents: int) -> bool: ...
    def refund(self, owner_id: str, amount_cents: int) -> bool: ...

class AirlineSystem:
    def __init__(self, payment: PaymentGateway, clock: Callable[[], datetime]) -> None:
        self._payment = payment
        self._clock = clock
        self._flights: dict[str, Flight] = {}
        self._by_route: dict[tuple[str, str, date], list[str]] = {}
        self._bookings: dict[str, Booking] = {}
        self._seq = 0

    def book_flight(self, owner_id: str, flight_id: str, seat_ids: list[str]) -> Booking:
        if not seat_ids or len(set(seat_ids)) != len(seat_ids):
            raise ValueError("Seat list must be non-empty and distinct")
        flight = self._flights[flight_id]
        with flight.lock:
            if flight.canceled or self._clock() >= flight.departure_utc:
                raise ValueError("Flight unavailable")
            if any(sid not in flight.seats or flight.seats[sid].booked for sid in seat_ids):
                raise ValueError("One or more seats unavailable")
            total = sum(flight.seats[sid].price_cents for sid in seat_ids)
            for sid in seat_ids:
                flight.seats[sid].booked = True
        if not self._payment.charge(owner_id, total):
            with flight.lock:
                for sid in seat_ids:
                    flight.seats[sid].booked = False
            raise RuntimeError("Payment failed")
        self._seq += 1
        booking = Booking(f"BK-{self._seq}", owner_id, flight_id, tuple(seat_ids), total)
        self._bookings[booking.booking_id] = booking
        return booking

    def change_flight(self, booking_id: str, target_flight_id: str, new_seats: list[str]) -> tuple[Booking, int]:
        booking = self._bookings[booking_id]
        if booking.status != BookingStatus.CONFIRMED:
            raise ValueError("Booking not active")
        f_ids = sorted({booking.flight_id, target_flight_id})
        first, second = self._flights[f_ids[0]], self._flights[f_ids[-1]]
        with first.lock:
            with (second.lock if second is not first else Lock()):
                old_f, new_f = self._flights[booking.flight_id], self._flights[target_flight_id]
                if new_f.canceled or self._clock() >= new_f.departure_utc:
                    raise ValueError("Target flight unavailable")
                if any(s not in new_f.seats or new_f.seats[s].booked for s in new_seats):
                    raise ValueError("Target seats unavailable")
                new_total = sum(new_f.seats[s].price_cents for s in new_seats)
                delta = new_total - booking.total_cents
                if delta > 0 and not self._payment.charge(booking.owner_id, delta):
                    raise RuntimeError("Delta payment failed")
                if delta < 0:
                    self._payment.refund(booking.owner_id, -delta)
                for s in booking.seat_ids:
                    old_f.seats[s].booked = False
                for s in new_seats:
                    new_f.seats[s].booked = True
                booking.flight_id = target_flight_id
                booking.seat_ids = tuple(new_seats)
                booking.total_cents = new_total
                return booking, delta

    def cancel_booking(self, booking_id: str) -> int:
        booking = self._bookings[booking_id]
        flight = self._flights[booking.flight_id]
        with flight.lock:
            if booking.status != BookingStatus.CONFIRMED:
                raise ValueError("Already canceled")
            now = self._clock()
            if now >= flight.departure_utc:
                raise ValueError("Cannot cancel after departure")
            refund = booking.total_cents if (flight.departure_utc - now) >= timedelta(hours=24) else booking.total_cents // 2
            booking.status = BookingStatus.CANCELED
            for s in booking.seat_ids:
                flight.seats[s].booked = False
        self._payment.refund(booking.owner_id, refund)
        return refund
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Concurrent same-seat race:** Launch 10 threads booking seat `12A` on the same flight simultaneously; assert exactly 1 succeeds and 9 raise unavailable without charging.
  - **Multi-passenger all-or-nothing + payment rollback:** Request `[12A, 12B]` when `12B` is booked (assert `12A` stays free), and request `[12A, 12C]` with a failing `PaymentGateway` (assert both seats revert to available).
  - **Bidirectional flight-change deadlock check:** Run concurrent threads changing bookings `F1 -> F2` and `F2 -> F1` simultaneously; assert zero deadlocks and exact seat counts on both flights.
  - **Refund boundary & duplicate cancel:** Cancel at `departure - 24h` (100% refund), at `departure - 23h59m` (50% refund), at `departure` (rejected), and repeat cancel on a canceled booking (rejected, no second refund).
  - **Admin flight cancellation & role guard:** Non-admin calling `add_flight`/`cancel_flight` fails; admin canceling a flight with active bookings issues 100% refunds even within 2 hours of departure.
