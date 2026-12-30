# TTL Expiring Cache - Interviewer Spec

- **Source:** lld/components/todo_ttl_cache.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Bounded in-memory key-value cache where every entry expires after a millisecond TTL, with LRU eviction among live entries.
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `put` (with optional per-key `ttl_ms`), `get`, `delete`, `get_ttl_remaining_ms`, `purge_expired`, and `__len__`.
  - Exact expiry boundary semantics and preferring expired-entry removal over live LRU eviction at capacity.
- **Out of scope:**
  - Sliding TTL on `get()`, background reaper threads, and singleflight cache-aside loaders (save for follow-up wrenches).
  - Persistence, distributed invalidation, and thread safety.

## Opening Prompt (Given Upfront)

Design and implement a bounded in-memory key-value cache where entries automatically expire after a time-to-live (TTL). Callers can provide a default TTL for the cache or override it per entry, inspect remaining TTL, delete entries, and trigger cleanup of expired items. When the cache reaches capacity, live entries should follow LRU eviction. Clarify any time, boundary, or API questions before diving into the design.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The cache stores generic key-value pairs (`Generic[K, V]`) in a single bounded cache instance.
  - Each entry has an absolute expiration timestamp `expires_at_ms = t + ttl_ms` computed from the write time `t`.
  - Capacity counts live entries stored in the cache.
- **Core Business Rules & Limits**
  - `put(key, value, ttl_ms=None)` uses `ttl_ms` if provided, otherwise `default_ttl_ms`.
  - Updating an existing key via `put` replaces its value, resets its expiration to `clock() + resolved_ttl_ms`, and marks it most recently used.
  - When inserting a new key at capacity, expired entries must be removed first; only if the cache is still at capacity after removing expired entries should it evict the least recently used live entry.
  - `get(key)` returns the value and marks the key most recently used if present and live. Reading a key does NOT extend or refresh its TTL (fixed TTL, not sliding).
  - `get(key)` on an expired entry removes that expired entry and returns `None`.
  - `delete(key)` removes the entry if present, returning `True` only if the key was live at the time of deletion; if absent or already expired, it removes any stale entry and returns `False`.
  - `get_ttl_remaining_ms(key)` returns `expires_at_ms - clock()` when live (`> 0`); if absent or expired, it removes any expired entry and returns `None`.
  - `purge_expired()` removes all currently expired entries and returns the count of entries purged.
  - `__len__()` returns the count of currently live (unexpired) entries.
- **Exact Boundaries & Edge Cases**
  - An entry written at time `t` with `ttl_ms` expires at `expires_at_ms = t + ttl_ms` and is expired whenever `clock() >= expires_at_ms` (live for `[t, t + ttl_ms)`).
  - At `clock() == expires_at_ms - 1`, `get_ttl_remaining_ms` returns `1` and the entry is live; at `clock() == expires_at_ms`, it is expired and returns `None`.
  - `capacity <= 0` or `default_ttl_ms <= 0` in the constructor raises `ValueError`.
  - Resolved `ttl_ms <= 0` in `put` raises `ValueError`.
  - If `delete(key)` encounters an already-expired key, it cleans up that entry and returns `False`, so a subsequent `purge_expired()` call must NOT count that already-removed entry again.
  - If `put` updates a key that was still stored internally as expired, treat it cleanly without miscounting capacity or leaving duplicate expiration records active.
- **API, Return Values & Error Contracts**
  - `TTLCache(capacity: int, default_ttl_ms: int, clock: Callable[[], int] | None = None)`: raises `ValueError` if `capacity <= 0` or `default_ttl_ms <= 0`.
  - `put(key: K, value: V, ttl_ms: int | None = None) -> None`: raises `ValueError` if resolved `ttl_ms <= 0`.
  - `get(key: K) -> V | None`: returns live value or `None`.
  - `delete(key: K) -> bool`: returns `True` if live entry removed, `False` if absent or expired.
  - `get_ttl_remaining_ms(key: K) -> int | None`: returns positive remaining milliseconds or `None`.
  - `purge_expired() -> int`: returns integer count of expired entries purged.
  - `__len__() -> int`: returns integer count of currently live entries.
