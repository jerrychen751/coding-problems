# Hotel Management System - Interviewer Spec

- **Source:** lld/systems/todo_hotel_management.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Single hotel property with rooms categorized by room type (`SINGLE`, `DOUBLE`, `DELUXE`, `SUITE`), each with room number, nightly rate, and operational status.
  - Searching available rooms by date range and room type, creating/modifying/canceling reservations.
  - Guest profile management and staff front-desk workflows: check-in (assigning/occupying the room), check-out (releasing room, generating final bill/invoice), and recording payments across multiple payment methods (cash, credit card, online).
  - Basic management reporting: current occupancy rate and total revenue over a date range.
  - Thread-safe concurrent bookings preventing overlapping reservations on the same room.
- **Out of scope:**
  - Multi-property hotel chains, loyalty point tiers, third-party OTA channel sync (Expedia/Booking.com), and physical keycard encoders.
  - Real payment gateways/POS terminals, dynamic seasonal surge pricing (good mid-round wrench), and room service/minibar inventory.
  - Automated housekeeping shift scheduling (good mid-round wrench), authentication, UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design a hotel management system that lets guests book rooms across room types (single, double, deluxe, suite), check in, and check out. The system must track room availability and reservation status, allow hotel staff to manage guest information, room assignments, and billing across multiple payment methods (cash, credit card, online), provide basic reporting/analytics for management, and remain consistent and scalable under concurrent bookings.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Property & Rooms:** Single hotel with numbered rooms (e.g., `101`, `205`). Each room has a unique room number, room type (`SINGLE`, `DOUBLE`, `DELUXE`, `SUITE`), nightly base rate (integer cents), and operational status (`AVAILABLE`, `OCCUPIED`, `MAINTENANCE`).
  - **Reservation granularity:** A reservation reserves a specific room number assigned at booking time for a guest across `[check_in_date, check_out_date)`.
  - **Guest:** Unique guest ID, name, contact info (email/phone), and optional ID document string.
  - **Reservation & Bill/Invoice:** Reservation has unique ID, guest ID, room number, check-in date, check-out date, nightly rate snapshot, status (`CONFIRMED`, `CHECKED_IN`, `CHECKED_OUT`, `CANCELED`), and associated bill/payment records.
- **Core Business Rules & Limits**
  - **Date interval semantics:** Half-open `[check_in_date, check_out_date)` in calendar dates: `check_out_date > check_in_date`, and a stay from May 1 to May 4 is 3 nights. Another guest can book `[May 4, May 6)` in the same room with no conflict.
  - **Booking and payment timing:** Reservations can be confirmed at booking time (either prepaid online or pay-at-checkout via cash/card); final settlement must be fully paid via a mockable payment processor before check-out completes.
  - **Check-in rules:** Only a `CONFIRMED` reservation can check in, on or after `check_in_date` (and before `check_out_date`), provided the assigned room is not currently `OCCUPIED` or in `MAINTENANCE`. Check-in transitions reservation to `CHECKED_IN` and room to `OCCUPIED`.
  - **Check-out rules:** Only a `CHECKED_IN` reservation can check out. Check-out computes the bill (`nights * nightly_rate` plus any recorded extra charges, minus any prepayment), processes remaining payment via the chosen payment method, marks reservation `CHECKED_OUT`, and marks room `AVAILABLE`.
  - **Cancellation:** Only `CONFIRMED` reservations (not yet checked in) can be canceled; canceling strictly before `check_in_date` frees the room's date window and issues a full refund of any prepayment, while cancellation on/after `check_in_date` or after check-in is rejected.
  - **Reporting / analytics:** Support querying current occupancy rate (`occupied_rooms / operational_rooms`) and total revenue collected within a `[start_date, end_date]` window (optionally broken down by room type).
- **Exact Boundaries & Edge Cases**
  - **Back-to-back stays:** Reservation A `[May 1, May 3)` and Reservation B `[May 3, May 5)` do not overlap; however, Reservation B cannot check in until Reservation A has actually checked out (room is no longer `OCCUPIED`).
  - **Invalid dates:** Reject `check_out_date <= check_in_date` or `check_in_date < today` on new bookings.
  - **Same-room concurrent booking race:** Two guests booking the same room for overlapping dates concurrently must result in exactly one confirmed reservation and one clean conflict error.
  - **Early check-out:** If a guest checks out earlier than `check_out_date`, charge the full reserved nights and release the room immediately (marking it `AVAILABLE`).
  - **Duplicate check-in / check-out / cancel:** Repeating any terminal or already-applied transition must fail cleanly without double-charging or double-refunding.
  - **Maintenance room:** A room placed in `MAINTENANCE` cannot accept new bookings or check-ins; staff must reassign affected future reservations if needed.
