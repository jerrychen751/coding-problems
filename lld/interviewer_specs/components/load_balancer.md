# Load Balancer - Interviewer Spec

- **Source:** lld/components/todo_load_balancer.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory backend load balancer managing a dynamic pool of weighted backends with active connection tracking, health toggles, and graceful draining.
  - Two configurable balancing strategies: `WEIGHTED_ROUND_ROBIN` and `LEAST_CONNECTIONS`.
  - Operations: `add_backend`, `remove_backend`, `set_healthy`, `drain_backend`, `acquire_backend`, `release_backend`, and `get_backend_stats`.
- **Out of scope:**
  - Smooth Nginx-style weighted round-robin distribution, passive failure-count health checks with cooldown probes, Power-of-Two-Choices, and concurrency locking (save for follow-up wrenches).
  - Network I/O, actual HTTP proxying, or active periodic health-check pingers.

## Opening Prompt (Given Upfront)

Design and implement an in-memory backend load balancer that routes requests across a dynamic pool of weighted server backends. It should track active connections per backend, support marking backends unhealthy or gracefully draining them, and support configurable routing strategies (weighted round-robin and least connections). Clarify any eligibility rules, strategy definitions, or error contracts before designing your API.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Backends are identified by non-empty string IDs (`backend_id: str`), each with a positive integer `weight`.
  - Each backend tracks `weight`, `is_healthy`, `is_draining`, and `active_connections`.
  - The balancer is configured at construction time with a `BalancingStrategy` enum (`WEIGHTED_ROUND_ROBIN` or `LEAST_CONNECTIONS`), defaulting to `WEIGHTED_ROUND_ROBIN`.
  - Stats are exposed as a frozen dataclass `BackendStats(backend_id, weight, is_healthy, is_draining, active_connections)`.
- **Core Business Rules & Limits**
  - `add_backend(backend_id, weight=1)` registers a new backend with `is_healthy=True`, `is_draining=False`, and `active_connections=0`.
  - Only backends with `is_healthy is True` and `is_draining is False` are eligible for `acquire_backend()`.
  - `acquire_backend()` selects an eligible backend according to the active strategy, increments its `active_connections` by 1, and returns its `backend_id`. If no eligible backend exists, it returns `None`.
  - For `WEIGHTED_ROUND_ROBIN`, across any full cycle of `sum(weights)` calls over a stable set of eligible backends, each eligible backend receives exactly `weight` requests.
  - For `LEAST_CONNECTIONS`, selection picks an eligible backend minimizing `active_connections / weight` (for equal weights, fewest active connections; ties may pick any tied minimum).
  - `drain_backend(backend_id)` marks the backend as draining so it receives no new requests while allowing in-flight connections to be released via `release_backend`.
  - `set_healthy(backend_id, is_healthy)` toggles health status; marking an unhealthy backend healthy again makes it eligible again (provided it is not draining).
  - `release_backend(backend_id)` decrements `active_connections` by 1, and must work even when the backend is currently unhealthy or draining.
- **Exact Boundaries & Edge Cases**
  - Empty `backend_id`, duplicate `backend_id`, or `weight <= 0` in `add_backend` must raise `ValueError`.
  - Calling `remove_backend`, `set_healthy`, `drain_backend`, `release_backend`, or `get_backend_stats` on an unregistered `backend_id` must raise `KeyError`.
  - Calling `release_backend` when `active_connections == 0` must raise `ValueError`.
  - Calling `acquire_backend()` on an empty pool or when every registered backend is unhealthy or draining returns `None`.
  - In `LEAST_CONNECTIONS`, use exact ratio comparison (`active_connections / weight`, or cross-multiplication `a_conn * b_weight < b_conn * a_weight`) so weighted backends scale accurately (e.g., weight 1 with 1 conn has load 1.0, weight 3 with 1 conn has load 0.33 and gets the next two acquisitions).
  - Removing a backend removes it from stats queries immediately (`get_backend_stats` raises `KeyError`).
- **API, Return Values & Error Contracts**
  - `BalancingStrategy(Enum)`: `WEIGHTED_ROUND_ROBIN = "weighted_round_robin"`, `LEAST_CONNECTIONS = "least_connections"`.
  - `BackendStats(backend_id: str, weight: int, is_healthy: bool, is_draining: bool, active_connections: int)` (frozen dataclass).
  - `LoadBalancer(strategy: BalancingStrategy = BalancingStrategy.WEIGHTED_ROUND_ROBIN)`.
  - `add_backend(backend_id: str, weight: int = 1) -> None`: raises `ValueError` on empty/duplicate ID or `weight <= 0`.
  - `remove_backend(backend_id: str) -> None`: raises `KeyError` if absent.
  - `set_healthy(backend_id: str, is_healthy: bool) -> None`: raises `KeyError` if absent.
  - `drain_backend(backend_id: str) -> None`: raises `KeyError` if absent.
  - `acquire_backend() -> str | None`: returns selected `backend_id` or `None`.
  - `release_backend(backend_id: str) -> None`: raises `KeyError` if absent, `ValueError` if `active_connections == 0`.
  - `get_backend_stats(backend_id: str) -> BackendStats`: returns snapshot; raises `KeyError` if absent.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no persistence or clock needed in baseline.
  - Single-threaded baseline; thread safety is a follow-up.