- **Time, Persistence & Concurrency Scope**
  - Time is supplied via optional `clock: Callable[[], int] | None = None` returning monotonic time in integer milliseconds. Default when omitted: `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; no persistence.
  - Single-threaded baseline; no background reaper threads required in the baseline.
- **Scale & Non-Functional Targets**
  - `get`, `delete`, and `get_ttl_remaining_ms` should run in O(1) time.
  - `put` should run in O(1) amortized time when expired entries are not scanned linearly on every write.
  - `purge_expired` may run in O(n) worst case, or O(k log n) if tracking expiration order.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Lazy vs. eager expiration and `__len__` accuracy:** Ask how they plan to handle expired entries sitting in memory so `put` at capacity and `__len__` never miscount expired items as live, and what tradeoffs exist between scanning on demand vs. maintaining an expiration-ordered index (like a min-heap or timing wheel).
- **Stale expiration entries on key update/delete:** If they propose an expiration heap or queue, ask what happens when a key is updated with a new TTL or deleted before its old expiration timestamp fires (lazy invalidation with generation/version IDs vs. indexed removal).
- **Handling `get_ttl_remaining_ms` side effects:** Ask whether inspecting an expired key should clean it up immediately and how that interacts with `purge_expired()` return counts.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Sliding TTL & background reaper):** "Product wants an optional sliding TTL mode where `get()` refreshes expiration, plus a background reaper thread that expires at most `batch_max` entries per tick without starving foreground requests. What changes in your data structures and locking?"
- **Wrench 2 (Cache stampede / singleflight):** "Under high concurrency, 500 threads miss on the same expired hot key at once and hammer the backing database. How would you add a thread-safe singleflight loader for cache-aside population?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if you insert a short-TTL entry and a long-TTL entry into a capacity-2 cache, advance time past the short TTL, and insert a third key. Which entry gets dropped?"
- **Level 2 (Constraint/Property):** "At capacity, you must reclaim expired entries before evicting any live LRU item, and calling `delete` or `get` on an already-expired entry must clean it up so `purge_expired()` does not count it later."
- **Level 3 (Conceptual Pivot):** "Separate recency ordering (for live LRU eviction) from expiration tracking (for quickly finding expired entries before evicting live ones), and tag entries with a version or timestamp so stale expiration records are safely skipped."
- **Level 4 (Direct Rescue):** "Use an `OrderedDict` (key -> `(value, expires_at_ms, version)`) for O(1) lookup and LRU order, paired with a min-heap of `(expires_at_ms, version, key)` to pop expired entries cleanly in `purge_expired`, `len`, and `put`-at-capacity before falling back to `popitem(last=False)`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Expiry boundary and clock unit:** "Are TTLs in integer milliseconds via an injectable clock, and is an entry expired at `clock() >= t + ttl_ms`?" (Default: yes, half-open live interval `[t, t + ttl_ms)` with injectable `clock` defaulting to `time.monotonic_ns() // 1_000_000`.)
- **Fixed vs. sliding TTL on read:** "Does `get(key)` refresh LRU recency only, or does it also extend the entry's TTL?" (Default: fixed TTL; `get` refreshes LRU order only, while updating `put` resets TTL.)
- **Capacity eviction priority:** "When inserting a new key at capacity, should expired entries be purged before evicting any live LRU item?" (Default: yes, always reclaim expired entries first.)
- **Cleanup semantics on `delete`, `get_ttl_remaining_ms`, and `purge_expired`:** "If `delete` or `get_ttl_remaining_ms` hits an already-expired key, should it return `False`/`None` and clean it up so `purge_expired()` does not double-count it?" (Default: yes.)
- **Validation and concurrency scope:** "Should non-positive `capacity`, `default_ttl_ms`, or `ttl_ms` raise `ValueError`, and is a single-threaded baseline without a background reaper thread expected?" (Default: yes to both.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
_Entry[V] (tuple or slots record)
  - value: V
  - expires_at_ms: int
  - version: int

TTLCache[K, V]
  - _capacity: int
  - _default_ttl_ms: int
  - _clock: Callable[[], int]
  - _entries: OrderedDict[K, tuple[V, int, int]]   (LRU -> MRU)
  - _expiry_heap: list[tuple[int, int, K]]         (min-heap by expires_at_ms)
  - _version_seq: int
  --------------------------------
  + put(key, value, ttl_ms=None) -> None
  + get(key) -> V | None
  + delete(key) -> bool
  + get_ttl_remaining_ms(key) -> int | None
  + purge_expired() -> int
  + __len__() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Pairing `OrderedDict` (O(1) lookup + LRU order) with a version-stamped `heapq` min-heap handles expired-first eviction, accurate `__len__`, and exact `purge_expired` counts in ~55 lines without an indexed heap or background reaper thread.
- Lazy stale-entry skipping via monotonic `_version_seq` avoids O(n) heap removals on `put` updates and `delete`, while staying completely deterministic with an injected `clock`.
- Skip background daemon threads, sliding-TTL policy strategy classes, and singleflight loaders until the follow-up wrench.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_entries: OrderedDict[K, tuple[V, int, int]]` maps `key -> (value, expires_at_ms, version)` in LRU-to-MRU order; `_expiry_heap: list[tuple[int, int, K]]` orders expiration timestamps via `heapq`.
- **Invariants:** A heap tuple `(exp, ver, key)` is live iff `key in _entries` and `_entries[key][2] == ver`; `len(_entries)` equals live count immediately after `purge_expired()`; `put` always calls `purge_expired()` when at capacity before falling back to LRU eviction.
- **Thread safety:** Single-threaded baseline; adding a background reaper or multi-threaded callers requires a lock protecting `_entries` and `_expiry_heap` together.
- **Complexity:** `get`, `delete`, `get_ttl_remaining_ms` are O(1); `put` is O(log n) amortized per write (O(1) if heap is only pushed/popped lazily); `purge_expired` is O(k log n) for `k` popped heap records; space is O(capacity + stale heap entries, bounded by occasional compaction).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
import heapq
import time
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class TTLCache(Generic[K, V]):
    def __init__(
        self,
        capacity: int,
        default_ttl_ms: int,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if capacity <= 0 or default_ttl_ms <= 0:
            raise ValueError("capacity and default_ttl_ms must be positive")
        self._capacity = capacity
        self._default_ttl_ms = default_ttl_ms
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._entries: OrderedDict[K, tuple[V, int, int]] = OrderedDict()
        self._expiry_heap: list[tuple[int, int, K]] = []
        self._version = 0

    def _evict_if_expired(self, key: K, now: int) -> bool:
        entry = self._entries.get(key)
        if entry is not None and now >= entry[1]:
            del self._entries[key]
            return True
        return False

    def put(self, key: K, value: V, ttl_ms: int | None = None) -> None:
        resolved = self._default_ttl_ms if ttl_ms is None else ttl_ms
        if resolved <= 0:
            raise ValueError("ttl_ms must be positive")
        now = self._clock()
        self._evict_if_expired(key, now)
        if key not in self._entries and len(self._entries) >= self._capacity:
            self.purge_expired()
            if len(self._entries) >= self._capacity:
                self._entries.popitem(last=False)
        self._version += 1
        expires_at = now + resolved
        self._entries[key] = (value, expires_at, self._version)
        self._entries.move_to_end(key)
        heapq.heappush(self._expiry_heap, (expires_at, self._version, key))

    def get(self, key: K) -> V | None:
        now = self._clock()
        if key not in self._entries or self._evict_if_expired(key, now):
            return None
        self._entries.move_to_end(key)
        return self._entries[key][0]

    def delete(self, key: K) -> bool:
        now = self._clock()
        if key not in self._entries or self._evict_if_expired(key, now):
            return False
        del self._entries[key]
        return True

    def get_ttl_remaining_ms(self, key: K) -> int | None:
        now = self._clock()
        if key not in self._entries or self._evict_if_expired(key, now):
            return None
        return self._entries[key][1] - now

    def purge_expired(self) -> int:
        now = self._clock()
        purged = 0
        while self._expiry_heap and self._expiry_heap[0][0] <= now:
            _, ver, key = heapq.heappop(self._expiry_heap)
            entry = self._entries.get(key)
            if entry is not None and entry[2] == ver:
                del self._entries[key]
                purged += 1
        return purged

    def __len__(self) -> int:
        self.purge_expired()
        return len(self._entries)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_ttl_cache`.
- **Invalid arguments:** Non-positive `capacity`, `default_ttl_ms`, or per-key `ttl_ms` raises `ValueError`.
- **Exact expiry boundary:** Live at `expires_at_ms - 1` (`get_ttl_remaining_ms == 1`), expired at `expires_at_ms` (`get` and `get_ttl_remaining_ms` return `None`, `len` drops to `0`).
- **Expired-first capacity reclamation:** At capacity, inserting a new key drops expired entries before evicting any live LRU key.
- **LRU eviction and update TTL reset:** Among live entries, `get` refreshes LRU order; updating an existing key resets its TTL from the current clock and ignores the stale older heap entry.
- **No double-counting between `delete` and `purge_expired`:** Calling `delete` on an expired key returns `False` and removes it so `purge_expired()` counts only remaining expired keys.
