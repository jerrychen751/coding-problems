# Elevator System - Interviewer Spec

- **Source:** lld/systems/elevator_system.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Multi-elevator controller serving a building with configurable floor range (e.g., floors `0..N-1`) and `K` elevators, each with a maximum rider capacity.
  - Submitting ride requests (pickup floor and destination floor) and dispatching each request to an optimal elevator based on direction of travel, proximity, and capacity.
  - Discrete simulation stepping (`tick` / `step`) moving elevators floor-by-floor, boarding and offloading passengers, updating direction, and serving multiple concurrent requests.
  - Modular separation between the central scheduler/controller and individual elevator state/movement.
- **Out of scope:**
  - Physical hardware controls (motors, door open/close timers, weight load cells, floor LED panels).
  - Real-time wall-clock threading/sleeps (use deterministic discrete ticks so movement and scheduling are cleanly testable).
  - Card-key restricted floors, express sky-lobbies, and emergency/firefighter modes in v1 (strong mid-round wrenches).
  - Graphical UI and persistence.

## Opening Prompt (Given Upfront)

Design an elevator system with multiple elevators serving multiple floors, where each elevator enforces a maximum capacity limit. Users can request an elevator from any floor and select a destination floor. The system must efficiently schedule and move elevators to minimize waiting time, prioritize requests based on direction of travel and proximity, and handle multiple concurrent requests cleanly.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Building and floors:** Floors are numbered consecutively from `0` (ground) to `num_floors - 1` (no negative basement floors unless the candidate prefers configurable `min_floor..max_floor`; default `0..num_floors - 1`).
  - **Request granularity:** Each request represents 1 passenger with `(start_floor, end_floor)` (destination-dispatch style, where direction `UP` or `DOWN` is inferred from `start_floor` vs. `end_floor`). If the candidate asks about classic two-step hall button (`floor, UP/DOWN`) plus inside-cab button (`end_floor`), confirm they may use destination-dispatch `(start_floor, end_floor)` to simplify capacity checks, or two-step if they prefer.
  - **Capacity:** Measured as integer passenger count (`max_capacity > 0`, e.g., 8 riders per elevator).
  - **Elevator states:** Each elevator tracks its ID, current floor (starts at floor `0`), direction (`UP`, `DOWN`, `IDLE`), current onboard riders, and assigned upcoming stops/pickups.
- **Core Business Rules & Limits**
  - **Movement speed:** 1 floor per discrete time tick; boarding and offloading at a stop happen instantaneously at the start (or end) of the tick at that floor.
  - **Scheduling priority:** Prefer an elevator moving in the same direction whose path will pass `start_floor` (without reversing) and that has capacity for the entire segment `[start_floor, end_floor]`, breaking ties by nearest current floor. Next, prefer the nearest `IDLE` elevator. If no elevator can accept immediately (e.g., all busy in opposite directions or full), keep the request pending and assign it as soon as an elevator becomes eligible.
  - **Capacity accounting along the route:** An elevator must never exceed `max_capacity` on any floor segment. Note that a rider offloading at floor 5 frees a slot for a new rider boarding at floor 5.
  - **Idle behavior:** When an elevator finishes all assigned pickups and drop-offs, it becomes `IDLE` and stays at its last floor (unless explicitly configured to return to ground floor `0` for up-peak positioning).
  - **Direction reversal:** An elevator continuing `UP` finishes stops above before reversing to `DOWN` (and vice versa), avoiding thrashing back and forth.
- **Exact Boundaries & Edge Cases**
  - **Same-floor request:** A request with `start_floor == end_floor` is invalid and should be rejected cleanly.
  - **Out-of-bounds floors:** Any `start_floor` or `end_floor` outside `[0, num_floors - 1]` is rejected cleanly.
  - **Zero elevators or non-positive capacity:** Reject invalid system configuration (`num_elevators <= 0`, `num_floors < 2`, `max_capacity <= 0`).
  - **Pickup at current floor:** If an `IDLE` or same-direction elevator is already at `start_floor` with available capacity, it can board the rider immediately without overshooting.
  - **Simultaneous board + alight at same floor:** Always process offloading (`end_floor == curr_floor`) before boarding (`start_floor == curr_floor`) so freed capacity is usable immediately on that tick.
  - **Full elevator passing a waiting rider:** If an elevator passes `start_floor` already at `max_capacity`, it must not accept/board that rider (the request remains pending or goes to another elevator).
