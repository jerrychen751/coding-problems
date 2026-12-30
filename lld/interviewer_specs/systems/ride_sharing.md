# Ride-Sharing Service (Uber) - Interviewer Spec

- **Source:** `lld/systems/todo_ride_sharing.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Passenger and driver registration, driver availability and location updates, ride request creation with ride type, driver matching by proximity and eligibility, driver accept/decline flow, ride lifecycle (`REQUESTED -> ACCEPTED -> IN_PROGRESS -> COMPLETED` / `CANCELLED`), fare calculation, payment settlement record, status notifications, and concurrency safety.
- **Out of scope:** Real road-network routing/maps APIs, GPS streaming over WebSockets, real credit card gateways, dynamic ML surge modeling, ride-pooling (carpool), and distributed geospatial databases.

## Opening Prompt (Given Upfront)

Design an in-memory ride-sharing service like Uber. Passengers can request rides by specifying pickup location, destination, and ride type (such as regular or premium). Available drivers can view and accept or decline matching ride requests based on proximity and other factors. The system tracks ongoing rides with status updates to both parties, calculates fares from distance, time, and ride type, processes payments between passengers and drivers, and handles concurrent requests safely.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Locations:** Represent locations as 2D coordinates `(x, y)` (or `(lat, lng)`) with straight-line Euclidean distance for matching and fare calculation.
  - **Ride types:** Support at least two ride tiers, such as `REGULAR` and `PREMIUM`, where each driver has a registered tier matching requests strictly (`driver.ride_type == ride.ride_type`).
  - **Users:** Passengers and drivers have unique IDs, contact details, and balance/payment account references; drivers also track current location and availability status (`OFFLINE`, `AVAILABLE`, `ON_RIDE`).
  - **Ride entity:** A ride records `ride_id`, `passenger_id`, optional `driver_id`, pickup, destination, ride type, status, timestamps (requested, started, completed), computed fare, and payment status.
- **Core Business Rules & Limits**
  - **One active ride per user:** A passenger can have at most one non-terminal ride at a time, and a driver can accept/fulfill at most one active ride at a time.
  - **Matching rule:** Match a ride request with available drivers matching the requested ride type within a configurable search radius (or closest available drivers first), excluding drivers who already declined that ride.
  - **Driver accept/decline:** A ride starts in `REQUESTED`. Drivers eligible for the request can accept (first valid acceptance wins, assigning the driver and marking the driver unavailable) or decline (preventing re-offer to that same driver and allowing matching to continue with other drivers).
  - **Lifecycle transitions:** `REQUESTED -> ACCEPTED -> IN_PROGRESS -> COMPLETED`. Cancellation is allowed from `REQUESTED` or `ACCEPTED` (releasing any assigned driver back to `AVAILABLE`), and disallowed once `COMPLETED` or already `CANCELLED`.
  - **Fare calculation:** Deterministic formula using base fare + per-distance-unit rate + per-minute rate, scaled by ride type (e.g., regular 1.0x vs. premium 1.5x multiplier). Use integer cents to avoid float rounding drift.
  - **Payments:** On ride completion, compute the final fare, record the payment transaction debiting the passenger and crediting the driver (with configurable platform commission, default 0%), and emit status notifications to passenger and driver on each transition.
- **Exact Boundaries & Edge Cases**
  - **Two drivers accept simultaneously:** Exactly one driver wins the ride; the second driver receives a clean failure/conflict and remains `AVAILABLE`.
  - **No available drivers:** A ride request with no eligible drivers stays in `REQUESTED` so the passenger can wait or cancel cleanly.
  - **Same pickup and destination:** Reject `pickup == destination` with a validation error.
  - **Invalid timestamps or state jumps:** Reject completing a ride that has not started, starting a ride without an assigned driver, or end timestamp earlier than start timestamp.
  - **Declining after acceptance:** A driver who already accepted cannot call `decline`; they must cancel if allowed.
- **API, Return Values & Error Contracts**
  - **Core operations:** `register_passenger`, `register_driver`, `update_driver_location`, `set_driver_availability`, `request_ride`, `get_available_rides_for_driver`, `accept_ride`, `decline_ride`, `start_ride`, `complete_ride`, `cancel_ride`, `get_ride_status`.
  - **Error handling:** Raise explicit domain errors for invalid state transitions, busy passenger/driver, ride already claimed by another driver, unauthorized actor (wrong driver starting/completing a ride), and unknown IDs.
  - **Notifications:** Record in-memory notification events per user on state changes (matched, started, completed, cancelled) rather than printing directly to stdout inside business logic.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** Inject a clock or accept timestamps on `start_ride` and `complete_ride` so duration-based fares are deterministic in tests.
  - **Concurrency:** Multiple passengers and drivers interact concurrently. The two critical races are two drivers accepting the same ride and one driver concurrently accepting two different rides; both must be impossible.
- **Scale & Non-Functional Targets**
  - **Target scale for in-memory design:** Thousands of concurrent drivers and active rides in one metro area.
  - **Performance target:** Ride status updates and accept/cancel calls should be constant-time per ride; proximity search can start as linear over available drivers if cleanly isolated so spatial indexing can swap in later.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Push offer vs. pull board:** Actively offering a ride to one nearest driver at a time (with timeout/fallback) vs. exposing a list of nearby open requests that drivers pull and race to accept.
- **Lock ordering on `accept_ride`:** Single global dispatch lock vs. fine-grained locks on the ride and driver records (probe deadlock risk if another path locks driver then ride).
- **Fare pricing extensibility:** Embedding pricing formulas inside the ride manager vs. isolating pricing calculation behind a pluggable pricing component so surge, promos, or new ride tiers do not touch lifecycle code.
- **Notification mechanism:** Returning notification records vs. publishing ride events to subscriber callbacks, and how to avoid holding locks while notifying listeners.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Surge pricing & cancellation fees:** Introduce zone-based surge multipliers locked in at request time, plus a cancellation fee if a passenger cancels more than 2 minutes after a driver accepts. Ask what state must be captured at request/accept time and how billing changes.
- **Timeout on unanswered offers:** If a ride is offered to a driver and they neither accept nor decline within 15 seconds, automatically re-offer to the next nearest driver without letting a late accept from the first driver hijack the ride.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if Driver A and Driver B both call `accept_ride` on the same ride at the exact same moment, or if Driver A calls `accept_ride` on Ride 1 and Ride 2 concurrently?
- **Level 2 (Constraint or property reminder):** Accepting a ride has to verify and update two independent entities together - the ride must still be unassigned, and the driver must still be available. How do you make both checks and updates atomic?
- **Level 3 (Conceptual pivot):** Separate ride lifecycle management from driver matching and fare pricing, and serialize the ride-claim state transition so both the ride status and driver availability flip together or not at all.
- **Level 4 (Direct rescue):** Split into `RideService`, `DriverRegistry`, `MatchingService`, `FareCalculator`, `PaymentService`, and `NotificationService`; guard `accept_ride` with a lock that checks `ride.status == REQUESTED` and `driver.status == AVAILABLE` before atomically linking them and flipping both states.

## Optimal Clarifying Questions (Candidate Checklist)

- **Location & distance math:** "Can we represent locations as 2D coordinates `(x, y)` using Euclidean distance rather than integrating a road-routing engine?" (Default: yes.)
- **Matching & accept/decline model:** "Should matching filter available drivers of the same ride type within a search radius, allowing eligible drivers to accept (first wins) or decline (excluding them from re-offer)?" (Default: yes.)
- **Active ride uniqueness:** "Is each passenger and each driver restricted to at most one non-terminal ride at a time?" (Default: yes.)
- **Lifecycle & cancellation boundaries:** "Is the lifecycle `REQUESTED -> ACCEPTED -> IN_PROGRESS -> COMPLETED`, with cancellation allowed only from `REQUESTED` or `ACCEPTED`?" (Default: yes.)
- **Fare precision & clock injection:** "Should fares use integer cents with an injectable clock so distance + duration pricing is deterministic in tests?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
RideSharingService (Coordinator)
  -> passengers: dict[str, Passenger(user_id, name, active_ride_id, balance_cents)]
  -> drivers: dict[str, Driver(user_id, name, ride_type, location, status, active_ride_id, balance_cents)]
  -> rides: dict[str, Ride(ride_id, passenger_id, driver_id, pickup, destination, ride_type, status, declined_by, started_at, completed_at, fare_cents)]
  -> notifications: dict[str, list[str]]
  -> pricing: FareCalculator (Protocol), clock: Callable[[], float], _lock: threading.Lock

Location(x: float, y: float)  (value object with distance_to)
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 15-file class explosion:** `lld/solutions/python/ridesharingservice/` creates `TripStates` (5 state classes), `TripObserver`, `DriverMatchingStrategy`, `PricingStrategy`, `User` -> `Rider`/`Driver` inheritance, `Vehicle`, and a `Singleton` `RideSharingService`. In 45 minutes, a `RideStatus` enum with explicit transition guards and a single `FareCalculator` `Protocol` deliver full extensibility in one-fourth the code.
- **Single dispatch lock for dual-entity atomicity:** Because `accept_ride` must atomically check and mutate both `ride` and `driver` (and `request_ride`/`cancel_ride` touch both `passenger` and `ride`), a single service lock completely eliminates lock-ordering deadlocks while keeping O(1) transitions microsecond-fast.
- **Decoupled matching & pricing:** Keep `find_nearby_rides` / `FareCalculator` cleanly separated so spatial indexing (quadtree/geohash) or surge pricing swaps in without changing ride lifecycle logic.

### Data Structures, Invariants & Complexity

- **Primary registries:** `passengers`, `drivers`, and `rides` keyed by ID in `dict`s; `ride.declined_by: set[str]` tracks declined drivers in O(1).
- **Key invariants:**
  - `passenger.active_ride_id is not None` iff that ride is in `{REQUESTED, ACCEPTED, IN_PROGRESS}`.
  - `driver.status == ON_RIDE` iff `driver.active_ride_id` points to a ride in `{ACCEPTED, IN_PROGRESS}` with `ride.driver_id == driver.user_id`.
  - Every fare is settled once on `IN_PROGRESS -> COMPLETED`, debiting passenger and crediting driver atomically.
- **Complexity:** `request_ride`, `accept_ride`, `decline_ride`, `start_ride`, `complete_ride`, and `cancel_ride` are O(1); `get_available_rides_for_driver` is O(R_open) over open requests.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import math
import threading
import time
from typing import Callable
import uuid


class RideType(str, Enum):
    REGULAR = "REGULAR"
    PREMIUM = "PREMIUM"


class DriverStatus(str, Enum):
    OFFLINE = "OFFLINE"
    AVAILABLE = "AVAILABLE"
    ON_RIDE = "ON_RIDE"


class RideStatus(str, Enum):
    REQUESTED = "REQUESTED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class Location:
    x: float
    y: float

    def distance_to(self, other: Location) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


@dataclass
class Driver:
    user_id: str
    ride_type: RideType
    location: Location
    status: DriverStatus = DriverStatus.AVAILABLE
    active_ride_id: str | None = None
    balance_cents: int = 0


@dataclass
class Ride:
    ride_id: str
    passenger_id: str
    pickup: Location
    destination: Location
    ride_type: RideType
    status: RideStatus = RideStatus.REQUESTED
    driver_id: str | None = None
    declined_by: set[str] = field(default_factory=set)
    started_at: float | None = None
    fare_cents: int = 0


class RideSharingService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._drivers: dict[str, Driver] = {}
        self._passenger_active: dict[str, str] = {}
        self._rides: dict[str, Ride] = {}

    def request_ride(self, passenger_id: str, pickup: Location, dest: Location, ride_type: RideType) -> Ride:
        if pickup == dest:
            raise ValueError("Pickup and destination must differ")
        with self._lock:
            if passenger_id in self._passenger_active:
                raise ValueError("Passenger already has an active ride")
            ride = Ride(str(uuid.uuid4()), passenger_id, pickup, dest, ride_type)
            self._rides[ride.ride_id] = ride
            self._passenger_active[passenger_id] = ride.ride_id
            return ride

    def accept_ride(self, ride_id: str, driver_id: str) -> Ride:
        with self._lock:
            ride = self._rides[ride_id]
            driver = self._drivers[driver_id]
            if ride.status != RideStatus.REQUESTED or driver.status != DriverStatus.AVAILABLE:
                raise ValueError("Ride or driver unavailable")
            if driver.ride_type != ride.ride_type or driver_id in ride.declined_by:
                raise ValueError("Driver not eligible for ride")
            ride.driver_id = driver_id
            ride.status = RideStatus.ACCEPTED
            driver.status = DriverStatus.ON_RIDE
            driver.active_ride_id = ride_id
            return ride
```

### Must-Pass Verification & Edge-Case Tests

- **Concurrent double-accept race:** 10 available drivers call `accept_ride` on the same `REQUESTED` ride simultaneously -> exactly 1 driver wins (`ON_RIDE`), 9 fail cleanly and remain `AVAILABLE`.
- **One driver accepting two rides concurrently:** Driver A calls `accept_ride` on Ride 1 and Ride 2 simultaneously -> exactly 1 succeeds and the other ride stays `REQUESTED`.
- **Cancel from `ACCEPTED` restores both actors:** Cancelling an accepted ride transitions ride to `CANCELLED`, clears passenger's active ride, and returns driver to `AVAILABLE`.
- **Deterministic fare & invalid state jumps:** Completing a ride computes `base + distance * rate + minutes * rate` in integer cents using the injected clock; calling `complete_ride` before `start_ride` or `start_ride` by the wrong driver raises `ValueError`.
- **Decline exclusion:** Driver A declines Ride 1 -> Ride 1 no longer appears in `get_available_rides_for_driver(A)` and Driver A cannot later accept Ride 1.
