# Two-Tier Write-Through / Write-Back Cache - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Bounded in-memory L1 cache sitting in front of an injected backing L2 key-value store, supporting `get`, `put`, `delete`, explicit `flush`, configurable `WRITE_THROUGH` and `WRITE_BACK` policies, dirty-entry tracking, eviction-triggered write-back to L2, and safe failure handling when L2 writes fail.
- **Out of scope:** Asynchronous background flush threads (held as a wrench), crash recovery or write-ahead logging on disk, distributed multi-node cache invalidation, TTL expiration, and read-through loader callbacks beyond standard L2 reads (held as a wrench).

## Opening Prompt (Given Upfront)

Design a two-tier caching component with a fast, bounded in-memory L1 cache backed by a slower L2 key-value store. Callers should be able to read, write, and delete keys through the cache under either a write-through or write-back policy, and explicitly flush pending changes to L2. Make sure writes are never silently lost when L1 evicts entries or when the backing store fails.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys are hashable values (for example, strings) and values are arbitrary objects; `None` represents a cache/store miss rather than a stored value (unless the candidate explicitly asks to support `None` values via a sentinel, which is acceptable).
  - The backing L2 store is injected into the constructor and provides synchronous `get(key) -> value | None`, `put(key, value) -> None`, and `delete(key) -> None` operations (which may raise an exception to simulate backend failure).
  - L1 has a fixed positive entry capacity `capacity` (item count, not byte size).
- **Core Business Rules & Limits**
  - Read behavior (`get(key)`): check L1 first; on L1 hit, return the cached value and refresh recency. On L1 miss, read from L2; if found in L2, populate L1 (evicting if full) and return it; if absent in L2, return `None`.
  - `WRITE_THROUGH` policy: `put(key, value)` writes to L2 first and updates L1 only if L2 succeeds; `delete(key)` removes from L2 first and removes from L1 only if L2 succeeds. No entry is ever marked dirty.
  - `WRITE_BACK` policy: `put(key, value)` updates L1 and marks the entry dirty without immediately writing to L2. Multiple writes to the same key coalesce in L1. When a dirty entry is selected for L1 eviction, it must be flushed to L2 before it is removed from L1.
  - Explicit `flush()` writes all dirty entries (including pending deletes, if buffered in write-back mode) to L2 and clears their dirty state only after L2 accepts each write.
  - Eviction policy for L1 is LRU (least recently used) by default.
- **Exact Boundaries & Edge Cases**
  - Constructor rejects `capacity <= 0` and invalid write policy values with `ValueError`.
  - Backing store failure during `WRITE_THROUGH` `put` or `delete`: propagate the L2 exception and leave L1 unchanged so L1 does not diverge from L2.
  - Backing store failure during `WRITE_BACK` eviction flush: propagate the exception, keep the dirty entry intact in L1 (do not evict it and drop the write), and reject the incoming insert rather than silently losing data.
  - Backing store failure during `flush()`: propagate the exception, keep un-flushed entries marked dirty, and clear dirty flags only for entries that succeeded so retrying `flush()` finishes safely.
  - Delete in `WRITE_BACK` mode: a subsequent `get(key)` must not resurrect the stale L2 value before flush. Default to tracking a pending delete entry in L1 until evicted or flushed (or deleting synchronously from L2 if the candidate explicitly chooses write-through deletes and keeps failure handling consistent).
  - Deleting a key absent from both L1 and L2 returns `False` safely without raising an error.
- **API, Return Values & Error Contracts**
  - Core operations: `get(key) -> V | None`, `put(key, value) -> None`, `delete(key) -> bool`, `flush() -> int` (number of dirty entries flushed to L2), and optional inspection helpers like `dirty_count()` or basic stats (`l1_hits`, `l1_misses`, `l2_writes`).
  - Raise `ValueError` on invalid configuration; propagate L2 exceptions directly to callers without swallowing them.
- **Time, Persistence & Concurrency Scope**
  - Single-threaded synchronous execution in the baseline; no background flush worker required initially.
  - No clock dependency in the baseline.
  - Persistence is delegated entirely to the injected L2 store abstraction.
- **Scale & Non-Functional Targets**
  - L1 operations (`get`, `put`, `delete` without L2 flush) should run in O(1) time; `flush()` runs in O(D) time where D is the number of dirty entries.
  - Expect L1 capacities up to tens of thousands of entries and bursty repeated updates to hot keys that benefit from write coalescing.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- How to handle `delete(key)` under `WRITE_BACK` mode: write-through delete immediately to L2 vs. storing a deletion marker in L1 until flush, and how each interacts with L1 capacity and failed flushes.