- **API, Return Values & Error Contracts**
  - **Submit request:** `request_elevator(start_floor, end_floor)` validates inputs and accepts/assigns (or holds as pending) the request, returning a request ID or assignment status.
  - **Simulation step:** `step()` / `tick()` advances all elevators by 1 tick and dispatches any newly eligible pending requests.
  - **Inspection:** Expose read-only status for each elevator (current floor, direction, rider count, pending stops) so callers and tests can assert invariants without mutating elevator internals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Deterministic integer tick/step model (1 tick = 1 floor); no wall-clock sleeps.
  - **Concurrency:** Primarily single-threaded discrete simulation for core testing; if the candidate asks about concurrent external callers submitting requests while stepping, confirm thread-safe request intake / step synchronization is welcome if simple.
- **Scale & Non-Functional Targets**
  - **Target scale:** 10-100 floors, 2-20 elevators, up to ~20 riders per elevator, hundreds of requests per simulation run.
  - **Latency expectations:** Dispatching a request and advancing one tick should be fast (proportional to number of elevators and active stops, never exponential).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Scheduling policy pluggability:** If asked which exact scheduling algorithm (nearest car, SCAN/LOOK, destination-grouped) to implement, reflect back: "What tradeoffs do you see between wait time, fairness/starvation, and simplicity, and how would you keep the scheduler swappable?"
- **Responsibility split (Controller vs. Elevator):** If asked whether the central controller should move elevators step-by-step or each elevator should advance its own state on `tick()`, ask which separation keeps invariants cleaner and easier to test.
- **Hall-call vs. destination-dispatch:** If asked whether riders specify destination before boarding or after boarding, ask how each changes capacity checking and dispatch optimality.
- **Idle positioning:** If asked whether idle elevators stay where they stop or return to floor 0, ask how traffic patterns (morning up-peak vs. midday inter-floor) affect that choice.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Starvation under heavy directional traffic):** During morning rush hour, a constant stream of `UP` requests arrives between floors 0 and 15 while one rider waits at floor 18 to go `DOWN` to floor 0. Does your scheduler ever starve floor 18, and how do you bound maximum wait time?
- **Wrench 2 (Maintenance / emergency mode + floor restrictions):** Elevator 2 goes into `MAINTENANCE` mode mid-trip (must offload current riders safely at the nearest floor or finish drop-offs without taking new pickups), and Elevator 1 is now designated an express car serving only floor `0` and floors `10..20`. What changes in your entities and dispatch logic?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Suppose Elevator 1 has capacity 2, is going `UP` from floor 0 with two riders going `0 -> 3`, and a new request arrives for `5 -> 8`. Should Elevator 1 be allowed to accept `5 -> 8`?
- **Level 2 (Constraint or property reminder):** Checking `len(riders) + len(reserved) < max_capacity` globally is overly strict (or wrong if not checked per segment): capacity depends on how many riders are onboard on each overlapping floor interval, and alighting must happen before boarding at the same floor.
- **Level 3 (Conceptual pivot):** Separate request assignment (controller picks an eligible elevator or holds the request pending) from elevator motion (elevator manages its own `tick()`: offload -> board -> recompute direction -> move 1 floor) and check capacity across the exact floor interval `[start_floor, end_floor)`.
- **Level 4 (Direct rescue):** Give `ElevatorSystem` the elevator collection, pending requests, and a pluggable dispatch selector; give each `Elevator` `curr_floor`, `direction`, `riders`, and `assigned_pickups`; on each `tick()`, first offload `end_floor == curr_floor`, then board `start_floor == curr_floor`, then update direction based on remaining targets above/below, then move `+-1` floor, and re-attempt assigning pending requests.

## Optimal Clarifying Questions (Candidate Checklist)