- **API, Return Values & Error Contracts**
  - **Availability & booking:** `search_available_rooms(check_in, check_out, room_type=None)` returns available rooms; `book_room(...)` returns the confirmed reservation or raises a clear domain error (no availability, invalid dates, unknown guest/room, payment failure).
  - **Front-desk operations:** `check_in(reservation_id)`, `check_out(reservation_id, payment_method)`, `cancel_reservation(reservation_id)` return updated reservation/invoice receipts or raise typed errors on invalid state or payment failure.
  - **Reporting:** Return structured occupancy and revenue summary objects (avoid division by zero when total operational rooms is 0).
  - **Monetary precision:** Use integer cents for room rates, invoices, and revenue totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a date/clock provider so check-in eligibility, past-date checks, and revenue report windows are deterministic in tests.
  - **Concurrency:** Single-process multithreaded; concurrent bookings, cancellations, and check-ins on the same room must stay consistent without double-booking.
- **Scale & Non-Functional Targets**
  - **Target scale:** 50-1,000 rooms, tens of thousands of historical/upcoming reservations, and dozens of concurrent booking/front-desk threads.
  - **Latency expectations:** Room availability and booking should only check active non-canceled reservations for candidate rooms rather than scanning all historical completed stays.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Room assignment timing (at booking vs. at check-in):** If asked whether a booking should lock a specific room number or just reserve capacity within a `RoomType`, reflect back: "What tradeoffs do you see in maximizing occupancy vs. simplicity when guests extend stays or rooms go into maintenance?"
- **Occupancy vs. future availability:** If asked whether `Room.status == AVAILABLE` is enough to check if a room can be booked next month, ask how current physical occupancy differs from future calendar availability.
- **Payment and billing separation:** If asked whether billing should live inside `Reservation` or in a separate `Invoice`/`Payment` entity, ask how partial prepayments, extra charges, and refunds affect that choice.
- **Locking granularity:** If asked whether to lock globally, per room type, or per room, ask where contention appears during peak booking vs. reporting queries.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Housekeeping buffer state):** When a guest checks out, the room must now enter `CLEANING` instead of `AVAILABLE`, blocking the next guest from checking in until housekeeping marks it clean - without blocking future reservations for next week. How cleanly does your room status model separate physical state from booking schedule?
- **Wrench 2 (Dynamic seasonal/weekend pricing and room upgrades):** Weekend nights (Fri/Sat) now cost 25% more than weekday nights, and front-desk staff can upgrade a checked-in guest from a `DOUBLE` to a `SUITE` mid-stay while keeping billing accurate. What changes in your pricing and reservation entities?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** If Room 101 is currently `OCCUPIED` by Guest A for `[May 1, May 3)`, what should happen when Guest B searches for available rooms for `[May 5, May 8)`?
- **Level 2 (Constraint or property reminder):** Physical room status (`AVAILABLE` / `OCCUPIED` / `MAINTENANCE`) governs right-now check-in readiness, while future booking availability depends on date-interval overlap across active reservations for that room.
- **Level 3 (Conceptual pivot):** Separate physical room status from date-window reservation scheduling (`a.check_in < b.check_out and b.check_in < a.check_out`), lock per room during booking/check-in/check-out transitions, and snapshot the room's nightly rate on the reservation at booking time.
- **Level 4 (Direct rescue):** Give each `Room` its own lock, current physical status, and active reservation windows; on `book_room`, validate dates, acquire the room lock, verify no active reservation overlaps `[check_in, check_out)`, record the `CONFIRMED` reservation with snapshotted rate; on `check_in`/`check_out`, enforce strict state transitions and process final invoice payment before flipping the room back to `AVAILABLE`.

## Optimal Clarifying Questions (Candidate Checklist)

