# Car Rental System - Interviewer Spec

- **Source:** lld/systems/todo_car_rental.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Fleet catalog of cars with make, model, year, license plate, car type/category, daily rental rate, and operational status.
  - Customer records with name, contact info, and driver's license number.
  - Searching available cars by date range, car type, and daily price range.
  - Creating, modifying (dates or car), and canceling reservations, with overlap detection and availability updates.
  - Mockable payment processing interface for reservation charges and refunds.
  - Concurrency safety so the same car cannot be double-booked for overlapping dates.
- **Out of scope:**
  - Multi-branch pickup/drop-off logistics and fleet transfers (good mid-round wrench).
  - Real payment gateways, security deposit pre-authorizations, and taxes/insurance upsells.
  - Physical check-out/check-in damage inspection photos, mileage overage billing, and GPS tracking.
  - Authentication, UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design a car rental system that lets customers browse and search available cars by criteria such as car type, price range, and availability for specific dates, and create, modify, or cancel reservations. Each car tracks make, model, year, license plate, and daily rate; customers have name, contact details, and driver's license info. The system must track availability, process reservation payments, and handle concurrent reservations consistently.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Car granularity:** Customers reserve a specific physical car (identified by license plate or car ID), not an interchangeable class pool (pool-based allocation can be discussed as an extension).
  - **Car attributes:** Car ID, license plate (unique), make, model, year, car type (e.g., `SEDAN`, `SUV`, `COMPACT`, `TRUCK`), daily rate, and maintenance status (`AVAILABLE`, `MAINTENANCE`, `RETIRED`).
  - **Customer:** Unique customer ID, name, email/phone, and unique driver's license number.
  - **Reservation:** Reservation ID, customer ID, car ID, start date, end date, total price, status (`CONFIRMED`, `CANCELED`, `COMPLETED`), and payment record reference.
- **Core Business Rules & Limits**
  - **Date interval semantics:** Reservations are booked by calendar date using half-open `[start_date, end_date)` semantics (e.g., May 1 to May 4 is 3 rental days, and another customer can reserve May 4 to May 6 with no overlap).
  - **Minimum and maximum rental duration:** Minimum 1 day (`end_date > start_date`); maximum 30 days per reservation.
  - **Pricing:** `total_price = (end_date - start_date).days * car.daily_rate`.
  - **Payment flow:** Payment is charged at booking time in integer cents through a stubbed payment processor; if payment fails, the reservation is not created and the car remains free for those dates.
  - **Modification:** Modifying a reservation's dates or car must check availability ignoring the reservation's own current slot, recalculate the total price, and charge/refund the difference atomically. If modification fails, the original reservation remains intact.
  - **Cancellation policy:** Free full refund if canceled strictly before `start_date`; cancellations on or after `start_date` (`today >= start_date`) are rejected.
  - **Maintenance status:** Cars in `MAINTENANCE` or `RETIRED` do not appear in availability searches and cannot accept new reservations.
- **Exact Boundaries & Edge Cases**
  - **Back-to-back bookings:** Because intervals are `[start_date, end_date)`, reservation A `[May 1, May 4)` and reservation B `[May 4, May 7)` do not conflict.
  - **Past start dates:** Reject creating or modifying a reservation with `start_date < current_date`.
  - **Overlapping reservation for same customer:** A customer is allowed to hold multiple reservations (e.g., booking for family/colleagues) unless they book the exact same car for overlapping dates, which is blocked by car overlap.
  - **Duplicate license plate:** Adding a car with an existing license plate must be rejected.
  - **Modifying a canceled/completed reservation:** Rejected cleanly with an invalid-state error.
  - **Search price range:** Inclusive `[min_price, max_price]` on the car's daily rate; omitted filters act as no-ops.
