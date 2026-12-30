# Traffic Signal Control System - Interviewer Spec

- **Source:** `lld/systems/todo_traffic_signal.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Single multi-road intersection (e.g., 4 approaches grouped into non-conflicting phases such as North-South and East-West), `RED` / `YELLOW` / `GREEN` signal states with configurable durations, safe state transitions (including mandatory yellow and optional all-red clearance before conflicting green), dynamic duration adjustment based on traffic conditions, emergency vehicle override with safe preemption and clean recovery, and deterministic clock/tick simulation.
- **Out of scope:** Multi-intersection green-wave city coordination (good mid-round wrench), physical GPIO/hardware drivers, computer-vision camera feeds, pedestrian crosswalk countdown UIs, and persistent telemetry databases.

## Opening Prompt (Given Upfront)

Design an in-memory traffic signal control system for a multi-road intersection. The system controls red, yellow, and green signals with configurable durations that can adjust to traffic conditions, transitions smoothly and safely between signals, detects and handles approaching emergency vehicles (such as ambulances or fire trucks), and stays extensible for future intersection features.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Intersection & roads:** Model a standard 4-way intersection (`NORTH`, `SOUTH`, `EAST`, `WEST`) organized into mutually exclusive signal phases/groups (default: `NORTH_SOUTH` and `EAST_WEST`; support arbitrary configured road groups if kept clean).
  - **Signal states:** Each road's light is in one of `RED`, `YELLOW`, or `GREEN`.
  - **Phase timings:** Each phase has configurable `green_duration`, `yellow_duration`, and optional `all_red_clearance` duration in positive integer seconds (e.g., default 30s green, 5s yellow, 2s all-red).
  - **Traffic conditions:** External sensors or callers report traffic density/queue metrics per road or phase (e.g., `LOW`, `MEDIUM`, `HIGH` or vehicle counts) which adjust green duration within safe `[min_green, max_green]` bounds.
  - **Emergency events:** An emergency event specifies the approaching `road_id` (and unique `emergency_id` or vehicle ID) plus explicit clear/passed notification (`clear_emergency(emergency_id)`).
- **Core Business Rules & Limits**
  - **Safety invariant (hardest rule):** Two conflicting roads/phases must NEVER show `GREEN` (or `GREEN` and `YELLOW`) at the same time. Before a conflicting phase turns `GREEN`, the currently active phase must transition through `YELLOW` (and any configured all-red clearance) to `RED`.
  - **Normal cycle:** Active phase runs `GREEN -> YELLOW -> RED` (with optional all-red clearance), then advances round-robin to the next phase turning `GREEN`.
  - **Dynamic timing adjustment:** Traffic updates adjust the configured or next-cycle green duration (or extend the current green up to `max_green`), strictly clamped to `[min_green, max_green]` (default `[10s, 90s]`) so no direction is starved forever.
  - **Emergency preemption safety:** When an emergency vehicle approaches a road:
    - If that road's phase is already `GREEN`, hold it `GREEN` until the emergency clears.
    - If a conflicting phase is currently `GREEN`, do NOT snap it straight to `RED` instantly - transition the conflicting phase through its safety `YELLOW` (and all-red clearance, default 2s) first, then switch the emergency road's phase to `GREEN` and hold until cleared.
    - Once all active emergencies clear, resume normal cycling smoothly (avoiding starving the interrupted phase).
- **Exact Boundaries & Edge Cases**
  - **Multiple simultaneous emergencies:** If emergencies arrive on two conflicting roads (e.g., North then East), serve them safely one at a time in strict FIFO order - NEVER grant green to both conflicting roads simultaneously.
  - **Emergency clears before preemption finishes:** If an emergency is cleared while the conflicting road is still in yellow, complete the safe yellow transition or resume cleanly without violating safety invariants.
  - **Invalid durations:** Reject non-positive green or yellow durations, negative clearance durations, or `min_green > max_green`.
  - **Zero or negative time ticks:** Reject negative elapsed time steps; a `0`-second tick is a safe no-op.
  - **Unknown road / duplicate emergency clear:** Reject unknown `road_id`s; clearing an already-cleared emergency fails cleanly or is idempotent.
- **API, Return Values & Error Contracts**
  - **Core operations:** `configure_phase_timing(phase_id, green_s, yellow_s)`, `update_traffic(road_id, density_or_count)`, `trigger_emergency(emergency_id, road_id)`, `clear_emergency(emergency_id)`, `tick(elapsed_seconds)` (or `advance_to(timestamp)`), `get_signal_states()` returning a mapping of road to signal color.
  - **Error handling:** Raise explicit domain errors for invalid durations, unknown roads, conflicting initial phase setup, or negative time steps.
  - **Read snapshots:** `get_signal_states()` returns a copy of current light colors so callers cannot mutate light states directly and break the safety invariant.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process controller.
  - **Time:** Drive transitions via deterministic discrete time steps (`tick(dt)` or injected clock) rather than `time.sleep()`, so safety invariants, yellow clearances, and emergency preemption can be tested instantaneously and reproducibly.
  - **Concurrency:** Traffic sensor updates, emergency triggers, configuration changes, and timer ticks may arrive from concurrent threads. All state transitions and reads of `get_signal_states()` must see a consistent, conflict-free intersection snapshot.
- **Scale & Non-Functional Targets**
  - **Target scale:** Single intersection with 2 to 8 roads/phases in baseline; ticks at 1 Hz or event-driven intervals.
  - **Reliability target:** Every public operation must preserve the conflict-free safety invariant as a post-condition; O(number of roads) per transition.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **State modeling:** Modeling transitions at the individual light level vs. at the intersection phase level, and why intersection-level coordination makes the conflict-free invariant far harder to violate.
- **Time advancement model:** Event-driven `tick(dt)` / injected clock vs. a background scheduler loop, and how large `dt` jumps (e.g., `tick(40)` spanning green -> yellow -> next green) should be handled.
- **Adaptive timing policy:** Hardcoding density-to-seconds math inside the controller vs. isolating timing calculation behind a pluggable timing policy component.
- **Conflicting emergency queue policy:** FIFO preemption queue vs. priority-based emergency preemption, and how to restore normal rotation afterward without starving cross-traffic.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Protected left-turn & pedestrian phases:** Add a dedicated protected left-turn phase (e.g., `NS_LEFT` before `NS_THROUGH`) plus a pedestrian walk request button that only triggers on the next safe phase boundary with minimum walk + flashing-don't-walk clearance. Ask how their phase model and conflict rules adapt.
- **Sensor failure / fail-safe flashing mode:** Add a hardware fault event (`enter_failsafe()`) where the controller transitions safely to flashing-red on all approaches (four-way stop) and requires an explicit operator reset to resume normal operation, plus discuss handling conflicting emergency overrides while in fail-safe.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Suppose North-South is currently `GREEN` with 20 seconds left and an ambulance approaches from East. What color are all four lights 1 second later in your design?
- **Level 2 (Constraint or property reminder):** Safety is an intersection-wide invariant across roads, not an isolated property of one light. If each road advances its own timer independently, how can an emergency or timing change cause two conflicting greens?
- **Level 3 (Conceptual pivot):** Make the intersection controller own a single active phase and sub-state (`GREEN -> YELLOW -> ALL_RED`), derive every road's color from that single source of truth, and handle emergencies by cutting remaining green time short so yellow/clearance still runs before switching.
- **Level 4 (Direct rescue):** Model `IntersectionController` with a list of mutually exclusive `SignalPhase`s, a single current phase + sub-state (`GREEN`, `YELLOW`, `ALL_RED`) + remaining time counter, an active emergency queue, and a synchronized `tick(dt)` loop that always runs `YELLOW` (and `ALL_RED`) before switching active phase to an emergency or next regular phase.

## Optimal Clarifying Questions (Candidate Checklist)

- **Intersection-level phase coordination vs. independent lights:** "Should we group non-conflicting approaches into mutually exclusive phases (e.g., `NORTH_SOUTH` and `EAST_WEST`) owned by one intersection controller so conflicting greens are structurally impossible?" (Default: yes.)
- **Mandatory safety clearance on emergency preemption:** "When an emergency approaches on a red road while a conflicting phase is `GREEN`, must the active phase still complete its `YELLOW` and `ALL_RED` clearance before switching?" (Default: yes, never snap `GREEN -> RED` instantaneously.)
- **Deterministic simulation vs. real sleeps:** "Should time advance via deterministic `tick(elapsed_seconds)` rather than `time.sleep()`?" (Default: yes.)
- **Adaptive timing clamps:** "Should traffic density updates adjust green duration strictly within `[min_green, max_green]` (e.g., `[10s, 90s]`) to prevent starvation?" (Default: yes.)
- **Multiple simultaneous emergencies:** "If two conflicting roads report emergencies at once, should they be served strictly one at a time in FIFO order?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
IntersectionController (1)
  -> phases: list[SignalPhase(phase_id, roads: frozenset[Road], green_s, yellow_s, all_red_s, min_green_s, max_green_s)]
  -> road_to_phase: dict[Road, int]
  -> active_phase_idx: int
  -> sub_state: PhaseSubState (GREEN | YELLOW | ALL_RED)
  -> remaining_s: int
  -> emergency_queue: deque[tuple[str, int]]   ((emergency_id, phase_idx), FIFO)
  -> active_emergencies: set[str]
  -> _lock: threading.Lock
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Collapse AlgoMaster's 11-file unsafe design:** `lld/solutions/python/trafficsignalsystem/` splits `SignalState`, `IntersectionState`, `Observer`, `TrafficLight`, and a `Singleton` `TrafficControlSystem` across 11 files and uses `time.sleep()` threads - making deterministic testing impossible and scattering the single safety invariant across independent light objects.
- **Single source of truth makes conflicting greens unrepresentable:** Instead of storing mutable colors on 4 separate `TrafficLight` objects and hoping observers stay synced, derive `get_signal_states()` directly from `(active_phase_idx, sub_state)`: every road NOT in `phases[active_phase_idx]` is ALWAYS `RED`!
- **Discrete `tick(dt)` loop handles arbitrary jumps cleanly:** Consuming `dt` in a `while dt > 0` state-transition loop handles both `tick(1)` and `tick(40)` identically without spawning background threads.

### Data Structures, Invariants & Complexity

- **Phase state machine:**
  - `GREEN`: counts down `remaining_s`; if an emergency is queued for a DIFFERENT phase, immediately transitions to `YELLOW` (`remaining_s = phase.yellow_s`); if an emergency is active for the CURRENT phase, holds `GREEN` until cleared.
  - `YELLOW`: counts down `remaining_s`, then enters `ALL_RED` (`remaining_s = phase.all_red_s`, or straight to next `GREEN` if `all_red_s == 0`).
  - `ALL_RED`: counts down `remaining_s`, then switches `active_phase_idx` to the head of `emergency_queue` (if any) or `(active_phase_idx + 1) % len(phases)` and enters `GREEN`.
- **Hardest safety invariant:** At every single instant, at most ONE `SignalPhase` has `GREEN` or `YELLOW`; every road outside `phases[active_phase_idx]` is `RED`.
- **Complexity:** `get_signal_states()`, `trigger_emergency()`, `clear_emergency()`, `update_traffic()` are O(R) for R roads (R <= 8); `tick(dt)` is O(transitions in `dt`).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
from enum import Enum
import threading


class LightColor(str, Enum):
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


class SubState(str, Enum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    ALL_RED = "ALL_RED"


@dataclass
class SignalPhase:
    phase_id: str
    roads: frozenset[str]
    green_s: int = 30
    yellow_s: int = 5
    all_red_s: int = 2
    min_green_s: int = 10
    max_green_s: int = 90


class IntersectionController:
    def __init__(self, phases: list[SignalPhase]) -> None:
        if len(phases) < 2:
            raise ValueError("Need at least 2 phases")
        self._phases = phases
        self._road_to_idx: dict[str, int] = {}
        for i, p in enumerate(phases):
            if p.green_s <= 0 or p.yellow_s <= 0 or p.all_red_s < 0 or p.min_green_s > p.max_green_s:
                raise ValueError("Invalid phase timing")
            for r in p.roads:
                if r in self._road_to_idx:
                    raise ValueError(f"Road {r} assigned to multiple phases")
                self._road_to_idx[r] = i
        self._idx = 0
        self._sub = SubState.GREEN
        self._remaining = phases[0].green_s
        self._emergencies: deque[tuple[str, int]] = deque()
        self._active_em_ids: set[str] = set()
        self._lock = threading.Lock()

    def _head_emergency_phase(self) -> int | None:
        while self._emergencies and self._emergencies[0][0] not in self._active_em_ids:
            self._emergencies.popleft()
        return self._emergencies[0][1] if self._emergencies else None

    def trigger_emergency(self, emergency_id: str, road: str) -> None:
        with self._lock:
            if road not in self._road_to_idx or emergency_id in self._active_em_ids:
                raise ValueError("Unknown road or duplicate emergency")
            target = self._road_to_idx[road]
            self._active_em_ids.add(emergency_id)
            self._emergencies.append((emergency_id, target))
            if self._sub == SubState.GREEN and self._head_emergency_phase() != self._idx:
                self._sub = SubState.YELLOW
                self._remaining = self._phases[self._idx].yellow_s

    def clear_emergency(self, emergency_id: str) -> None:
        with self._lock:
            self._active_em_ids.discard(emergency_id)

    def tick(self, elapsed_s: int) -> dict[str, LightColor]:
        if elapsed_s < 0:
            raise ValueError("Negative elapsed time")
        with self._lock:
            dt = elapsed_s
            while dt > 0:
                em_phase = self._head_emergency_phase()
                if self._sub == SubState.GREEN and em_phase == self._idx:
                    break  # hold green while active emergency uses this phase
                if self._sub == SubState.GREEN and em_phase is not None:
                    self._sub, self._remaining = SubState.YELLOW, self._phases[self._idx].yellow_s
                step = min(dt, self._remaining)
                dt -= step
                self._remaining -= step
                if self._remaining == 0:
                    cur = self._phases[self._idx]
                    if self._sub == SubState.GREEN:
                        self._sub, self._remaining = SubState.YELLOW, cur.yellow_s
                    elif self._sub == SubState.YELLOW and cur.all_red_s > 0:
                        self._sub, self._remaining = SubState.ALL_RED, cur.all_red_s
                    else:
                        nxt = self._head_emergency_phase()
                        self._idx = nxt if nxt is not None else (self._idx + 1) % len(self._phases)
                        self._sub, self._remaining = SubState.GREEN, self._phases[self._idx].green_s
            return self.get_signal_states()

    def get_signal_states(self) -> dict[str, LightColor]:
        active_roads = self._phases[self._idx].roads
        active_color = LightColor.GREEN if self._sub == SubState.GREEN else (LightColor.YELLOW if self._sub == SubState.YELLOW else LightColor.RED)
        return {r: (active_color if r in active_roads else LightColor.RED) for r in self._road_to_idx}
```

