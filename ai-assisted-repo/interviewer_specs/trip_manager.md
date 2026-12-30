# Train Trip Manager - Interviewer Spec

- **Source:** `ai-assisted-repo/trip-manager/`
- **Round Type & Target Bar:** AI-Assisted Codebase Round (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Implementing (or auditing and fixing) an in-memory `TripManager` enforcing all 6 metro operating rules: one active trip per driver and per train, 45-second minimum station dwell time, 3-minute minimum station headway from previous departure, rush-hour vs. standard train passenger capacity (with alight-before-board and no forced offloading), 2-minute driver rest between trips, and valid trip lifecycle transitions (`start_trip`, station departures/arrivals, `end_trip`, `cancel_trip`), plus comprehensive boundary unit tests.
- **Out of scope:** Physical track/signaling hardware, GPS telemetry streams, passenger ticketing/fares, multi-platform station layouts (good mid-round wrench), timetable route validation against a fixed map, and persistent databases.

## Opening Prompt (Given Upfront)

You are working in `ai-assisted-repo/trip-manager/` to build and verify a metro `TripManager` that tracks train trips from an origin station through one or more stations to completion (`end_trip`) or cancellation (`cancel_trip`). Enforce all 6 operating rules described in `README.md`:
1. One active trip per driver and per train.
2. Minimum 45-second dwell time at a station before departing or finishing a trip.
3. Minimum 3-minute headway after the previous departure from a station (exact 3 minutes allowed; `start_trip` arrivals count).
4. Train capacity of 200 passengers normally and 250 during weekday rush hour (Mon-Fri 07:00-09:30 and 16:30-19:00, start inclusive, end exclusive), decided by arrival time, alighting before boarding, partial boarding when full, and never forcing passengers off an already-over-limit train.
5. Minimum 2-minute driver rest between the end of one trip and the start of the next.
6. A trip starts at its origin, arrives at one or more subsequent stations, and can only finish (`end_trip` or `cancel_trip`) while stopped at a station reached after the origin.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Departure modeling (key ambiguity):** The README lists 4 top-level lifecycle calls (`start_trip`, `arrive_at_station`, `end_trip`, `cancel_trip`), yet dwell time and headway both depend on when a train *departs* a station. You may add an explicit `depart_station` method OR accept a departure timestamp cleanly as part of moving between stations - pick the cleanest API and keep dwell and headway exact.
  - **Station platforms:** Assume single-track/single-platform headway per `station_id` in baseline: headway measures from the last recorded departure at that `station_id` across all trips.
  - **Identifiers & timestamps:** `trip_id`, `train_id`, `driver_id`, and `station_id` are unique non-empty strings. All timestamps are `datetime` objects passed explicitly by the caller (same timezone / naive consistently).
  - **Passengers:** Track integer passenger counts on each trip (not individual passenger IDs). `start_trip` and `arrive_at_station` accept optional `boarding` (and `alighting` on arrival) integer counts, defaulting to `0`, and return the number of passengers left on the platform (or a result object containing it).
- **Core Business Rules & Limits**
  - **Rule 1 (Active uniqueness):** A driver and a train may each participate in at most one active trip at a time. `trip_id` must also be unique across all trips. Finishing a trip via either `end_trip` or `cancel_trip` immediately frees both the driver (subject to Rule 5 rest) and the train.
  - **Rule 2 (Dwell time):** A train must remain stopped at a station for `>= 45` seconds (`event_time - arrival_time >= 45s`) before departing (`depart_station`) OR finishing (`end_trip` / `cancel_trip`). Exactly `45` seconds is allowed; `44` seconds is rejected. For the origin station, `start_trip` time counts as arrival time.
  - **Rule 3 (Headway):** A train arriving at `station_id` (via `start_trip` or `arrive_at_station`) must satisfy `arrival_time - last_departure_at_station >= 3 minutes`. Exactly `3` minutes is allowed; `2m 59s` is rejected. Ending or cancelling a trip at a terminal station does NOT record a station departure unless you explicitly model a yard departure (default: only real departures update station headway).
  - **Rule 4 (Capacity & rush hour):**
    - Rush hour is Monday-Friday (`weekday() < 5`), `[07:00, 09:30)` and `[16:30, 19:00)` (start inclusive, end exclusive, including sub-minute seconds like `09:29:59` = rush, `09:30:00` = standard). Weekends are never rush hour.
    - Capacity is determined strictly by the arrival timestamp.
    - Order of operations at a station: first subtract `alighting`, then compute remaining seats `max(0, capacity - passengers)`, board `min(boarding, remaining_seats)`, and leave the rest on the platform.
    - If a train enters non-rush hours carrying 240 passengers (above 200) and 10 alight (leaving 230), nobody is forced off and 0 new passengers may board; if 50 alight (leaving 190), up to 10 new passengers may board.
  - **Rule 5 (Driver rest):** After a trip finishes via either `end_trip` OR `cancel_trip` at `finish_time`, that driver cannot start a new trip until `next_start_time - finish_time >= 2 minutes`. Exactly `2` minutes is allowed; `1m 59s` is rejected. A driver's very first trip needs no prior rest.
  - **Rule 6 (Lifecycle & cancellation):** A trip starts at its origin (`AT_ORIGIN`). It cannot call `end_trip` or `cancel_trip` while still at origin, while `IN_TRANSIT`, or after already finishing. It must depart origin and arrive at least once at a subsequent station before finishing, and both `end_trip` and `cancel_trip` enforce the 45-second dwell rule at that station.
- **Exact Boundaries & Edge Cases**
  - **Atomic rejection (critical!):** If ANY rule check fails on a call (for instance, `alighting > passengers` or negative `boarding` on `arrive_at_station`, or dwell/headway failure), reject the call WITHOUT partially mutating trip status, current station, timestamps, or active driver/train indexes!
  - **Time monotonicity per trip:** Reject timestamps that move backward relative to the trip's previous event (e.g., arriving before departing, departing before arriving).
  - **Invalid passenger counts:** Reject negative `alighting` or negative `boarding`, and reject `alighting > current_passengers` with a clear error (do not silently clamp bad sensor counts).
  - **Zero passengers / zero boarding:** `boarding=0` and `alighting=0` are valid and return `0` leftover passengers.
  - **Station mismatch on departure:** If `depart_station` takes a `station_id` parameter, reject if it does not match the trip's current station.
  - **Same station loop:** Arriving back at the origin station after departing (e.g., loop line `A -> A`) is allowed as long as dwell and headway rules hold.
- **API, Return Values & Error Contracts**
  - **Core operations:** `start_trip(...) -> int` (unboarded count), `depart_station(...) -> None` (if explicit), `arrive_at_station(...) -> int` (unboarded count), `end_trip(...) -> None`, `cancel_trip(...) -> None`, `get_trip(trip_id) -> Trip`.
  - **Error contract:** Raise `ValueError` with a clear message naming the violated rule for any business rule or input violation; raise `KeyError` (or `ValueError`, consistently) for unknown `trip_id`.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** Caller-supplied `datetime` arguments on every operation make every boundary (`44s` vs `45s`, `2m59s` vs `3m00s`, `09:29:59` vs `09:30:00`, `1m59s` vs `2m00s`) deterministically testable.
  - **Concurrency:** Single-threaded baseline is sufficient; be ready to discuss synchronizing concurrent station/trip events if multiple telemetry feeds report in parallel.
- **Scale & Non-Functional Targets**
  - **Target scale:** Hundreds of active trains/drivers and stations, tens of thousands of trip events per day.
  - **Performance target:** Every lifecycle operation should run in O(1) time without scanning all historical trips to check driver/train activity, headway, or driver rest.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Modeling departure time:** Adding an explicit `depart_station` method vs. passing `(departed_at, arrived_at)` into `arrive_at_station`, and how each affects `IN_TRANSIT` state visibility and station headway enforcement.
- **Origin vs. regular station state:** Representing origin as its own distinct status (`AT_ORIGIN` vs. `AT_STATION`) vs. a boolean/counter flag (`stops_visited` / `last_departure_time`), and how cleanly each enforces Rule 6.
- **Station occupancy rule:** Allowing two trains to be stopped at the same station simultaneously (multi-platform) as long as arrivals obey headway from the last departure vs. strictly forbidding a second train from arriving while another train is still stopped at that station.
- **Shared finish logic:** Factoring `end_trip` and `cancel_trip` through a shared private completion path vs. separate methods, and whether `cancel_trip` should ever diverge from `end_trip` (e.g., emergency cancellation without 45s dwell).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Strict single-platform occupancy & out-of-order rejection atomicity:** Add Rule 7: at most one train may occupy a station platform at any moment (a train cannot arrive while another train is still stopped there, and ending/cancelling a trip clears the platform AND starts the 3-minute headway clock). Also probe what happens if `arrive_at_station` receives `alighting > passengers` - does their code leave the trip half-mutated?
- **Driver shift limit & train maintenance windows:** Add a rule that a driver cannot start a new trip if their cumulative active driving time in the last 8 hours would exceed 4 hours (requiring a 30-minute break), OR support per-train custom capacities (e.g., 4-car vs. 6-car trains) while preserving rush-hour scaling.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens in your `arrive_at_station` method if `alighting` is greater than `trip.passengers` - what state is `trip` left in after the exception is raised? And how does your API know *when* a train departed a station to enforce both the 45-second dwell and 3-minute headway?
- **Level 2 (Constraint or property reminder):** Every rule checks one specific invariant - active driver/train, last station departure, last driver finish, arrival-time rush window, and whether the trip has left its origin. Which checks must complete BEFORE you mutate any field on `Trip`?
- **Level 3 (Conceptual pivot):** Introduce an explicit departure event (moving the trip from stopped to `IN_TRANSIT` and recording the station's last departure time), separate `AT_ORIGIN` from `AT_STATION`, and structure every method as "validate all rules first, then commit all mutations together".
- **Level 4 (Direct rescue):** Give `TripStatus` five states (`AT_ORIGIN`, `IN_TRANSIT`, `AT_STATION`, `COMPLETED`, `CANCELLED`), maintain O(1) lookup tables for active driver, active train, last departure per station, and last finish per driver, validate every precondition (including non-negative/bounded passenger counts and monotonic timestamps) before mutating `trip`, and share `_finish` between `end_trip` and `cancel_trip`.

## Optimal Clarifying Questions (Candidate Checklist)

- **Explicit departure event for dwell & headway:** "Since the README lists 4 calls yet both Rule 2 (45s dwell) and Rule 3 (3-minute headway from previous departure) require knowing when a train leaves a station, may we add `depart_station(trip_id, at)`?" (Default: yes.)
- **Station occupancy vs. departure-only headway:** "Can a second train arrive at a station while another train is still stopped there as long as `arrival - last_departure >= 3 minutes`, and does ending/cancelling a trip record a departure?" (Default: yes to simultaneous station stop in baseline, and ending/cancelling does not record a departure.)
- **Exact inclusive/exclusive boundaries:** "Are `45s` dwell, `3m` headway, and `2m` driver rest all inclusive (`>=`), while rush-hour windows are Mon-Fri `[07:00, 09:30)` and `[16:30, 19:00)` (start inclusive, end exclusive)?" (Default: yes.)
- **Invalid passenger counts & atomicity:** "Should `alighting > passengers` or negative counts raise `ValueError`, and must every rejected call leave `Trip` and all indexes completely unmutated?" (Default: yes.)
- **Driver rest after `cancel_trip`:** "Does `cancel_trip` enforce both the 45-second dwell rule and the 2-minute driver rest rule just like `end_trip`?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
TripManager (1)
  -> trips: dict[str, Trip]
  -> active_trip_by_driver: dict[str, str]          (Rule 1: driver_id -> trip_id)
  -> active_trip_by_train: dict[str, str]           (Rule 1: train_id -> trip_id)
  -> last_departure_by_station: dict[str, datetime] (Rule 3: station_id -> last depart time)
  -> last_finish_by_driver: dict[str, datetime]     (Rule 5: driver_id -> last end/cancel time)

TripStatus (Enum): AT_ORIGIN | IN_TRANSIT | AT_STATION | COMPLETED | CANCELLED
Trip (dataclass):  trip_id, train_id, driver_id, station_id, last_event_at: datetime, status: TripStatus, passengers: int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Fixes two real bugs in `ai-assisted-repo/trip-manager/python/trip_manager.py` (aligning with `solution.md`):**
  - In `python/trip_manager.py`, `arrive_at_station` mutates `trip.status = AT_STATION`, `trip.last_arrival_time`, and `trip.current_station` BEFORE validating `alighting < 0` or `alighting > trip.passengers`, leaving the trip corrupted if an exception is raised! Ground truth validates ALL rules before mutating a single field.
  - `python/trip_manager.py` also omits the monotonic timestamp check `at < trip.last_event_at` on arrival (notice one of its own tests even passes an arrival earlier than the departure!) and duplicates `end_trip`/`cancel_trip` instead of sharing `_finish(trip_id, at, outcome)`.
- **5-state `TripStatus` eliminates extra boolean flags:** Separating `AT_ORIGIN` from `AT_STATION` turns Rule 6 ("cannot finish at origin or in transit") into a single status check without tracking `last_departure_time is None`.
- **No external schedulers or State subclasses:** Each of the 6 rules maps cleanly to one O(1) dictionary lookup and one validation check inside `TripManager`.

### Data Structures, Invariants & Complexity

- **Four O(1) rule indexes:** `active_trip_by_driver`, `active_trip_by_train`, `last_departure_by_station`, and `last_finish_by_driver`.
- **Validate-then-commit invariant:** Every public method performs all existence, status, monotonicity, dwell, headway, rest, and passenger-bound checks BEFORE mutating any attribute or dictionary.
- **Capacity math (Rule 4):** `is_rush = at.weekday() < 5 and any(s <= at.time() < e for s, e in RUSH_HOURS)`; `cap = 250 if is_rush else 200`; subtract `alighting` first, then `boarded = min(boarding, max(0, cap - passengers))`, returning `boarding - boarded`. Using `max(0, cap - passengers)` guarantees an already-overfull train (e.g., 240 passengers entering non-rush hours) forces nobody off and boards `0`.
- **Complexity:** Every operation (`start_trip`, `depart_station`, `arrive_at_station`, `end_trip`, `cancel_trip`, `get_trip`) is strictly O(1) time; Space O(T + S + D) across trips, stations, and drivers.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import Enum


class TripStatus(str, Enum):
    AT_ORIGIN = "at_origin"
    IN_TRANSIT = "in_transit"
    AT_STATION = "at_station"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class Trip:
    trip_id: str
    train_id: str
    driver_id: str
    station_id: str
    last_event_at: datetime
    status: TripStatus = TripStatus.AT_ORIGIN
    passengers: int = 0


class TripManager:
    MIN_DWELL = timedelta(seconds=45)
    MIN_HEADWAY = timedelta(minutes=3)
    MIN_DRIVER_REST = timedelta(minutes=2)
    RUSH_HOURS = ((time(7, 0), time(9, 30)), (time(16, 30), time(19, 0)))

    def __init__(self) -> None:
        self.trips: dict[str, Trip] = {}
        self._active_driver: dict[str, str] = {}
        self._active_train: dict[str, str] = {}
        self._last_depart: dict[str, datetime] = {}
        self._last_finish: dict[str, datetime] = {}

    def _board(self, trip: Trip, at: datetime, boarding: int) -> int:
        is_rush = at.weekday() < 5 and any(s <= at.time() < e for s, e in self.RUSH_HOURS)
        cap = 250 if is_rush else 200
        boarded = min(boarding, max(0, cap - trip.passengers))
        trip.passengers += boarded
        return boarding - boarded

    def start_trip(self, trip_id: str, train_id: str, driver_id: str, station_id: str, at: datetime, boarding: int = 0) -> int:
        if trip_id in self.trips or driver_id in self._active_driver or train_id in self._active_train or boarding < 0:
            raise ValueError("Duplicate trip/driver/train or negative boarding")
        last_fin = self._last_finish.get(driver_id)
        if last_fin is not None and at - last_fin < self.MIN_DRIVER_REST:
            raise ValueError("Driver rest violation")
        last_dep = self._last_depart.get(station_id)
        if last_dep is not None and at - last_dep < self.MIN_HEADWAY:
            raise ValueError("Station headway violation")
        trip = Trip(trip_id, train_id, driver_id, station_id, at)
        self.trips[trip_id] = trip
        self._active_driver[driver_id] = trip_id
        self._active_train[train_id] = trip_id
        return self._board(trip, at, boarding)

    def depart_station(self, trip_id: str, at: datetime) -> None:
        trip = self.trips[trip_id]
        if trip.status not in (TripStatus.AT_ORIGIN, TripStatus.AT_STATION):
            raise ValueError("Trip is not stopped at a station")
        if at - trip.last_event_at < self.MIN_DWELL:
            raise ValueError("Minimum 45s dwell time not met")
        trip.status = TripStatus.IN_TRANSIT
        trip.last_event_at = at
        self._last_depart[trip.station_id] = at

    def arrive_at_station(self, trip_id: str, station_id: str, at: datetime, alighting: int = 0, boarding: int = 0) -> int:
        trip = self.trips[trip_id]
        if trip.status != TripStatus.IN_TRANSIT or at < trip.last_event_at:
            raise ValueError("Trip must be in transit with monotonic timestamp")
        last_dep = self._last_depart.get(station_id)
        if last_dep is not None and at - last_dep < self.MIN_HEADWAY:
            raise ValueError("Station headway violation")
        if alighting < 0 or boarding < 0 or alighting > trip.passengers:
            raise ValueError("Invalid passenger counts")
        trip.status, trip.station_id, trip.last_event_at = TripStatus.AT_STATION, station_id, at
        trip.passengers -= alighting
        return self._board(trip, at, boarding)

    def _finish(self, trip_id: str, at: datetime, outcome: TripStatus) -> None:
        trip = self.trips[trip_id]
        if trip.status != TripStatus.AT_STATION:
            raise ValueError("Trip must be stopped at a post-origin station to finish")
        if at - trip.last_event_at < self.MIN_DWELL:
            raise ValueError("Minimum 45s dwell time not met")
        trip.status = outcome
        del self._active_driver[trip.driver_id]
        del self._active_train[trip.train_id]
        self._last_finish[trip.driver_id] = at

    def end_trip(self, trip_id: str, at: datetime) -> None:
        self._finish(trip_id, at, TripStatus.COMPLETED)

    def cancel_trip(self, trip_id: str, at: datetime) -> None:
        self._finish(trip_id, at, TripStatus.CANCELLED)
```

### Must-Pass Verification & Edge-Case Tests

- **Exact timing boundaries (Rules 2, 3, 5):** Depart/end at `44s` fails and `45s` passes; arrive/`start_trip` at `2m59s` after last departure fails and `3m00s` passes; driver starting next trip `1m59s` after `end_trip` or `cancel_trip` fails and `2m00s` passes.
- **Rush-hour capacity & no forced offloading (Rule 4):** Mon `07:00:00` and `09:29:59` allow `250`, while `09:30:00` and Sat `08:00:00` allow `200`; train carrying `240` arriving at `10:00` with `alighting=10, boarding=20` keeps `230` onboard and leaves `20` on platform; with `alighting=50, boarding=20` ends at `200` and leaves `10`.
- **Origin & in-transit finish rejection (Rule 6):** Calling `end_trip` or `cancel_trip` while `AT_ORIGIN` (even after 60s) or `IN_TRANSIT` raises `ValueError` without freeing driver/train.
- **Atomic rejection on bad arrival inputs:** Calling `arrive_at_station` with `alighting > passengers` or `at < departure_time` raises `ValueError` and leaves `trip.status == IN_TRANSIT`, `trip.station_id`, and `trip.last_event_at` completely untouched.
- **Active uniqueness & reuse (Rule 1):** Second active trip for same driver or same train raises `ValueError`; after `cancel_trip` + 2m rest, driver and train can both start a new trip cleanly.