- Whether `get` misses should always promote L2 values into L1 (write-allocate / read-allocate) or skip L1 promotion when evicting a dirty entry would require a costly L2 write.
- How to keep L1 recency tracking and dirty-entry enumeration both fast without scanning the entire L1 on `flush()`.
- Failure semantics on partial `flush()` failures: stop on first L2 error vs. attempt remaining dirty entries and report partial failures.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Read-Through Loader with Negative Caching):** Add an optional read-through loader when L2 misses, and ask how the cache should handle repeatedly requested missing keys without hammering L2 on every lookup.
- **Wrench 2 (Asynchronous Background Flush with Backpressure):** Move write-back flushing to a background worker thread with a configurable cap on dirty entries (`dirty_max`). Ask how `put` behaves when the dirty ratio hits the cap and how concurrent `get`/`put` calls avoid racing with an in-flight flush of the same key.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens in write-back mode if you update `"k1"` in L1, then insert enough other keys to evict `"k1"`, and the L2 write throws a timeout error. What state is L1 in now?
- **Level 2 (Constraint/Property):** Every state change to L1 and its dirty flag needs to happen only after the required L2 durability step succeeds, and deleting a key in write-back mode must prevent an older L2 copy from reappearing on the next read.
- **Level 3 (Conceptual Pivot):** Treat L2 calls as the commit boundary: write to L2 before mutating or evicting the corresponding L1 state, and decide whether deletes bypass write-back or occupy a tracked deletion state until flushed.
- **Level 4 (Direct Rescue):** Maintain an L1 LRU cache plus a separate dirty key set. On write-back `put`, update L1 and add the key to `dirty`; before evicting the LRU victim, if it is in `dirty`, write it to L2 first and abort the insert without mutating L1 if L2 raises. For write-back `delete`, either delete directly from L2 before removing from L1 or store a tombstone entry in L1 marked dirty and flushed as `l2.delete(key)` on eviction or `flush()`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Failure atomicity on L2 errors:** "If L2 raises during a write-through `put`, a write-back eviction flush, or explicit `flush()`, should L1 stay unchanged for the failed key so no dirty write is silently dropped?" (Default assumption: yes, treat L2 acceptance as the commit boundary before mutating or clearing dirty state.)
- **2. Write-back `delete` coherence:** "In write-back mode, should `delete(key)` delete from L2 immediately or buffer a pending delete marker so `get(key)` cannot resurrect the stale L2 value before `flush()`?" (Default assumption: buffer a pending delete marker in L1 and apply `l2.delete(key)` on eviction or `flush()`.)
- **3. Read-miss promotion:** "On an L1 miss that hits L2, should the value be promoted into L1 even if that triggers evicting and flushing a dirty entry?" (Default assumption: yes, standard read-allocate with LRU eviction.)
- **4. `None` value semantics:** "Does `None` denote a missing key rather than a storable value?" (Default assumption: yes, `None` means miss; reject `put(key, None)` or use an internal delete sentinel.)
- **5. Concurrency and persistence scope:** "Is the baseline single-threaded and synchronous with an injected L2 interface, leaving async background flushing for later?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
WritePolicy (Enum: WRITE_THROUGH, WRITE_BACK)

BackingStore (Protocol)
  +-- get(key) -> V | None
  +-- put(key, value) -> None
  +-- delete(key) -> None

TwoTierCache
  +-- _l2: BackingStore
  +-- _capacity: int
  +-- _policy: WritePolicy
  +-- _l1: OrderedDict[K, _Entry]   (LRU at head, MRU at tail)
  +-- _dirty: set[K]
  +-- get(key) -> V | None
  +-- put(key, value) -> None
  +-- delete(key) -> bool
  +-- flush() -> int
  +-- dirty_count() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses Python's `OrderedDict` plus a `_dirty: set[K]` instead of hand-coding a doubly linked list and separate dirty queue, saving 80+ lines while preserving exact O(1) operations.
- Keeps `flush()` synchronous and stops on the first L2 exception while preserving the dirty flag for remaining entries, rather than building retry queues, background threads, or WAL files.
- Represents write-back pending deletes with a module-level `_DELETED` sentinel inside `_l1` instead of a second map, so pending deletes participate uniformly in capacity, LRU eviction, and `flush()`.

### Data Structures, Invariants & Complexity

- **Backing structures:** `OrderedDict[K, object]` for L1 recency order (`move_to_end` on access, `next(iter(...))` for LRU victim), paired with `_dirty: set[K]` for O(D) `flush()`.
- **Key invariants:**
  - `len(self._l1) <= self._capacity` at all times; `_dirty` is always a subset of `_l1.keys()`.
  - In `WRITE_THROUGH` mode, `_dirty` is always empty and every L2 call completes before L1 mutates.
  - Before evicting LRU victim `v`, if `v in _dirty`, L2 write/delete runs first; if L2 raises, `v` stays in `_l1` and `_dirty` and the incoming insert aborts cleanly.
  - A `_DELETED` sentinel in `_l1` masks any stale L2 value on `get(key)` until flushed or overwritten by a newer `put(key, value)`.
