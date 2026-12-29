"""
Load Balancer (Weighted Round-Robin, Least Connections, Health Checks)

Design an in-memory backend load balancer that manages a dynamic set of weighted
servers, tracks active connections per server, supports health checks and graceful
draining, and selects backends using a configurable balancing strategy.

Public API:

- BalancingStrategy(Enum):
  - WEIGHTED_ROUND_ROBIN = "weighted_round_robin"
  - LEAST_CONNECTIONS = "least_connections"
- BackendStats(backend_id, weight, is_healthy, is_draining, active_connections):
  frozen dataclass returned by get_backend_stats().
- LoadBalancer(strategy: BalancingStrategy = BalancingStrategy.WEIGHTED_ROUND_ROBIN):
  creates an empty load balancer using strategy.
- add_backend(backend_id: str, weight: int = 1) -> None: registers a new healthy,
  non-draining backend with 0 active connections. Raises ValueError if backend_id is
  empty, already registered, or weight <= 0.
- remove_backend(backend_id: str) -> None: removes backend_id from the pool. Raises
  KeyError if backend_id is not registered.
- set_healthy(backend_id: str, is_healthy: bool) -> None: marks backend_id healthy or
  unhealthy. Raises KeyError if absent.
- drain_backend(backend_id: str) -> None: marks backend_id as draining so it receives
  no new requests while existing active connections can still be released. Raises
  KeyError if absent.
- acquire_backend() -> str | None: chooses an eligible backend (is_healthy is True and
  is_draining is False), increments its active_connections by 1, and returns its
  backend_id. Returns None if no eligible backend exists.
  - WEIGHTED_ROUND_ROBIN: across any full cycle of sum(weights) calls over a stable
    eligible set, each eligible backend receives exactly weight requests.
  - LEAST_CONNECTIONS: picks an eligible backend minimizing active_connections / weight
    (for equal weights, fewest active connections; ties may pick any tied minimum).
- release_backend(backend_id: str) -> None: decrements active_connections by 1 (works
  even if the backend is unhealthy or draining). Raises KeyError if backend_id is not
  registered, or ValueError if active_connections == 0.
- get_backend_stats(backend_id: str) -> BackendStats: returns a BackendStats snapshot.
  Raises KeyError if absent.

Follow-up Extensions:

1. Implement smooth weighted round-robin (Nginx style) so heavy weights are spread
   evenly instead of clustered in bursts.
2. Add passive health checking that marks a backend unhealthy after N consecutive
   reported failures and probes it after a cooldown.
3. Add Power-of-Two-Choices random selection and make all operations thread-safe.
"""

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


class LoadBalancer:
    def __init__(
        self,
        strategy: BalancingStrategy = BalancingStrategy.WEIGHTED_ROUND_ROBIN,
    ) -> None:
        raise NotImplementedError

    def add_backend(self, backend_id: str, weight: int = 1) -> None:
        raise NotImplementedError

    def remove_backend(self, backend_id: str) -> None:
        raise NotImplementedError

    def set_healthy(self, backend_id: str, is_healthy: bool) -> None:
        raise NotImplementedError

    def drain_backend(self, backend_id: str) -> None:
        raise NotImplementedError

    def acquire_backend(self) -> str | None:
        raise NotImplementedError

    def release_backend(self, backend_id: str) -> None:
        raise NotImplementedError

    def get_backend_stats(self, backend_id: str) -> BackendStats:
        raise NotImplementedError