- **Physical room status vs. future date schedule:** "Should a room's physical status (`AVAILABLE`/`OCCUPIED`/`MAINTENANCE`) be separate from its future reservation calendar so an occupied room today can still be booked for next week?" -> Default: yes, physical status governs check-in today; `[check_in_date, check_out_date)` intervals govern future booking overlap.
- **Room assignment timing:** "Does booking reserve a specific room number upfront or only a room-type capacity pool?" -> Default: specific room number assigned at booking time in v1.
- **Payment timing and invoice settlement:** "Are reservations prepaid online, paid at check-out, or either, and must full settlement succeed before check-out completes?" -> Default: support prepayment or pay-at-checkout via cash/card/online; full balance must settle before `CHECKED_OUT`.
- **Date interval & cancellation rules:** "Are stays half-open `[check_in_date, check_out_date)` allowing back-to-back check-out/check-in on the same date, and what is the cancel cutoff?" -> Default: half-open intervals; free cancellation strictly before `check_in_date`; check-in requires the room to be physically `AVAILABLE`.
- **Management reporting metrics:** "Which metrics are needed for analytics?" -> Default: live occupancy rate (`occupied / operational_rooms`, guarding divide-by-zero) and total revenue collected in a `[start_date, end_date]` window.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `RoomType(Enum)`: `SINGLE`, `DOUBLE`, `DELUXE`, `SUITE`; `RoomStatus(Enum)`: `AVAILABLE`, `OCCUPIED`, `MAINTENANCE`; `ReservationStatus(Enum)`: `CONFIRMED`, `CHECKED_IN`, `CHECKED_OUT`, `CANCELED`; `PaymentMethod(Enum)`: `CASH`, `CREDIT_CARD`, `ONLINE`.
  - `Guest`: `guest_id: str`, `name: str`, `contact: str`.
  - `Room`: `room_number: str`, `room_type: RoomType`, `nightly_rate_cents: int`, `status: RoomStatus = AVAILABLE`, `active_reservations: dict[str, Reservation]` (`1 -> *` reference), `lock: Lock`.
  - `Invoice` (frozen dataclass): `invoice_id: str`, `reservation_id: str`, `total_cents: int`, `paid_cents: int`, `method: PaymentMethod`, `paid_date: date`.
  - `Reservation`: `reservation_id: str`, `guest_id: str`, `room_number: str`, `check_in_date: date`, `check_out_date: date`, `nightly_rate_snapshot: int`, `prepaid_cents: int = 0`, `extra_charges_cents: int = 0`, `status: ReservationStatus = CONFIRMED`.
  - `PaymentProcessor(Protocol)`: `charge(guest_id, method, cents) -> bool`, `refund(guest_id, method, cents) -> bool`.
  - `HotelManagementSystem`: owns `rooms: dict[str, Room]` (`1 -> *`), `guests: dict[str, Guest]` (`1 -> *`), `reservations: dict[str, Reservation]` (`1 -> *`), `invoices: list[Invoice]`, references `payment`, `today_fn`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/hotelmanagement/`) uses 11 files, turns `HotelManagementSystem` into a global `Singleton`, puts a `BOOKED` value into `RoomStatus` (preventing a room booked for next month from being booked tomorrow), adds separate dummy `CashPayment` and `CreditCardPayment` files, and omits rate snapshots and occupancy/revenue reporting.
  - For a 45-minute Python interview, drop the Singleton and dummy payment classes for one injectable `PaymentProcessor` protocol, separate physical `RoomStatus` from per-room active `[check_in_date, check_out_date)` windows, and compute occupancy/revenue directly from rooms and settled invoices.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `rooms: dict[str, Room]`, `reservations: dict[str, Reservation]`, `room.active_reservations: dict[str, Reservation]` (holds only `CONFIRMED` and `CHECKED_IN` stays), and `invoices: list[Invoice]`.
  - Key invariants: no two active reservations on a room overlap (`a.check_in_date < b.check_out_date and b.check_in_date < a.check_out_date`); `room.status == OCCUPIED` iff exactly one reservation for that room is `CHECKED_IN`; check-out happens only after full invoice payment succeeds; `MAINTENANCE` rooms accept neither new bookings nor check-ins.
  - Concurrency boundary: per-room `Lock` guards booking overlap checks, check-in, check-out, and cancellation for that room, preventing double-booking and keeping physical status and reservation status atomic.
  - Complexity: `book_room` O(R_room) over active stays on that room; `check_in`/`check_out`/`cancel` O(1); `search_available_rooms` O(N_rooms * R_room_avg); `occupancy_rate` O(N_rooms).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

class RoomType(Enum):
    SINGLE = "single"
    DOUBLE = "double"
    DELUXE = "deluxe"
    SUITE = "suite"

class RoomStatus(Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    MAINTENANCE = "maintenance"

class ReservationStatus(Enum):
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    CHECKED_OUT = "checked_out"
    CANCELED = "canceled"

class PaymentMethod(Enum):
    CASH = "cash"
    CREDIT_CARD = "credit_card"
    ONLINE = "online"

@dataclass
class Reservation:
    reservation_id: str
    guest_id: str
    room_number: str
    check_in_date: date
    check_out_date: date
    nightly_rate_cents: int
    prepaid_cents: int = 0
    status: ReservationStatus = ReservationStatus.CONFIRMED

    @property
    def total_cents(self) -> int:
        return (self.check_out_date - self.check_in_date).days * self.nightly_rate_cents

@dataclass
class Room:
    room_number: str
    room_type: RoomType
    nightly_rate_cents: int
    status: RoomStatus = RoomStatus.AVAILABLE
    active_reservations: dict[str, Reservation] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock, repr=False)

    def has_overlap(self, check_in: date, check_out: date) -> bool:
        return any(check_in < r.check_out_date and r.check_in_date < check_out for r in self.active_reservations.values())

class PaymentProcessor(Protocol):
    def charge(self, guest_id: str, method: PaymentMethod, cents: int) -> bool: ...
    def refund(self, guest_id: str, method: PaymentMethod, cents: int) -> bool: ...

class HotelManagementSystem:
    def __init__(self, payment: PaymentProcessor, today_fn: Callable[[], date]) -> None:
        self._payment = payment
        self._today = today_fn
        self._rooms: dict[str, Room] = {}
        self._reservations: dict[str, Reservation] = {}
        self._revenue: list[tuple[date, int]] = []
        self._seq = 0

    def book_room(self, guest_id: str, room_number: str, check_in: date, check_out: date, prepay_method: PaymentMethod | None = None) -> Reservation:
        if check_in < self._today() or check_out <= check_in:
            raise ValueError("Invalid stay dates")
        room = self._rooms[room_number]
        with room.lock:
            if room.status == RoomStatus.MAINTENANCE or room.has_overlap(check_in, check_out):
                raise ValueError("Room unavailable for dates")
            prepaid = (check_out - check_in).days * room.nightly_rate_cents if prepay_method else 0
            if prepay_method and not self._payment.charge(guest_id, prepay_method, prepaid):
                raise RuntimeError("Prepayment failed")
            self._seq += 1
            res = Reservation(f"HRES-{self._seq}", guest_id, room_number, check_in, check_out, room.nightly_rate_cents, prepaid)
            room.active_reservations[res.reservation_id] = res
            self._reservations[res.reservation_id] = res
            if prepaid:
                self._revenue.append((self._today(), prepaid))
            return res

    def check_in(self, res_id: str) -> Reservation:
        res = self._reservations[res_id]
        room = self._rooms[res.room_number]
        with room.lock:
            today = self._today()
            if res.status != ReservationStatus.CONFIRMED or not (res.check_in_date <= today < res.check_out_date):
                raise ValueError("Cannot check in")
            if room.status != RoomStatus.AVAILABLE:
                raise ValueError("Room not physically ready")
            res.status = ReservationStatus.CHECKED_IN
            room.status = RoomStatus.OCCUPIED
            return res

    def check_out(self, res_id: str, method: PaymentMethod) -> int:
        res = self._reservations[res_id]
        room = self._rooms[res.room_number]
        with room.lock:
            if res.status != ReservationStatus.CHECKED_IN:
                raise ValueError("Reservation not checked in")
            due = res.total_cents - res.prepaid_cents
            if due > 0 and not self._payment.charge(res.guest_id, method, due):
                raise RuntimeError("Checkout payment failed")
            res.status = ReservationStatus.CHECKED_OUT
            room.status = RoomStatus.AVAILABLE
            room.active_reservations.pop(res_id, None)
            if due > 0:
                self._revenue.append((self._today(), due))
            return due

    def occupancy_rate(self) -> float:
        operational = [r for r in self._rooms.values() if r.status != RoomStatus.MAINTENANCE]
        if not operational:
            return 0.0
        return sum(1 for r in operational if r.status == RoomStatus.OCCUPIED) / len(operational)
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Occupied today vs. bookable next week:** Room 101 is `OCCUPIED` for `[May 1, May 3)`; assert Guest B can book Room 101 for `[May 5, May 8)` and back-to-back `[May 3, May 5)`, but cannot check into `[May 3, May 5)` until Guest A completes `check_out`.
  - **Concurrent overlapping booking race:** 8 threads simultaneously book Room 101 for `[May 10, May 12)`; assert exactly 1 succeeds and 7 fail cleanly.
  - **Payment failure on check-out & rate snapshot:** Updating `room.nightly_rate_cents` after booking does not alter `res.total_cents`; if final checkout payment fails, reservation stays `CHECKED_IN` and room remains `OCCUPIED`.
  - **Cancellation cutoff & duplicate cancel:** Cancel strictly before `check_in_date` refunds prepayment and frees the window; cancel on `check_in_date` or after `check_in` or twice raises cleanly.
  - **Occupancy edge case:** When all rooms are in `MAINTENANCE` (0 operational rooms), `occupancy_rate()` returns `0.0` without raising `ZeroDivisionError`.