- **Destination-dispatch vs. two-step hall call:** "Does a request provide `(start_floor, end_floor)` upfront, or separate hall-call direction plus inside-cab destination?" -> Default: destination-dispatch `(start_floor, end_floor)` so capacity is verifiable across the entire trip segment.
- **Discrete tick simulation vs. background threads:** "Should movement use deterministic discrete `tick()` steps (1 floor/tick) rather than wall-clock sleeps?" -> Default: deterministic `tick()` steps for clean, reproducible tests.
- **Per-segment capacity accounting:** "If an elevator has capacity 2 and two riders alight at floor 5, can it accept a pre-assigned pickup at floor 5 -> 8?" -> Default: yes, enforce capacity per floor segment `[start, end)` and always offload before boarding on the same floor.
- **Scheduling priority and overflow queue:** "How should we choose among multiple elevators, and what happens if all elevators are full or moving the wrong way?" -> Default: nearest eligible same-direction elevator passing `start_floor`, then nearest `IDLE` elevator, otherwise hold in a pending queue retried on each tick.
- **Floor bounds and idle resting policy:** "What is the floor numbering range, and do idle elevators rest at their last stop or return to floor `0`?" -> Default: `0..num_floors - 1`, idle elevators stay at their last stop unless configured to return to `0`.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `Direction(Enum)`: `UP`, `DOWN`, `IDLE`.
  - `RideRequest` (frozen dataclass): `request_id: int`, `start_floor: int`, `end_floor: int`, `timestamp: int`, property `direction: Direction`.
  - `Elevator`: `elevator_id: int`, `max_capacity: int`, `curr_floor: int = 0`, `direction: Direction = IDLE`, `riders: list[RideRequest]` (onboard), `reserved: list[RideRequest]` (assigned pickups); methods `can_accept(req) -> bool`, `assign(req) -> None`, `tick() -> None`, `status_snapshot()`.
  - `DispatchPolicy(Protocol)`: `select(req: RideRequest, elevators: list[Elevator]) -> Elevator | None`.
  - `ElevatorSystem`: owns `elevators: dict[int, Elevator]` (`1 -> *`), `pending: deque[RideRequest]`, `num_floors: int`, `policy: DispatchPolicy`; methods `request_elevator(start_floor, end_floor, ts=0) -> int`, `tick() -> None`, `get_status()`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/elevatorsystem/`) makes `ElevatorSystem` a global `Singleton`, spawns live threads with `time.sleep` (non-deterministic tests), creates 3 `ElevatorState` subclasses (`IdleState`, `MovingUpState`, `MovingDownState`) plus an `ElevatorObserver`/`Display` hierarchy, and omits per-floor-segment capacity enforcement.
  - For a 45-minute Python interview (matching the clean core in `lld/systems/elevator_system.py`), drop the Singleton, background threads, state classes, and print observers; invest the time in exact per-segment capacity checks, clean `offload -> board -> direction -> move` tick order, and a pluggable `DispatchPolicy`.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `elevators: dict[int, Elevator]`, `pending: deque[RideRequest]`, and per-elevator `riders` + `reserved` lists (typically small: `<= max_capacity` onboard).
  - Key invariants: `0 <= curr_floor < num_floors`; at every floor segment `[f, f+1)` along an elevator's sweep, active onboard riders never exceed `max_capacity`; at every stop, offloading happens strictly before boarding; every assigned non-idle elevator strictly finishes stops in its current direction before reversing (LOOK/SCAN discipline, no thrashing).
  - Concurrency boundary: deterministic single-threaded discrete simulation by default; if external callers submit requests concurrently, a single `Lock` on `ElevatorSystem` around `request_elevator` and `tick` suffices at this scale.
  - Complexity: `can_accept` O(F * R) or O(R log R) via sweep-line over the elevator's active trips; `request_elevator` O(E * R); `tick` O(E * R + P * E) to advance elevators and retry pending requests.
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

class Direction(Enum):
    UP = 1
    DOWN = -1
    IDLE = 0

@dataclass(frozen=True)
class RideRequest:
    request_id: int
    start_floor: int
    end_floor: int

    @property
    def direction(self) -> Direction:
        return Direction.UP if self.end_floor > self.start_floor else Direction.DOWN

@dataclass
class Elevator:
    elevator_id: int
    max_capacity: int
    curr_floor: int = 0
    direction: Direction = Direction.IDLE
    riders: list[RideRequest] = field(default_factory=list)
    reserved: list[RideRequest] = field(default_factory=list)

    def can_accept(self, req: RideRequest) -> bool:
        active = self.riders + self.reserved
        if self.direction == Direction.IDLE or not active:
            return True
        if req.direction != self.direction or any(r.direction != req.direction for r in active):
            return False
        if req.direction == Direction.UP and req.start_floor < self.curr_floor:
            return False
        if req.direction == Direction.DOWN and req.start_floor > self.curr_floor:
            return False
        # Sweep-line check ensures occupancy stays <= max_capacity on every floor segment
        lo, hi = min(req.start_floor, req.end_floor), max(req.start_floor, req.end_floor)
        for floor in range(lo, hi):
            occ = sum(1 for r in active if min(r.start_floor, r.end_floor) <= floor < max(r.start_floor, r.end_floor))
            if occ >= self.max_capacity:
                return False
        return True

    def assign(self, req: RideRequest) -> None:
        self.reserved.append(req)
        if self.direction == Direction.IDLE:
            if req.start_floor > self.curr_floor:
                self.direction = Direction.UP
            elif req.start_floor < self.curr_floor:
                self.direction = Direction.DOWN
            else:
                self.direction = req.direction

    def tick(self) -> None:
        # Offload before boarding so freed slots are available immediately on this floor
        self.riders = [r for r in self.riders if r.end_floor != self.curr_floor]
        boarding = [r for r in self.reserved if r.start_floor == self.curr_floor]
        self.riders.extend(boarding)
        self.reserved = [r for r in self.reserved if r.start_floor != self.curr_floor]
        targets = [r.end_floor for r in self.riders] + [r.start_floor for r in self.reserved]
        if not targets:
            self.direction = Direction.IDLE
            return
        above = any(t > self.curr_floor for t in targets)
        below = any(t < self.curr_floor for t in targets)
        if self.direction == Direction.UP and not above:
            self.direction = Direction.DOWN if below else Direction.IDLE
        elif self.direction == Direction.DOWN and not below:
            self.direction = Direction.UP if above else Direction.IDLE
        elif self.direction == Direction.IDLE:
            self.direction = Direction.UP if above else Direction.DOWN
        self.curr_floor += self.direction.value

class ElevatorSystem:
    def __init__(self, num_floors: int, num_elevators: int, max_capacity: int) -> None:
        if num_floors < 2 or num_elevators <= 0 or max_capacity <= 0:
            raise ValueError("Invalid building configuration")
        self._num_floors = num_floors
        self._elevators = [Elevator(i, max_capacity) for i in range(num_elevators)]
        self._pending: deque[RideRequest] = deque()
        self._seq = 0

    def request_elevator(self, start_floor: int, end_floor: int) -> int:
        if not (0 <= start_floor < self._num_floors and 0 <= end_floor < self._num_floors) or start_floor == end_floor:
            raise ValueError("Invalid floor request")
        self._seq += 1
        req = RideRequest(self._seq, start_floor, end_floor)
        if not self._try_dispatch(req):
            self._pending.append(req)
        return req.request_id

    def _try_dispatch(self, req: RideRequest) -> bool:
        eligible = [e for e in self._elevators if e.can_accept(req)]
        if not eligible:
            return False
        # Prefer same-direction moving cars over IDLE, then nearest current floor
        best = min(eligible, key=lambda e: (e.direction == Direction.IDLE, abs(e.curr_floor - req.start_floor)))
        best.assign(req)
        return True

    def tick(self) -> None:
        for e in self._elevators:
            e.tick()
        for _ in range(len(self._pending)):
            req = self._pending.popleft()
            if not self._try_dispatch(req):
                self._pending.append(req)
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Per-segment capacity reuse (offload before board):** Capacity `2`; two riders go `0 -> 3`; third rider requests `3 -> 6`; assert elevator accepts `3 -> 6`, offloads both riders at floor `3`, boards the third rider at floor `3`, and never exceeds `2` onboard.
  - **Full-segment rejection & pending retry:** Capacity `1`; Elevator 0 carries `0 -> 5`; request `2 -> 6` arrives; assert it stays in `pending` (not double-loaded), then dispatches and completes once Elevator 0 becomes eligible.
  - **Same-direction priority over idle:** Elevator 0 is moving `UP` at floor `3` heading to `8`; Elevator 1 is `IDLE` at floor `2`; request `4 -> 7` arrives; assert Elevator 0 is chosen over Elevator 1.
  - **Immediate pickup at current floor:** Idle elevator sits at floor `4`; request `4 -> 1` arrives; assert on the next tick it boards at `4` and moves `DOWN` to `3` without overshooting.
  - **Boundary validation:** Same-floor (`3 -> 3`), negative floor (`-1 -> 2`), out-of-range floor (`0 -> num_floors`), or `max_capacity <= 0` all raise `ValueError`.
