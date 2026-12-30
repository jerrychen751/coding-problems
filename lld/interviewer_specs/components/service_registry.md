# Service Registry and Heartbeat Monitor - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** In-memory service discovery registry where service instances register under a service name with host/port, metadata, and lease TTL; renew liveness via heartbeats; explicitly deregister; expire automatically when heartbeats stop (governed by an injectable monotonic integer-ms clock); serve live instance lookups; and notify registered watchers when a service's live instance set changes.
- **Out of scope:** Network RPC/HTTP transport, distributed consensus or gossip replication across registry nodes, active health probing from the registry to instances, tag/zone query languages (held as a wrench), and self-preservation mode during mass heartbeat loss (held as a wrench).

## Opening Prompt (Given Upfront)

Design an in-memory service registry and heartbeat monitor for microservice discovery. Service instances should be able to register under a service name with connection details and a lease duration, stay alive by sending periodic heartbeats, and be removed automatically if their heartbeats stop. Clients should be able to look up currently healthy instances for a service and subscribe to notifications whenever a service's live instance list changes.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A service is identified by a non-empty `service_name` (string).
  - Each instance is uniquely identified by `(service_name, instance_id)` (or globally unique `instance_id` scoped to a service) and holds `host` (string), `port` (int), and optional string-to-string `metadata` (for example, `{"zone": "us-east-1a", "version": "1.2"}`).
  - Liveness is lease-based: each instance has a `ttl_ms` (per-instance override or registry `default_ttl_ms`) and expires at `expires_at_ms = last_heartbeat_ms + ttl_ms`.
- **Core Business Rules & Limits**
  - `register` adds the instance as live immediately with `expires_at_ms = now + ttl_ms`. Re-registering an existing `(service_name, instance_id)` updates its host/port/metadata and refreshes its lease from `now`.
  - `heartbeat(service_name, instance_id)` extends `expires_at_ms = now + ttl_ms` only if the instance is currently registered and unexpired.
  - `deregister(service_name, instance_id)` immediately removes the instance.
  - `discover(service_name)` returns only currently unexpired instances sorted deterministically by `instance_id`; expired instances must never be returned even if no cleanup sweep has run yet.
  - Watchers subscribe to a `service_name` and receive a callback with the updated live instance snapshot when an instance is added, has its host/port/metadata changed on re-registration, is explicitly deregistered, or expires during a sweep/check. Pure `heartbeat` renewals that do not change the live set or metadata must NOT fire redundant watcher notifications.
- **Exact Boundaries & Edge Cases**
  - Expiry boundary is half-open: an instance with `expires_at_ms` is expired whenever `clock() >= expires_at_ms`.
  - `heartbeat` on an unknown or already-expired instance returns `False` (or raises a specific not-found/expired error; `False` is clean and lets the instance know it must re-register). It must not silently re-create an expired registration.
  - `deregister` on an unknown or already-expired instance returns `False` and must not fire spurious watcher notifications.
  - Watcher callback safety: a failing watcher callback must not crash the registry or prevent other watchers from being notified; unsubscribing inside a watcher callback must be safe.
  - Constructor validates `default_ttl_ms > 0`; `register` validates non-empty `service_name`/`instance_id`, valid `port` (`1 <= port <= 65535`), and positive resolved `ttl_ms`.
  - Returned instance snapshots and metadata must not leak mutable internal references that callers could accidentally corrupt.
- **API, Return Values & Error Contracts**
  - `register(service_name, instance_id, host, port, metadata=None, ttl_ms=None) -> InstanceRecord`
  - `heartbeat(service_name, instance_id) -> bool`
  - `deregister(service_name, instance_id) -> bool`
  - `discover(service_name) -> list[InstanceRecord]`
  - `evict_expired() -> list[InstanceRecord]` (or `int` count of evicted instances)
  - `watch(service_name, callback) -> subscription_id` and `unwatch(subscription_id) -> bool`
  - Raise `ValueError` for invalid arguments; isolate exceptions raised by watcher callbacks.
