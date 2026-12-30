# Distributed Lease / Lock Manager with Fencing Tokens - Interviewer Spec

- **Source:** lld/components/todo_lease_lock_manager.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory exclusive resource lease manager issuing strictly increasing per-resource integer fencing tokens so downstream storage can reject stale lock holders.
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `acquire`, `renew`, `release`, `is_valid_token`, and `get_highest_token`.
- **Out of scope:**
  - Per-resource multi-threaded locking, lease-expiry watch callbacks, and atomic multi-resource lock acquisition (save for follow-up wrenches).
  - Raft/Paxos consensus replication, network RPCs, or disk persistence.

## Opening Prompt (Given Upfront)

Design and implement an in-memory resource lease manager that grants exclusive, time-bounded leases and issues strictly increasing fencing tokens per resource. Clients can acquire a lease on a named resource, renew an active lease, release it early, verify whether a fencing token is still active, and query the highest fencing token ever issued for a resource. Clarify re-entrancy, renewal token rules, expiration boundaries, and error contracts before designing your API.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Resources and owners are non-empty strings (`resource: str`, `owner: str`).
  - Active leases are represented by a frozen dataclass `Lease(resource: str, owner: str, token: int, expires_at_ms: int)`.
  - Fencing tokens are strictly increasing positive integers scoped independently per resource (`1, 2, 3, ...` for `"shard-1"`, and independently `1, 2, 3, ...` for `"shard-2"`).
- **Core Business Rules & Limits**
  - Exclusivity & non-reentrancy: at most one active unexpired lease may exist per resource at a time. Calling `acquire(resource, owner, ttl_ms)` while ANY active lease exists (even held by the SAME `owner`) returns `None` (callers must use `renew()` to extend an existing lease).
  - `acquire(resource, owner, ttl_ms)`: if no active unexpired lease exists for `resource`, increments that resource's fencing token counter by 1 (starting at `1` on first acquisition), sets `expires_at_ms = clock() + ttl_ms`, records the active lease, and returns `Lease`.
  - `renew(resource, owner, token, ttl_ms)`: if `resource` currently has an active unexpired lease whose `owner` AND `token` BOTH match, extends `expires_at_ms` to `clock() + ttl_ms` while keeping the EXACT SAME `token`, and returns the updated `Lease`. Otherwise returns `None`.
  - `release(resource, owner, token)`: if `resource` currently has an active unexpired lease whose `owner` AND `token` BOTH match, releases the lease and returns `True`. Otherwise returns `False`.
  - `is_valid_token(resource, token)`: returns `True` if and only if `resource` currently has an active unexpired lease whose token equals `token`; returns `False` if never acquired, released, expired, or superseded by a newer token.
  - `get_highest_token(resource)`: returns the highest fencing token ever issued for `resource`, or `0` if `resource` has never been acquired. Must NOT reset when a lease is released or expires.
- **Exact Boundaries & Edge Cases**
  - Expiry boundary is half-open: a lease granted or renewed at time `t` with `ttl_ms` is active while `clock() < t + ttl_ms` and expired once `clock() >= t + ttl_ms`.
  - At `clock() == expires_at_ms - 1`: `is_valid_token` is `True`, `acquire` returns `None`, `renew` and `release` succeed for matching `(owner, token)`.
  - At `clock() == expires_at_ms`: the lease is expired, so `is_valid_token` returns `False`, `renew` returns `None`, `release` returns `False`, and a new `acquire` succeeds with `token = highest_token + 1`.
  - Validation errors raising `ValueError`:
    - `acquire`: empty `resource` (`""`), empty `owner` (`""`), or `ttl_ms <= 0`.
    - `renew`: `ttl_ms <= 0`.
  - Wrong owner or wrong token in `renew` returns `None` (does not raise); in `release` returns `False` (does not raise).
  - Double `release` returns `False` on the second call.
  - After `release`, `get_highest_token(resource)` still returns the released token (e.g., `1`), so the next `acquire` issues `2`.
  - Independent resources do not share fencing token sequences (`shard-1` and `shard-2` each start at token `1`).
- **API, Return Values & Error Contracts**
  - `Lease(resource: str, owner: str, token: int, expires_at_ms: int)` (frozen dataclass).
  - `LeaseLockManager(clock: Callable[[], int] | None = None)`.
  - `acquire(resource: str, owner: str, ttl_ms: int) -> Lease | None`: raises `ValueError` if `resource == ""`, `owner == ""`, or `ttl_ms <= 0`.
  - `renew(resource: str, owner: str, token: int, ttl_ms: int) -> Lease | None`: raises `ValueError` if `ttl_ms <= 0`.
  - `release(resource: str, owner: str, token: int) -> bool`.
  - `is_valid_token(resource: str, token: int) -> bool`.
  - `get_highest_token(resource: str) -> int`.