- **API, Return Values & Error Contracts**
  - **Search:** Returns available cars matching all provided filters; empty collection when none match.
  - **Create/modify reservation:** Returns the confirmed/updated reservation with calculated total price; raises a clear domain error (or returns a structured error) on overlap conflict, invalid date range, unknown ID, or payment failure.
  - **Cancel reservation:** Returns the refund amount and updated canceled reservation; canceling an already-canceled reservation fails cleanly without double-refunding.
  - **Monetary precision:** Use integer cents or fixed-precision Decimal for daily rates and totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a date/clock provider so past-date validation and cancellation cutoffs are deterministic in tests.
  - **Concurrency:** Single-process multithreaded; concurrent bookings or modifications targeting the same car (or swapping between two cars) must never double-book or deadlock.
- **Scale & Non-Functional Targets**
  - **Target scale:** Hundreds to a few thousand cars, tens of thousands of historical/active reservations in memory.
  - **Latency expectations:** Checking availability for a car should only inspect active future reservations for that car, not every canceled historical record across the whole fleet.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Overlap detection representation:** If asked how to store and check date intervals per car, reflect back: "What are the tradeoffs between a simple per-car active reservation scan and a sorted or indexed interval structure at this fleet size?"
- **Car status vs. schedule:** If asked whether `Car.status = BOOKED` is enough to track availability, ask how future reservations work when a car is free today but booked next week.
- **Modifying across two cars atomically:** If asked how to lock and update when switching from Car A to Car B, ask what deadlock or partial-failure risks appear and how they would prevent them.
- **Payment abstraction:** If asked how to plug in multiple payment methods (card, cash, wallet), ask what minimal interface gives clean testability without unnecessary classes.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Category-level booking instead of specific car):** Product wants customers to book a car category (e.g., "any SUV") for a date window, with the specific vehicle assigned only at pickup. How does your availability check change when reservations aren't pinned to a single license plate yet?
- **Wrench 2 (Multi-branch locations and late returns):** The company expands to multiple pickup/drop-off branches, and a customer returns a car 1 day late into another customer's upcoming reservation window. How do you detect the conflict and protect downstream bookings?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** If you store a single boolean `is_available` on `Car`, what happens when Customer A books the car for next Friday and Customer B tries to search for tomorrow?
- **Level 2 (Constraint or property reminder):** Availability is a property of a car over a specific `[start_date, end_date)` window, not a single global flag on the car.
- **Level 3 (Conceptual pivot):** Separate operational car status (`AVAILABLE` vs `MAINTENANCE`) from date-window scheduling by tracking active reservation intervals per car and checking interval overlap (`a.start < b.end and b.start < a.end`).
- **Level 4 (Direct rescue):** Give each car its own lock and collection of active reservations; check `new_start < existing.end and existing.start < new_end` under the lock (excluding the reservation's own ID on modification), acquire car locks in sorted car-ID order when switching cars, and roll back state if payment fails.

## Optimal Clarifying Questions (Candidate Checklist)

- **Specific physical car vs. category pool:** "Does a reservation pin a specific car (license plate / car ID) or just decrement a category pool?" -> Default: specific physical car pinned at booking time.
- **Date interval semantics and limits:** "Are rental windows half-open `[start_date, end_date)` so back-to-back May 1-4 and May 4-6 bookings do not collide, and what are min/max rental days?" -> Default: half-open `[start_date, end_date)`, 1 to 30 days.
- **Modification atomicity and pricing delta:** "When a customer changes dates or switches cars, must it be atomic (no dropped original booking on failure) and charge/refund the price difference?" -> Default: yes, atomic swap excluding self-overlap, charging or refunding the exact cent delta.
- **Cancellation cutoff and refunds:** "Until when can a customer cancel for a refund?" -> Default: free full refund strictly before `start_date`; rejected on or after `start_date`.
- **Operational car status vs. calendar bookings:** "How does `MAINTENANCE`/`RETIRED` differ from a car having future bookings?" -> Default: operational status governs whether the car can be searched or newly booked; future bookings live as date intervals per car.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `CarType(Enum)`: `COMPACT`, `SEDAN`, `SUV`, `TRUCK`; `CarStatus(Enum)`: `AVAILABLE`, `MAINTENANCE`, `RETIRED`; `ReservationStatus(Enum)`: `CONFIRMED`, `CANCELED`, `COMPLETED`.
  - `Car`: `car_id: str`, `license_plate: str`, `make: str`, `model: str`, `year: int`, `car_type: CarType`, `daily_rate_cents: int`, `status: CarStatus`, `active_reservations: dict[str, Reservation]` (`1 -> *` reference), `lock: Lock`.
  - `Customer`: `customer_id: str`, `name: str`, `contact: str`, `driver_license: str`.
  - `Reservation`: `reservation_id: str`, `customer_id: str`, `car_id: str`, `start_date: date`, `end_date: date`, `total_cents: int`, `status: ReservationStatus`.
  - `PaymentGateway(Protocol)`: `charge(customer_id: str, amount_cents: int) -> bool`, `refund(customer_id: str, amount_cents: int) -> bool`.
  - `CarRentalSystem`: owns `cars: dict[str, Car]` (`1 -> *`), `plates: set[str]`, `customers: dict[str, Customer]` (`1 -> *`), `reservations: dict[str, Reservation]` (`1 -> *`), `payment: PaymentGateway`, `today_fn: Callable[[], date]`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/carrentalsystem/`) makes `RentalSystem` a global `Singleton`, puts a single boolean `is_available` on `Car` (which breaks future-date search and back-to-back rentals), creates separate files for dummy `CreditCardPaymentProcessor` and `PayPalPaymentProcessor` stubs, and lacks reservation modification with two-car lock ordering.
  - For a 45-minute Python interview, drop the Singleton and separate payment files in favor of one injectable `PaymentGateway` protocol, separate operational `CarStatus` from per-car active `[start_date, end_date)` windows, and lock cars in sorted `car_id` order when modifying across cars.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `cars: dict[str, Car]`, `plates: set[str]` (unique license-plate enforcement), `reservations: dict[str, Reservation]`, and `car.active_reservations: dict[str, Reservation]` holding only `CONFIRMED` reservations for that car.
  - Key invariants: for any car, no two `CONFIRMED` reservations overlap (`a.start_date < b.end_date and b.start_date < a.end_date`); every reservation satisfies `1 <= (end_date - start_date).days <= 30`; `total_cents` is stored in integer cents; canceled reservations are removed from `car.active_reservations` and cannot be refunded twice.
  - Concurrency boundary: per-car `Lock` serializes overlap checks and reservation insertions/removals for that car. Cross-car `modify_reservation` locks `[old_car, new_car]` in sorted `car_id` order to prevent deadlock.
  - Complexity: `create_reservation` O(R_car) where `R_car` is active upcoming bookings on that car; `search_cars` O(C * R_car_avg); `cancel_reservation` O(1).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

class CarType(Enum):
    COMPACT = "compact"
    SEDAN = "sedan"
    SUV = "suv"
    TRUCK = "truck"

class CarStatus(Enum):
    AVAILABLE = "available"
    MAINTENANCE = "maintenance"
    RETIRED = "retired"

class ReservationStatus(Enum):
    CONFIRMED = "confirmed"
    CANCELED = "canceled"

@dataclass
class Reservation:
    reservation_id: str
    customer_id: str
    car_id: str
    start_date: date
    end_date: date
    total_cents: int
    status: ReservationStatus = ReservationStatus.CONFIRMED

@dataclass
class Car:
    car_id: str
    license_plate: str
    car_type: CarType
    daily_rate_cents: int
    status: CarStatus = CarStatus.AVAILABLE
    active_reservations: dict[str, Reservation] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock, repr=False)

    def has_overlap(self, start: date, end: date, ignore_res_id: str | None = None) -> bool:
        for rid, r in self.active_reservations.items():
            if rid != ignore_res_id and start < r.end_date and r.start_date < end:
                return True
        return False

class PaymentGateway(Protocol):
    def charge(self, customer_id: str, amount_cents: int) -> bool: ...
    def refund(self, customer_id: str, amount_cents: int) -> bool: ...

class CarRentalSystem:
    def __init__(self, payment: PaymentGateway, today_fn: Callable[[], date]) -> None:
        self._payment = payment
        self._today = today_fn
        self._cars: dict[str, Car] = {}
        self._reservations: dict[str, Reservation] = {}
        self._seq = 0

    def _validate_dates(self, start: date, end: date) -> int:
        days = (end - start).days
        if start < self._today() or days < 1 or days > 30:
            raise ValueError("Invalid rental window")
        return days

    def create_reservation(self, customer_id: str, car_id: str, start: date, end: date) -> Reservation:
        days = self._validate_dates(start, end)
        car = self._cars[car_id]
        with car.lock:
            if car.status != CarStatus.AVAILABLE or car.has_overlap(start, end):
                raise ValueError("Car unavailable for dates")
            total = days * car.daily_rate_cents
            if not self._payment.charge(customer_id, total):
                raise RuntimeError("Payment failed")
            self._seq += 1
            res = Reservation(f"RES-{self._seq}", customer_id, car_id, start, end, total)
            car.active_reservations[res.reservation_id] = res
            self._reservations[res.reservation_id] = res
            return res

    def modify_reservation(self, res_id: str, new_car_id: str, new_start: date, new_end: date) -> tuple[Reservation, int]:
        days = self._validate_dates(new_start, new_end)
        res = self._reservations[res_id]
        if res.status != ReservationStatus.CONFIRMED:
            raise ValueError("Reservation not active")
        car_ids = sorted({res.car_id, new_car_id})
        first, second = self._cars[car_ids[0]], self._cars[car_ids[-1]]
        with first.lock:
            with (second.lock if second is not first else Lock()):
                old_car, new_car = self._cars[res.car_id], self._cars[new_car_id]
                if new_car.status != CarStatus.AVAILABLE or new_car.has_overlap(new_start, new_end, ignore_res_id=res_id):
                    raise ValueError("Target car/dates unavailable")
                new_total = days * new_car.daily_rate_cents
                delta = new_total - res.total_cents
                if delta > 0 and not self._payment.charge(res.customer_id, delta):
                    raise RuntimeError("Delta charge failed")
                if delta < 0:
                    self._payment.refund(res.customer_id, -delta)
                old_car.active_reservations.pop(res_id, None)
                res.car_id, res.start_date, res.end_date, res.total_cents = new_car_id, new_start, new_end, new_total
                new_car.active_reservations[res_id] = res
                return res, delta

    def cancel_reservation(self, res_id: str) -> int:
        res = self._reservations[res_id]
        car = self._cars[res.car_id]
        with car.lock:
            if res.status != ReservationStatus.CONFIRMED or self._today() >= res.start_date:
                raise ValueError("Cannot cancel reservation")
            res.status = ReservationStatus.CANCELED
            car.active_reservations.pop(res_id, None)
        self._payment.refund(res.customer_id, res.total_cents)
        return res.total_cents
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Back-to-back boundary:** Reserve `[May 1, May 4)` and `[May 4, May 7)` on the same car (both succeed); reserve `[May 3, May 5)` (rejected as overlap).
  - **Concurrent double-book race:** 8 threads simultaneously reserve the same car for `[May 10, May 15)`; assert exactly 1 succeeds and 7 fail without charging.
  - **Self-overlap during date extension:** Extend an existing `[May 1, May 4)` reservation on the same car to `[May 1, May 6)`; assert it succeeds rather than colliding with itself, and charges only the 2-day delta.
  - **Bidirectional car swap deadlock check:** Concurrently modify Res1 from `CarA -> CarB` and Res2 from `CarB -> CarA`; assert zero deadlocks and intact state on failure.
  - **Cancellation cutoff & duplicate cancel:** Cancel on `start_date` (rejected); cancel strictly before `start_date` (full refund and car immediately re-bookable); second cancel fails cleanly.