### Must-Pass Verification & Edge-Case Tests

- **Normal full cycle safety:** `NS` runs `30s GREEN -> 5s YELLOW -> 2s ALL_RED -> EW GREEN`; at every 1-second tick, assert conflicting roads (`NORTH`/`EAST`) are never simultaneously non-`RED`.
- **Safe emergency preemption (no instant red snap):** While `NS` is `GREEN` with 20s remaining, ambulance triggers on `EAST` -> `NS` immediately enters `YELLOW` (5s) -> `ALL_RED` (2s) -> `EW` turns `GREEN` and holds `GREEN` across `tick(100)` until `clear_emergency` is called.
- **Conflicting simultaneous emergencies (FIFO):** Emergencies trigger on `EAST` then `NORTH` while `NS` is `GREEN` -> `EAST` is served first after safe clearance; once `EAST` clears, `EW` runs `YELLOW -> ALL_RED` before granting `NORTH` green.
- **Dynamic traffic clamping:** High/low traffic sensor updates adjust `green_s` strictly within `[min_green_s, max_green_s]`, never allowing `0` or infinite starvation.
- **Invalid inputs & zero tick:** Negative `tick(-1)`, invalid timings (`green_s=0`, `min_green > max_green`), duplicate road across phases, and unknown road raise `ValueError`; `tick(0)` is a safe no-op.