- **Time, Persistence & Concurrency Scope**
  - Deterministic injectable monotonic integer-ms clock (`clock: Callable[[], int] | None = None`, defaulting to monotonic ms). No background reaper thread required in the baseline; expiration is enforced lazily on reads/heartbeats and explicitly via `evict_expired()`.
  - Purely in-memory. Single-threaded baseline is fine, with a quick probe on thread safety and invoking watcher callbacks outside locks.
- **Scale & Non-Functional Targets**
  - Expect hundreds of services and up to ~10,000 total instances.
  - `register`, `heartbeat`, and `deregister` should be O(1) average time (or O(log N) if tracking global expiry order); `discover(service_name)` should be O(K) where K is the number of instances for that service.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Lazy expiration on lookup/heartbeat vs. proactive `evict_expired()` sweeps, and how lazy expiration interacts with delivering timely expiry notifications to watchers.
- Watcher notification payload design: pushing the full live snapshot per change vs. granular delta events (`ADDED`, `UPDATED`, `REMOVED`, `EXPIRED`), and how each behaves if a subscriber misses or coalesces updates.
- Whether `heartbeat` on an expired instance should be rejected (forcing explicit re-registration with full metadata) vs. allowed to revive the record.
- If extended to multi-threaded access, how to avoid deadlocks when watcher callbacks call back into `discover` or `unwatch`.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Metadata / Zone Filtering on Lookup):** Callers want `discover(service_name, filters={"zone": "us-east-1a", "canary": "false"})` and want to watch only filtered subsets. Ask how to support filtering cleanly without breaking existing callers or scanning unrelated services.
- **Wrench 2 (Self-Preservation Mode on Mass Heartbeat Loss):** During a brief network partition between instances and the registry, 80% of heartbeats suddenly stop. To avoid cascading outages where clients see zero endpoints, add a self-preservation mode: if expiring overdue leases in a sweep would drop live instances below a configured threshold fraction (for example, < 50% of registered instances), pause automatic expirations and flag the registry as in self-preservation mode while still honoring explicit `deregister` calls.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose instance `"i1"` registered at `t = 0` with `ttl_ms = 5000`, and no one calls `evict_expired()`. What happens if `"i1"` sends a `heartbeat` at `t = 5000`?
- **Level 2 (Constraint/Property):** Every operation that touches an instance needs to respect the same `now >= expires_at_ms` rule, and watcher notifications should only fire when the externally visible live set actually changes.
- **Level 3 (Conceptual Pivot):** Separate per-service instance storage from watcher subscriptions, defensively copy snapshots before invoking callbacks outside internal mutation loops, and centralize expiry checking in a single helper shared by `discover`, `heartbeat`, and `evict_expired`.
- **Level 4 (Direct Rescue):** Store `services[service_name][instance_id] = InstanceEntry(record, expires_at_ms)` and `watchers[service_name] = {sub_id: callback}`. On `heartbeat`, check `now >= entry.expires_at_ms` first: if expired, delete it, notify watchers, and return `False`; otherwise refresh `expires_at_ms = now + entry.ttl_ms`. On `discover`, prune any expired entries for that service, notify watchers if any were removed, and return immutable copies of the remaining live records.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Expired heartbeat semantics:** "If an instance sends a `heartbeat` after its lease has already expired (`now >= expires_at_ms`), should it return `False` and require full re-registration rather than silently reviving the old record?" (Default assumption: yes, return `False` and prune the expired record.)
- **2. Expiry timing and background threads:** "Should lease expiration be enforced lazily on `discover`/`heartbeat` plus an explicit `evict_expired()` sweep using an injectable integer-ms clock, with no background thread in the baseline?" (Default assumption: yes.)
- **3. Watcher notification contract:** "Should watchers receive the full immutable sorted live snapshot whenever the live set or metadata changes, and stay silent on routine heartbeats?" (Default assumption: yes, full snapshot on actual membership/metadata change.)
- **4. Watcher failure and re-entrancy:** "If a watcher callback raises an exception or calls `unwatch()` during delivery, must other watchers still be notified safely?" (Default assumption: yes, isolate exceptions and snapshot the watcher list before iterating.)
- **5. Snapshot immutability:** "Should returned `InstanceRecord` objects and their `metadata` be defensive copies so callers cannot mutate registry state?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
InstanceRecord (dataclass, frozen)
  +-- service_name: str
  +-- instance_id: str
  +-- host: str
  +-- port: int
  +-- metadata: dict[str, str]   (returned as defensive copy)

