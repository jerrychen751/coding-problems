# Parking Lot - Interviewer Spec

- **Source:** `lld/systems/parking_lot.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Multi-level lot configuration, vehicle types and spot compatibility, spot assignment on entry, spot release on exit, real-time availability queries by level and vehicle type, and thread-safe concurrent entries/exits.
- **Out of scope:** Payment processing, hourly fee calculation, physical gate hardware, license plate OCR, reservation pre-booking, and persistent databases.

## Opening Prompt (Given Upfront)

Design an in-memory multi-level parking lot system. Each level contains parking spots that accommodate specific vehicle types such as motorcycles, cars, and trucks. The system assigns a parking spot when a vehicle enters, releases it when the vehicle exits, reports real-time spot availability to customers, and safely supports multiple concurrent entry and exit points.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Vehicle types:** Support three vehicle types: `MOTORCYCLE`, `CAR`, and `TRUCK`.
  - **Vehicle identity:** Each vehicle is uniquely identified by a non-empty `license_plate` string.
  - **Spot compatibility:** Each spot has an explicit spot size or set of allowed vehicle types. By default, a motorcycle fits in a motorcycle, compact/car, or large/truck spot; a car fits in a car or truck spot; a truck fits only in a truck spot.
  - **Spot identity:** Each spot has a unique identifier within the lot (or `(level_id, spot_id)` pair) and belongs to exactly one level.
  - **Entry and exit gates:** Multiple entry and exit points call into the same parking lot instance concurrently; you do not need to model physical gate proximity unless asked later.
- **Core Business Rules & Limits**
  - **Single active parking per vehicle:** A vehicle already parked in the lot cannot enter a second time until it exits.
  - **One vehicle per spot:** A spot holds at most one vehicle at a time, and a vehicle occupies exactly one spot (no multi-spot truck parking).
  - **Assignment preference:** Prefer the smallest compatible spot when available so larger spots stay free for larger vehicles; any deterministic level order (such as lowest level first) is fine.
  - **Availability display:** Customers query available spot counts per level and per vehicle type, counting every currently free spot that can accommodate that vehicle type (so one free truck spot counts as available for truck, car, and motorcycle).
  - **Lot configuration:** Levels and spots are configured at initialization and do not change dynamically during normal operation.
- **Exact Boundaries & Edge Cases**
  - **Lot full:** If no compatible spot is available on any level, entry fails cleanly without modifying state.
  - **Duplicate entry:** Attempting to enter with a `license_plate` that is already parked is rejected and leaves the existing assignment untouched.
  - **Unknown exit:** Attempting to exit with a `license_plate` that is not currently parked is rejected cleanly as a no-op or error.
  - **Empty inputs:** Reject empty `license_plate` strings and reject initializing a lot with duplicate spot IDs on the same level.
  - **Zero capacity level:** A level with zero spots is valid and simply reports zero availability.
- **API, Return Values & Error Contracts**
  - **Core operations:** `enter(vehicle)` returns a ticket or assigned spot reference (or `None` / raises a clear error when full), `exit(license_plate)` releases the spot and returns confirmation or the freed spot, and `get_availability()` returns current available counts.
  - **Caller consistency:** Pick either exceptions or `None`/boolean return values for expected failures like lot full or unknown exit, and apply that contract consistently across methods.
  - **Read isolation:** Returning availability or spot details must not expose internal collections that callers can mutate to corrupt lot state.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory for a single process; no database or disk storage.
  - **Time:** Timestamps are not required in the baseline since billing is out of scope, though storing an entry timestamp on a ticket is optional.
  - **Concurrency:** Multiple entry and exit threads call `enter`, `exit`, and `get_availability` concurrently. No two vehicles may ever be assigned the same spot, and a vehicle must not enter twice concurrently.
- **Scale & Non-Functional Targets**
  - **Lot size:** Up to 10 levels and ~5,000 total spots.
  - **Throughput:** Hundreds of concurrent entry/exit/availability calls per second.
  - **Performance target:** Entry, exit, and availability queries should avoid scanning every spot in the lot on every call.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Lock granularity:** Single coarse lot-wide lock vs. per-level locks with a lot-level active-vehicle guard (probe deadlock ordering and consistency of cross-level availability reads).
- **Spot assignment policy:** Tightest-fit (smallest compatible spot) vs. first-available vs. closest-to-entry-gate, and how to keep the assignment rule easy to change without rewriting entry logic.
- **Tracking free spots:** Scanning spots per level vs. indexing free spots by spot size or compatible vehicle type, and the bookkeeping tradeoff when a spot accepts multiple vehicle types.
- **Ticket vs. direct plate lookup:** Issuing a `ParkingTicket` object vs. keying exits directly by `license_plate`, and what happens if a ticket is lost.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Multi-gate proximity assignment:** Add multiple entry gates at different positions; each gate must now assign the nearest available compatible spot rather than an arbitrary spot on the lowest level. Ask what changes in their classes and concurrency model.
- **Spot reservation & EV charging:** Add EV spots that only electric vehicles can use and allow a 15-minute pre-booking hold before arrival. Ask how availability counts, expiration, and entry validation adapt.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Walk me through what happens if two cars with the same license plate, or two different cars when only one spot remains, call `enter()` at the exact same instant.
- **Level 2 (Constraint or property reminder):** Checking whether a vehicle is already parked is a lot-wide invariant, whereas claiming a spot happens inside a single level. How do those two checks stay atomic without blocking unrelated levels forever?
- **Level 3 (Conceptual pivot):** Separate the lot-wide active-vehicle guard from per-level spot allocation, or group unoccupied spots by size/compatibility so allocation does not linearly scan occupied spots.
- **Level 4 (Direct rescue):** Maintain a lot-wide active-plate registry protected by a lock (reserving the plate before probing levels and rolling back if all levels are full), and on each level keep free spots bucketed by spot type under a per-level lock.

## Optimal Clarifying Questions (Candidate Checklist)

- **Spot-to-vehicle compatibility:** "Can smaller vehicles park in larger spots (e.g., motorcycle in car/truck spot, car in truck spot), and should we prefer the smallest compatible spot first?" (Default: yes, tightest-fit first so large spots remain free for trucks.)
- **Billing & tickets scope:** "Are hourly billing, payment processing, and physical gate sensors out of scope so we focus on allocation, release, availability, and concurrency?" (Default: yes.)
- **Availability semantics:** "Should `get_availability()` return free spots per level per vehicle type (including larger compatible spots)?" (Default: yes, compatible free counts per level and vehicle type.)
- **Duplicate entry & unknown exit contract:** "Should duplicate `enter()` for an already-parked license plate or `exit()` for an unparked plate raise an error or return `None`?" (Default: pick one consistent contract, e.g. return `None` or raise `ValueError`, never corrupt state.)
- **Concurrency & lot scale:** "Should multiple concurrent entry/exit gates operate without a single global bottleneck across ~10 levels and ~5,000 spots?" (Default: yes, lot-wide active-plate reservation + per-level locks.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ParkingLot (1)
  -> levels: list[ParkingLevel]
  -> active_vehicles: dict[str, ParkingLevel | None]  (None = in-flight entry reservation)
  -> _lock: threading.Lock

ParkingLevel (1)
  -> level_id: int
  -> free_by_size: dict[SpotSize, dict[str, ParkingSpot]]
  -> occupied_by_plate: dict[str, ParkingSpot]
  -> _lock: threading.Lock

ParkingSpot -> spot_id: str, size: SpotSize, vehicle: Vehicle | None
Vehicle     -> license_plate: str, vehicle_type: VehicleType
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Trim AlgoMaster's 14-file hierarchy:** `lld/solutions/python/parkinglot/` creates an abstract `Vehicle` base plus separate `bike.py`, `car.py`, `truck.py` subclasses, `FeeStrategy`, `ParkingStrategy`, `ParkingTicket`, and a `Singleton` `ParkingLot`. Because vehicles differ only by `VehicleType` and have zero polymorphic behavior, a single frozen `Vehicle(license_plate, vehicle_type)` dataclass removes 4 files immediately.
- **Keep tightest-fit ordering simple:** A static compatibility map `COMPATIBLE_SIZES: dict[VehicleType, tuple[SpotSize, ...]]` (e.g., `CAR -> (SpotSize.COMPACT, SpotSize.LARGE)`) enforces smallest-fit-first cleanly in 3 lines without a Strategy class explosion.
- **Align with `lld/systems/parking_lot.py` two-phase plate reservation:** Notice how `lld/systems/parking_lot.py` reserves `self.vehicles[plate] = None` under the lot lock before iterating levels so two concurrent `enter()` calls for the same plate cannot double-park, while never holding the lot lock during per-level locking (preventing deadlocks). Improving on the repo's starter by bucketing free spots by `SpotSize` instead of duplicating spots across all compatible `VehicleType` dicts also guarantees tightest-fit allocation cleanly!

### Data Structures, Invariants & Complexity

- **Per-level spot buckets:** `free_by_size[spot_size]: dict[str, ParkingSpot]` supports O(1) pop and O(1) re-insertion on exit without scanning occupied spots.
- **Lot-wide plate guard:** `active_vehicles[plate]` holds `None` while probing levels (blocking duplicate entry and premature exit), transitions to `level` on success, and deletes on full-lot rollback.
- **Key invariants:**
  - Lock acquisition is never nested (`lot._lock` and `level._lock` are acquired sequentially, never simultaneously), making deadlocks impossible.
  - A spot is in `free_by_size[spot.size]` iff `spot.vehicle is None`.
  - Every `plate` in `active_vehicles` with a non-`None` level appears in exactly one `level.occupied_by_plate`.
- **Complexity:** `enter()` is O(L) across L levels (O(1) per level); `exit()` is O(1); `get_availability()` is O(L * num_spot_sizes).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import threading

class VehicleType(str, Enum):
    MOTORCYCLE, CAR, TRUCK = "MOTORCYCLE", "CAR", "TRUCK"

class SpotSize(str, Enum):
    SMALL, COMPACT, LARGE = "SMALL", "COMPACT", "LARGE"

COMPATIBLE: dict[VehicleType, tuple[SpotSize, ...]] = {
    VehicleType.MOTORCYCLE: (SpotSize.SMALL, SpotSize.COMPACT, SpotSize.LARGE),
    VehicleType.CAR: (SpotSize.COMPACT, SpotSize.LARGE),
    VehicleType.TRUCK: (SpotSize.LARGE,),
}

@dataclass(frozen=True)
class Vehicle:
    license_plate: str
    vehicle_type: VehicleType

@dataclass
class ParkingSpot:
    spot_id: str
    size: SpotSize
    vehicle: Vehicle | None = None

class ParkingLevel:
    def __init__(self, level_id: int, spots: list[ParkingSpot]) -> None:
        self.level_id, self._lock = level_id, threading.Lock()
        self._free: dict[SpotSize, dict[str, ParkingSpot]] = {s: {} for s in SpotSize}
        self._occupied: dict[str, ParkingSpot] = {}
        for s in spots:
            self._free[s.size][s.spot_id] = s

    def park(self, vehicle: Vehicle) -> ParkingSpot | None:
        with self._lock:
            for size in COMPATIBLE[vehicle.vehicle_type]:
                if self._free[size]:
                    sid, spot = next(iter(self._free[size].items()))
                    del self._free[size][sid]
                    spot.vehicle = vehicle
                    self._occupied[vehicle.license_plate] = spot
                    return spot
            return None

    def leave(self, license_plate: str) -> ParkingSpot | None:
        with self._lock:
            spot = self._occupied.pop(license_plate, None)
            if spot is None:
                return None
            spot.vehicle = None
            self._free[spot.size][spot.spot_id] = spot
            return spot

class ParkingLot:
    def __init__(self, levels: list[ParkingLevel]) -> None:
        self._levels, self._lock = levels, threading.Lock()
        self._vehicles: dict[str, ParkingLevel | None] = {}

    def enter(self, vehicle: Vehicle) -> ParkingSpot | None:
        if not vehicle.license_plate.strip():
            raise ValueError("Empty license plate")
        with self._lock:
            if vehicle.license_plate in self._vehicles:
                return None
            self._vehicles[vehicle.license_plate] = None
        for level in self._levels:
            spot = level.park(vehicle)
            if spot is not None:
                with self._lock:
                    self._vehicles[vehicle.license_plate] = level
                return spot
        with self._lock:
            self._vehicles.pop(vehicle.license_plate, None)
        return None

    def exit(self, license_plate: str) -> ParkingSpot | None:
        with self._lock:
            level = self._vehicles.get(license_plate)
            if level is None:
                return None
            del self._vehicles[license_plate]
        return level.leave(license_plate)
```

### Must-Pass Verification & Edge-Case Tests

- **Tightest-fit preference:** Level has 1 `SMALL`, 1 `COMPACT`, and 1 `LARGE` spot -> motorcycle takes `SMALL`, car takes `COMPACT`, truck takes `LARGE`; if `SMALL` is occupied, a second motorcycle falls back to `COMPACT`.
- **Full-lot rollback on duplicate guard:** When lot is full, `enter(car)` returns `None` and removes the temporary plate reservation so the same car can enter later after another car exits.
- **Duplicate entry & unknown exit:** Entering the same `license_plate` twice rejects the second call without freeing the first spot; exiting an unparked plate returns `None` cleanly.
- **Availability consistency:** Freeing 1 `LARGE` spot increases availability by 1 for `TRUCK`, `CAR`, and `MOTORCYCLE` on that level; caller mutating the returned availability dict does not affect internal state.
- **Concurrent gate stress test:** 50 threads concurrently enter and exit 20 cars on a 5-spot lot -> never more than 5 parked vehicles, zero duplicate spot assignments, zero deadlocks.