- **Complexity:** O(1) for `get` (L1 hit), `put`, and `delete` (excluding L2 latency); O(D) for `flush()` where D is `len(_dirty)`; O(capacity) space.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import OrderedDict
from enum import Enum
from typing import Generic, Protocol, TypeVar

K, V = TypeVar("K"), TypeVar("V")
_DELETED = object()


class WritePolicy(Enum):
    WRITE_THROUGH = "write_through"
    WRITE_BACK = "write_back"


class BackingStore(Protocol[K, V]):
    def get(self, key: K) -> V | None: ...
    def put(self, key: K, value: V) -> None: ...
    def delete(self, key: K) -> None: ...


class TwoTierCache(Generic[K, V]):
    def __init__(self, l2: BackingStore[K, V], capacity: int, policy: WritePolicy) -> None:
        if capacity <= 0 or not isinstance(policy, WritePolicy):
            raise ValueError("invalid cache configuration")
        self._l2, self._cap, self._policy = l2, capacity, policy
        self._l1: OrderedDict[K, object] = OrderedDict()
        self._dirty: set[K] = set()

    def _evict_if_full(self) -> None:
        if len(self._l1) < self._cap:
            return
        victim = next(iter(self._l1))
        if victim in self._dirty:
            self._persist(victim)  # raises before mutating L1 on L2 failure
            self._dirty.remove(victim)
        del self._l1[victim]

    def _persist(self, key: K) -> None:
        val = self._l1[key]
        self._l2.delete(key) if val is _DELETED else self._l2.put(key, val)  # type: ignore[arg-type]

    def get(self, key: K) -> V | None:
        if key in self._l1:
            self._l1.move_to_end(key)
            return None if self._l1[key] is _DELETED else self._l1[key]  # type: ignore[return-value]
        val = self._l2.get(key)
        if val is not None:
            self._evict_if_full()
            self._l1[key] = val
        return val

    def put(self, key: K, value: V) -> None:
        if value is None:
            raise ValueError("value cannot be None")
        if self._policy is WritePolicy.WRITE_THROUGH:
            self._l2.put(key, value)
        if key not in self._l1:
            self._evict_if_full()
        self._l1[key] = value
        self._l1.move_to_end(key)
        if self._policy is WritePolicy.WRITE_BACK:
            self._dirty.add(key)

    def delete(self, key: K) -> bool:
        exists = (key in self._l1 and self._l1[key] is not _DELETED) or (key not in self._l1 and self._l2.get(key) is not None)
        if not exists:
            return False
        if self._policy is WritePolicy.WRITE_THROUGH:
            self._l2.delete(key)
            self._l1.pop(key, None)
            return True
        if key not in self._l1:
            self._evict_if_full()
        self._l1[key] = _DELETED
        self._l1.move_to_end(key)
        self._dirty.add(key)
        return True

    def flush(self) -> int:
        flushed = 0
        for key in list(self._dirty):
            self._persist(key)
            self._dirty.remove(key)
            if self._l1.get(key) is _DELETED:
                del self._l1[key]
            flushed += 1
        return flushed
```

### Must-Pass Verification & Edge-Case Tests

- **1. Write coalescing and eviction flush (`WRITE_BACK`):** With `capacity=2`, call `put("a", 1)` five times with updated values (`1..5`); assert 0 L2 writes so far. Insert `"b"` and `"c"` to evict `"a"`; assert L2 receives exactly one write `("a", 5)`.
- **2. L2 failure during eviction preserves dirty data:** Inject an L2 that fails on `put("a", 5)`, then insert `"c"` to trigger eviction of dirty `"a"`; assert the exception propagates, `"a"` remains in L1 and dirty, and `"c"` was NOT inserted.
- **3. Write-back delete masks stale L2 copy:** Seed `"a": 1` in L2, call `delete("a")` in `WRITE_BACK` mode, then immediately call `get("a")`; assert `get("a") is None` even before `flush()`, and after `flush()`, assert `"a"` is removed from L2.
- **4. Partial `flush()` failure recovery:** Have 3 dirty keys where L2 fails on the second key; assert the first key is no longer dirty, the remaining two stay dirty, and a retry `flush()` after L2 recovers flushes the remaining 2 keys cleanly.
- **5. `WRITE_THROUGH` failure atomicity:** Seed `"a": 1` in L1 and L2, make L2 fail on `put("a", 2)`; assert `put("a", 2)` raises and `get("a")` still returns `1` with zero divergence.