- **Time, Persistence & Concurrency Scope**
  - Optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds; default `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; lazy expiry checked against `clock()` on every call.
  - Single-threaded baseline; per-resource concurrency is a follow-up.
- **Scale & Non-Functional Targets**
  - All five operations (`acquire`, `renew`, `release`, `is_valid_token`, `get_highest_token`) must run in O(1) time.
  - Space is O(number of resources ever seen) to preserve monotonically increasing `highest_token`.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Separating highest-token history from active lease state:** Ask how they ensure releasing or expiring a lease never resets the fencing token counter back to `0` (why monotonic fencing tokens must outlive active leases).
- **Renewing vs. re-acquiring for the same owner:** If the candidate asks why `acquire` is non-reentrant for the same owner, confirm the contract and ask what bug re-entrant `acquire` can hide when a crashed worker restarts with the same hostname/owner ID.
- **Bounded memory for dead resources:** If asked whether storing `highest_token` forever leaks memory for ephemeral resources, acknowledge it is fine for the baseline and ask how real systems (like ZooKeeper/etcd global revision IDs) solve it in O(1) global state.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Atomic multi-resource locks & thread safety):** "Multiple threads call the manager concurrently, and clients now need `acquire_all(resources: list[str], owner: str, ttl_ms: int)` that atomically acquires leases on all listed resources or none at all. How do you avoid per-resource lock deadlocks and roll back partial acquisitions cleanly?"
- **Wrench 2 (Watch callbacks on release or expiry):** "Waiting clients want `watch(resource, callback)` fired whenever a resource's lease is released or expires so they do not busy-poll `acquire()`. With lazy expiry, nothing wakes up at `expires_at_ms`, so how do you fire expiry watches accurately without invoking user callbacks while holding internal locks?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace `acquire('shard-1', 'w1', 200)` at t=0, followed by `release` or waiting until t=200, then `acquire('shard-1', 'w2', 300)`. What must `get_highest_token('shard-1')`, `is_valid_token('shard-1', 1)`, and `lease2.token` return?"
- **Level 2 (Constraint/Property):** "Store each resource's `highest_token` independently of its currently active `Lease` so release and expiry never lose the counter, and treat any stored lease with `clock() >= lease.expires_at_ms` as expired across all methods."
- **Level 3 (Conceptual Pivot):** "Maintain two maps keyed by `resource`: `_highest_tokens: dict[str, int]` and `_active_leases: dict[str, Lease]`. Write a helper `_get_active(resource, now)` that clears and returns `None` if the stored lease is expired, and route every method through it."
- **Level 4 (Direct Rescue):** "In `acquire`, validate inputs, check `_get_active(resource, now)` (return `None` if present), increment `_highest_tokens[resource] = _highest_tokens.get(resource, 0) + 1`, store and return `Lease(resource, owner, token, now + ttl_ms)`. In `renew`, validate `ttl_ms > 0`, fetch `_get_active`, verify `lease.owner == owner and lease.token == token`, replace with `Lease(resource, owner, token, now + ttl_ms)`. In `release`, fetch `_get_active`, verify owner & token, pop from `_active_leases`, return `True`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Re-entrancy vs. renewal:** "If the same `owner` calls `acquire()` while already holding an active lease on `resource`, should it return `None` (non-reentrant, requiring `renew()` to extend)?" (Default: yes, non-reentrant.)
- **Fencing token monotonicity and scope:** "Are fencing tokens strictly increasing integers starting at 1 per resource, preserved across releases and expirations, and kept unchanged during `renew()`?" (Default: yes to all three.)
- **Exact expiry boundary:** "Is a lease active for `[t, t + ttl_ms)` and expired at `clock() >= t + ttl_ms`, evaluated lazily via an injectable millisecond clock?" (Default: yes.)
- **Ownership verification and failure modes:** "Should invalid arguments (`""`, `ttl_ms <= 0`) raise `ValueError`, while contention or mismatched `(owner, token)` returns `None` (`acquire`/`renew`) or `False` (`release`)?" (Default: yes.)
- **Concurrency and watch scope:** "Is a single-threaded in-memory baseline expected, deferring per-resource locks, multi-resource acquisition, and expiry watch callbacks to follow-ups?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
Lease (frozen dataclass)
  - resource: str
  - owner: str
  - token: int
  - expires_at_ms: int

LeaseLockManager
  - _clock: Callable[[], int]
  - _active_leases: dict[str, Lease]     (resource -> current unexpired Lease)
  - _highest_tokens: dict[str, int]      (resource -> max fencing token ever issued)
  --------------------------------
  + acquire(resource, owner, ttl_ms) -> Lease | None
  + renew(resource, owner, token, ttl_ms) -> Lease | None
  + release(resource, owner, token) -> bool
  + is_valid_token(resource, token) -> bool
  + get_highest_token(resource) -> int
  - _get_active(resource, now) -> Lease | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Separating `_highest_tokens` from `_active_leases` guarantees monotonic fencing tokens never reset on release or expiry while keeping all five methods O(1) in ~55 lines.
- Lazy expiry via `_get_active(resource, now)` avoids background expiry threads and keeps tests 100% deterministic with `FakeClock`.
- Skip consensus protocols (Raft/etcd), background lease sweepers, and distributed watch registries in the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_active_leases: dict[str, Lease]` holds at most one active lease per resource; `_highest_tokens: dict[str, int]` records the highest token ever granted per resource.
- **Invariants:** For every resource, `_highest_tokens[r]` is monotonically non-decreasing and never resets; `_get_active(r, now)` deletes and returns `None` whenever `now >= lease.expires_at_ms`; `renew` preserves `lease.token` and extends `expires_at_ms = now + ttl_ms`; `acquire` increments `_highest_tokens[r]` only when granting a lease.
- **Thread safety:** Single-threaded baseline; concurrent callers can lock per resource (canonical sorted order for multi-resource `acquire_all` to prevent deadlocks).
- **Complexity:** `acquire`, `renew`, `release`, `is_valid_token`, and `get_highest_token` are all O(1) time; space is O(distinct resources ever acquired).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import time