_InstanceEntry
  +-- record: InstanceRecord
  +-- ttl_ms: int
  +-- expires_at_ms: int

ServiceRegistry
  +-- _default_ttl_ms: int
  +-- _clock: Callable[[], int]
  +-- _services: dict[str, dict[str, _InstanceEntry]]
  +-- _watchers: dict[str, dict[int, Callable[[list[InstanceRecord]], None]]]
  +-- _sub_to_service: dict[int, str]
  +-- register(...) -> InstanceRecord
  +-- heartbeat(service_name, instance_id) -> bool
  +-- deregister(service_name, instance_id) -> bool
  +-- discover(service_name) -> list[InstanceRecord]
  +-- evict_expired() -> list[InstanceRecord]
  +-- watch(service_name, callback) -> int
  +-- unwatch(subscription_id) -> bool
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses lazy expiry plus explicit `evict_expired()` over per-service dicts instead of a global min-heap + background reaper thread, eliminating thread races and sleep-based tests while meeting the O(1) register/heartbeat and O(K) discover targets.
- Pushes full sorted snapshots to watchers instead of maintaining an event log or versioned delta stream, keeping subscriber logic simple and immune to missed-delta drift.
- Keeps metadata filtering and self-preservation mode out of the core class until asked as follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** Nested dict `service_name -> {instance_id -> _InstanceEntry}`, plus `watchers[service_name]` and a reverse index `_sub_to_service[sub_id]` for O(1) `unwatch`.
- **Key invariants:**
  - Half-open expiry: an entry is expired iff `clock() >= entry.expires_at_ms`.
  - No expired instance is ever returned by `discover()` or revived by `heartbeat()`.
  - Watchers are notified ONLY when a service's live set or an instance's host/port/metadata actually changes; callbacks run over a snapshotted callback list with exceptions caught per callback.
  - Every `InstanceRecord` exposed externally carries a fresh copy of `metadata` so external mutations never corrupt registry state.
- **Complexity:** O(1) average for `register`, `heartbeat`, `deregister`, `watch`, and `unwatch` (plus O(K log K + W) when a change notifies W watchers with K live instances); O(K log K) for `discover`; O(N) for `evict_expired` across N total instances.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class InstanceRecord:
    service_name: str
    instance_id: str
    host: str
    port: int
    metadata: dict[str, str]