- **Scale & Non-Functional Targets**
  - Backend pools are typically tens to hundreds of servers in-process; keep acquisition and updates fast and clean without mutating state during failed calls.
  - `WEIGHTED_ROUND_ROBIN` should handle large weights without unnecessary memory blowup.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Weighted round-robin scheduling mechanism:** If asked whether to expand weights into a flat repeated list, use cursor + remaining-weight counters, or implement Nginx smooth weighted round-robin, bounce back: ask what happens when weights are large (e.g., 1000 vs. 1) or when backends become unhealthy mid-cycle.
- **Strategy organization:** If asked whether to branch on `self._strategy` inside `acquire_backend` or introduce strategy classes/helpers, bounce back and ask what feels cleanest for two strategies while staying easy to extend to a third.
- **Least-connections selection structure:** Ask whether scanning eligible backends in O(N) vs. maintaining an indexed priority structure in O(log N) is worth the complexity given typical pool sizes and frequent `release_backend` updates.
- **Un-draining or removing draining backends:** If asked whether `remove_backend` is allowed while `active_connections > 0`, note the spec allows removal at any time and ask what operational tradeoff that implies.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Smooth WRR & burstiness):** "With weights A=5, B=1, C=1, naive weighted round-robin sends five consecutive requests to A before touching B or C, causing micro-bursts. How would you modify WRR to spread requests smoothly across the cycle (Nginx smooth WRR)?"
- **Wrench 2 (Passive health checks & concurrency):** "Callers now report request outcomes (`report_success` / `report_failure`) instead of an external health checker calling `set_healthy`, and we want to mark a backend unhealthy after N consecutive failures and re-probe after a cooldown, under concurrent threads. How does your design evolve?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Suppose backend A (weight 3), B (weight 2), and C (weight 1) are registered, and after 2 calls backend B is marked unhealthy or draining. Does your weighted round-robin still respect the remaining weights without getting stuck or returning an ineligible backend?"
- **Level 2 (Constraint/Property):** "Remember `LEAST_CONNECTIONS` minimizes `active_connections / weight`, and `release_backend` must still decrement connections on draining or unhealthy backends while guarding against dropping below zero."
- **Level 3 (Conceptual Pivot):** "Keep backend state (weight, health, draining, active_connections) in a single per-backend record keyed by `backend_id`, filter to eligible backends (`is_healthy and not is_draining`), and keep strategy selection state decoupled from backend registration so health toggles never break selection."
- **Level 4 (Direct Rescue):** "Store `dict[str, _Backend]` with mutable fields and return a fresh frozen `BackendStats` snapshot on query. For WRR, track smooth current weights (`current_weight += weight` for each eligible backend, pick max, subtract `total_eligible_weight`), which naturally handles dynamic health/draining changes and guarantees exact `weight` hits per `sum(weights)` cycle; for `LEAST_CONNECTIONS`, pick `min(eligible, key=lambda b: b.active_connections / b.weight)`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Weighted round-robin fairness definition:** "Over a stable pool of eligible backends, must each backend receive exactly `weight` requests per `sum(weights)` cycle, and is smooth interleaving preferred over bursts?" (Default: yes, exact `weight` hits per `sum(weights)` cycle; smooth WRR satisfies both.)
- **Weighted least-connections metric:** "Does `LEAST_CONNECTIONS` minimize raw `active_connections` or weighted load `active_connections / weight`?" (Default: weighted ratio `active_connections / weight`, picking any tied minimum.)
- **Draining and unhealthy release semantics:** "Should `release_backend` still succeed when a backend is draining or unhealthy, and raise `ValueError` if `active_connections == 0`?" (Default: yes, in-flight requests must still drain cleanly.)
- **Error contracts on invalid/missing IDs:** "Should invalid inputs (`""`, duplicate ID, `weight <= 0`) raise `ValueError`, missing IDs raise `KeyError`, and empty/all-ineligible `acquire_backend()` return `None`?" (Default: yes.)
- **Concurrency and active health probes:** "Is this a single-threaded in-memory pool where callers toggle health explicitly via `set_healthy`?" (Default: yes; passive health checks and locking are follow-ups.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
BalancingStrategy (Enum)
  - WEIGHTED_ROUND_ROBIN = "weighted_round_robin"
  - LEAST_CONNECTIONS = "least_connections"

BackendStats (frozen dataclass)
  - backend_id: str
  - weight: int
  - is_healthy: bool
  - is_draining: bool
  - active_connections: int

_Backend (internal mutable record)
  - backend_id: str
  - weight: int
  - is_healthy: bool
  - is_draining: bool
  - active_connections: int
  - current_weight: int

LoadBalancer
  - _strategy: BalancingStrategy
  - _backends: dict[str, _Backend]
  --------------------------------
  + add_backend(backend_id, weight=1) -> None
  + remove_backend(backend_id) -> None
  + set_healthy(backend_id, is_healthy) -> None
  + drain_backend(backend_id) -> None
  + acquire_backend() -> str | None
  + release_backend(backend_id) -> None
  + get_backend_stats(backend_id) -> BackendStats
      |
      +--> owns --> _Backend
      +--> returns snapshots of --> BackendStats
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Using Nginx-style smooth WRR (`current_weight += weight`, pick max, subtract `total_weight`) inside one `LoadBalancer` class handles arbitrary weights without expanding a repeated list and degrades cleanly when backends go unhealthy or drain mid-cycle.
- Scanning eligible backends in O(N) for a typical tens-to-hundreds pool is far simpler and less bug-prone than an indexed min-heap that must rebalance on every `acquire`, `release`, `set_healthy`, and `drain`.
- Skip abstract `StrategyFactory`, `HealthCheckerThread`, `Singleton` registry, and network proxy layers for the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing structure:** `_backends: dict[str, _Backend]` keyed by `backend_id`.
- **Invariants:** Every `_Backend` has `weight >= 1` and `active_connections >= 0`; only backends with `is_healthy and not is_draining` are eligible for `acquire_backend()`; `release_backend` works regardless of health/draining state; `get_backend_stats` returns a fresh frozen `BackendStats`.
- **Thread safety:** Single-threaded baseline; concurrent callers would wrap pool mutations and selection under a `threading.Lock`.
- **Complexity:** `add_backend`, `remove_backend`, `set_healthy`, `drain_backend`, `release_backend`, and `get_backend_stats` are O(1); `acquire_backend` is O(N) in the number of registered backends; space is O(N).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class BalancingStrategy(Enum):
    WEIGHTED_ROUND_ROBIN = "weighted_round_robin"
    LEAST_CONNECTIONS = "least_connections"


@dataclass(frozen=True)
class BackendStats:
    backend_id: str
    weight: int
    is_healthy: bool
    is_draining: bool
    active_connections: int


@dataclass
class _Backend:
    backend_id: str
    weight: int
    is_healthy: bool = True
    is_draining: bool = False
    active_connections: int = 0
    current_weight: int = 0


class LoadBalancer:
    def __init__(
        self,
        strategy: BalancingStrategy = BalancingStrategy.WEIGHTED_ROUND_ROBIN,
    ) -> None:
        self._strategy = strategy
        self._backends: dict[str, _Backend] = {}

    def add_backend(self, backend_id: str, weight: int = 1) -> None:
        if not backend_id or weight <= 0 or backend_id in self._backends:
            raise ValueError("invalid or duplicate backend_id or non-positive weight")
        self._backends[backend_id] = _Backend(backend_id=backend_id, weight=weight)

    def remove_backend(self, backend_id: str) -> None:
        if backend_id not in self._backends:
            raise KeyError(backend_id)
        del self._backends[backend_id]

    def set_healthy(self, backend_id: str, is_healthy: bool) -> None:
        self._backends[backend_id].is_healthy = is_healthy

    def drain_backend(self, backend_id: str) -> None:
        self._backends[backend_id].is_draining = True

    def acquire_backend(self) -> str | None:
        eligible = [b for b in self._backends.values() if b.is_healthy and not b.is_draining]
        if not eligible:
            return None
        if self._strategy is BalancingStrategy.WEIGHTED_ROUND_ROBIN:
            total_weight = sum(b.weight for b in eligible)
            for b in eligible:
                b.current_weight += b.weight
            chosen = max(eligible, key=lambda b: b.current_weight)
            chosen.current_weight -= total_weight
        else:
            chosen = min(eligible, key=lambda b: b.active_connections / b.weight)
        chosen.active_connections += 1
        return chosen.backend_id

    def release_backend(self, backend_id: str) -> None:
        backend = self._backends[backend_id]
        if backend.active_connections == 0:
            raise ValueError("no active connections to release")
        backend.active_connections -= 1

    def get_backend_stats(self, backend_id: str) -> BackendStats:
        b = self._backends[backend_id]
        return BackendStats(
            b.backend_id, b.weight, b.is_healthy, b.is_draining, b.active_connections
        )
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_load_balancer`.
- **Validation and missing backends:** Empty/duplicate IDs, `weight <= 0`, and releasing at `0` connections raise `ValueError`; unknown IDs raise `KeyError`; empty pool returns `None`.
- **Exact WRR cycle distribution:** With weights `(3, 2, 1)`, 6 calls route `(3, 2, 1)` and 12 more calls route `(6, 4, 2)` while tracking `active_connections` accurately.
- **Health toggle and draining:** Draining stops new acquisitions while still allowing `release_backend`; marking all remaining backends unhealthy returns `None`; marking healthy restores routing.
- **Weighted least connections:** With `small(weight=1)` and `large(weight=3)`, after both get 1 connection (`1/1` vs `1/3`), the next two acquisitions go to `large`, and releasing `small` (`0/1`) routes back to `small`.
- **Backend removal:** `remove_backend` removes the host immediately so `get_backend_stats` raises `KeyError`.