@dataclass(frozen=True)
class Lease:
    resource: str
    owner: str
    token: int
    expires_at_ms: int


class LeaseLockManager:
    def __init__(self, clock: Callable[[], int] | None = None) -> None:
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._active_leases: dict[str, Lease] = {}
        self._highest_tokens: dict[str, int] = {}

    def _get_active(self, resource: str, now: int) -> Lease | None:
        lease = self._active_leases.get(resource)
        if lease is None:
            return None
        if now >= lease.expires_at_ms:
            del self._active_leases[resource]
            return None
        return lease

    def acquire(self, resource: str, owner: str, ttl_ms: int) -> Lease | None:
        if not resource or not owner or ttl_ms <= 0:
            raise ValueError("resource and owner must be non-empty and ttl_ms positive")
        now = self._clock()
        if self._get_active(resource, now) is not None:
            return None
        token = self._highest_tokens.get(resource, 0) + 1
        self._highest_tokens[resource] = token
        lease = Lease(resource=resource, owner=owner, token=token, expires_at_ms=now + ttl_ms)
        self._active_leases[resource] = lease
        return lease

    def renew(
        self, resource: str, owner: str, token: int, ttl_ms: int
    ) -> Lease | None:
        if ttl_ms <= 0:
            raise ValueError("ttl_ms must be positive")
        now = self._clock()
        lease = self._get_active(resource, now)
        if lease is None or lease.owner != owner or lease.token != token:
            return None
        updated = Lease(resource=resource, owner=owner, token=token, expires_at_ms=now + ttl_ms)
        self._active_leases[resource] = updated
        return updated

    def release(self, resource: str, owner: str, token: int) -> bool:
        lease = self._get_active(resource, self._clock())
        if lease is None or lease.owner != owner or lease.token != token:
            return False
        del self._active_leases[resource]
        return True

    def is_valid_token(self, resource: str, token: int) -> bool:
        lease = self._get_active(resource, self._clock())
        return lease is not None and lease.token == token

    def get_highest_token(self, resource: str) -> int:
        return self._highest_tokens.get(resource, 0)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_lease_lock_manager`.
- **Validation and initial state:** Empty `resource`/`owner` or `ttl_ms <= 0` raises `ValueError`; unseen resources report `get_highest_token == 0` and `is_valid_token == False`.
- **Exclusivity and non-reentrancy:** While `owner-1` holds `res-a`, `acquire` returns `None` for both `owner-2` and `owner-1`.
- **Fenced `renew` and `release`:** Wrong owner or wrong token returns `None`/`False`; valid `renew` extends `expires_at_ms` while preserving `token=1`; `release` invalidates token 1 while keeping `get_highest_token == 1`, and the next `acquire` grants `token=2`.
- **Exact expiry boundary and takeover:** Valid at `expires_at_ms - 1`; expired at `expires_at_ms` (`is_valid_token` is `False`, `renew`/`release` fail, and new `acquire` grants `token=2`).
- **Per-resource token isolation:** `shard-1` and `shard-2` maintain independent token counters starting at `1`.