class ServiceRegistry:
    def __init__(self, default_ttl_ms: int = 30_000, clock: Callable[[], int] | None = None) -> None:
        if default_ttl_ms <= 0:
            raise ValueError("default_ttl_ms must be positive")
        self._default_ttl = default_ttl_ms
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._services: dict[str, dict[str, tuple[InstanceRecord, int, int]]] = {}
        self._watchers: dict[str, dict[int, Callable[[list[InstanceRecord]], None]]] = {}
        self._sub_svc: dict[int, str] = {}
        self._next_sub = 1

    def _copy(self, r: InstanceRecord) -> InstanceRecord:
        return InstanceRecord(r.service_name, r.instance_id, r.host, r.port, dict(r.metadata))

    def _prune(self, svc: str, now: int) -> list[InstanceRecord]:
        entries = self._services.get(svc)
        if not entries:
            return []
        expired = [k for k, (_, _, exp) in entries.items() if now >= exp]
        removed = [self._copy(entries.pop(k)[0]) for k in expired]
        if not entries:
            self._services.pop(svc, None)
        return removed

    def _notify(self, svc: str) -> None:
        entries = self._services.get(svc, {})
        for cb in list(self._watchers.get(svc, {}).values()):
            try:
                cb([self._copy(entries[k][0]) for k in sorted(entries)])
            except Exception:
                continue

    def register(self, service_name: str, instance_id: str, host: str, port: int, metadata: dict[str, str] | None = None, ttl_ms: int | None = None) -> InstanceRecord:
        ttl = self._default_ttl if ttl_ms is None else ttl_ms
        if not service_name or not instance_id or not host or not (1 <= port <= 65535) or ttl <= 0:
            raise ValueError("invalid registration")
        now = self._clock()
        expired = self._prune(service_name, now)
        rec = InstanceRecord(service_name, instance_id, host, port, dict(metadata or {}))
        entries = self._services.setdefault(service_name, {})
        prev = entries.get(instance_id)
        entries[instance_id] = (rec, ttl, now + ttl)
        if expired or prev is None or prev[0] != rec:
            self._notify(service_name)
        return self._copy(rec)

    def heartbeat(self, service_name: str, instance_id: str) -> bool:
        now = self._clock()
        if self._prune(service_name, now):
            self._notify(service_name)
        entries = self._services.get(service_name)
        if not entries or instance_id not in entries:
            return False
        rec, ttl, _ = entries[instance_id]
        entries[instance_id] = (rec, ttl, now + ttl)
        return True

    def deregister(self, service_name: str, instance_id: str) -> bool:
        expired = self._prune(service_name, self._clock())
        entries = self._services.get(service_name)
        removed = entries.pop(instance_id, None) if entries else None
        if expired or removed is not None:
            self._notify(service_name)
        return removed is not None

    def discover(self, service_name: str) -> list[InstanceRecord]:
        if self._prune(service_name, self._clock()):
            self._notify(service_name)
        entries = self._services.get(service_name, {})
        return [self._copy(entries[k][0]) for k in sorted(entries)]

    def evict_expired(self) -> list[InstanceRecord]:
        now, evicted = self._clock(), []
        for svc in list(self._services):
            removed = self._prune(svc, now)
            if removed:
                evicted.extend(removed)
                self._notify(svc)
        return evicted

    def watch(self, service_name: str, callback: Callable[[list[InstanceRecord]], None]) -> int:
        sub_id = self._next_sub
        self._next_sub += 1
        self._watchers.setdefault(service_name, {})[sub_id] = callback
        self._sub_svc[sub_id] = service_name
        return sub_id

    def unwatch(self, subscription_id: int) -> bool:
        svc = self._sub_svc.pop(subscription_id, None)
        return False if svc is None else self._watchers.get(svc, {}).pop(subscription_id, None) is not None
```

### Must-Pass Verification & Edge-Case Tests

- **1. Half-open expiry boundary:** Register `"i1"` at `t=0` with `ttl_ms=5000`; assert `discover` includes `"i1"` at `t=4999`, and both `heartbeat` (`False`) and `discover` (`[]`) treat `"i1"` as expired at `t=5000`.
- **2. Heartbeat extends lease without watcher noise:** Watch `"auth"`, register `"i1"` (1 notification), advance to `t=4000`, call `heartbeat` (returns `True`, still 1 notification), advance to `t=8999`, and assert `"i1"` is still live.
- **3. Watcher fault isolation and self-unwatch:** Register watcher W1 (raises `RuntimeError`), W2 (calls `unwatch(w2_id)` inside callback), and W3 (records snapshots); deregister an instance and assert W3 receives the updated snapshot and W2 receives no further calls.
- **4. Defensive copy immutability:** Mutate `record.metadata["zone"] = "corrupted"` on a record returned by `register` or `discover`; assert subsequent `discover` calls still return the original metadata.
- **5. Unknown/expired deregister idempotency:** Call `deregister` twice on `"i1"` and once on `"missing"`; assert the second and unknown calls return `False` and fire zero extra watcher notifications.
