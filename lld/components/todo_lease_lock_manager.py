"""
Distributed Lease / Lock Manager with Fencing Tokens

Design a resource lease manager that grants exclusive time-bounded leases and issues
strictly increasing per-resource fencing tokens so downstream storage systems can
reject writes from paused or stale lock holders.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- A lease granted or renewed at time t with ttl_ms is active while
  clock() < t + ttl_ms, and expired once clock() >= t + ttl_ms.

Public API:

- Lease(resource: str, owner: str, token: int, expires_at_ms: int): frozen dataclass.
- LeaseLockManager(clock: Callable[[], int] | None = None): creates an empty manager.
- acquire(resource: str, owner: str, ttl_ms: int) -> Lease | None:
  - Raises ValueError if resource is empty, owner is empty, or ttl_ms <= 0.
  - If resource currently has an active (unexpired) lease held by ANY owner (including
    the same owner; locks are non-reentrant, use renew() to extend), returns None.
  - Otherwise grants a new lease with a strictly increasing integer fencing token
    (starting at 1 for each resource and incrementing by 1 on every new acquisition)
    and expires_at_ms = clock() + ttl_ms, returning Lease.
- renew(resource: str, owner: str, token: int, ttl_ms: int) -> Lease | None:
  - Raises ValueError if ttl_ms <= 0.
  - If resource has an active unexpired lease whose owner and token both match,
    extends expires_at_ms to clock() + ttl_ms while keeping the SAME token, and
    returns the updated Lease. Otherwise returns None.
- release(resource: str, owner: str, token: int) -> bool:
  - If resource has an active unexpired lease whose owner and token both match,
    releases the lease and returns True. Otherwise returns False.
- is_valid_token(resource: str, token: int) -> bool:
  - Returns True if and only if resource currently has an active unexpired lease whose
    fencing token equals token.
- get_highest_token(resource: str) -> int:
  - Returns the highest fencing token ever issued for resource, or 0 if resource has
    never been acquired.

Follow-up Extensions:

1. Make all lease operations thread-safe with per-resource locks.
2. Add watch callbacks fired whenever a resource's lease is released or expires.
3. Support atomic multi-resource lock acquisition with canonical lock ordering to
   prevent deadlocks.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Lease:
    resource: str
    owner: str
    token: int
    expires_at_ms: int


class LeaseLockManager:
    def __init__(self, clock: Callable[[], int] | None = None) -> None:
        raise NotImplementedError

    def acquire(self, resource: str, owner: str, ttl_ms: int) -> Lease | None:
        raise NotImplementedError

    def renew(
        self,
        resource: str,
        owner: str,
        token: int,
        ttl_ms: int,
    ) -> Lease | None:
        raise NotImplementedError

    def release(self, resource: str, owner: str, token: int) -> bool:
        raise NotImplementedError

    def is_valid_token(self, resource: str, token: int) -> bool:
        raise NotImplementedError

    def get_highest_token(self, resource: str) -> int:
        raise NotImplementedError
