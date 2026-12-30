# LRU Cache - Interviewer Spec

- **Source:** lld/components/todo_lru_cache.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Fixed-capacity in-memory Least Recently Used (LRU) cache supporting generic keys and values.
  - Operations: `get`, `peek`, `put`, `delete`, dynamic `resize`, `get_stats`, and `__len__`.
  - Exact hit, miss, and eviction accounting via an immutable `CacheStats` snapshot.
  - O(1) core operations and O(k) shrink resizing where k is the number of evicted entries.
- **Out of scope:**
  - Time-based expiration (TTL), persistence to disk, or distributed cache replication.
  - Byte-weight budgets, eviction callbacks, and multi-threaded locking (save for follow-up wrenches).

## Opening Prompt (Given Upfront)

Design and implement an in-memory Least Recently Used (LRU) cache with a fixed capacity. Callers should be able to read and write entries, inspect an entry without disturbing recency, explicitly delete entries, resize the cache capacity at runtime, and query basic cache statistics like hits, misses, and evictions. Start by clarifying any requirements or edge cases before sketching your API and implementation.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The cache stores generic key-value pairs (`Generic[K, V]`) in a single cache instance.
  - Capacity is counted by number of stored entries (items), not by memory bytes.
  - Stats are returned as a frozen dataclass `CacheStats(hits, misses, evictions, size, capacity)`.
- **Core Business Rules & Limits**
  - `get(key)` marks the key as most recently used on a hit and increments `hits`; on a miss it increments `misses`.
  - `peek(key)` reads the value without updating recency order and without changing `hits` or `misses`.
  - `put(key, value)` inserts or updates `key` and marks it most recently used. Inserting a new key when `size == capacity` evicts the least recently used entry and increments `evictions` by 1.
  - Updating an existing key via `put` replaces its value, refreshes its recency to most recently used, and never triggers an eviction or increments `evictions`.
  - `delete(key)` removes the entry if present; explicit deletion never increments `evictions`.
  - `resize(capacity_new)` updates the capacity limit. If `capacity_new < size`, it immediately evicts the least recently used entries until `size == capacity_new`, incrementing `evictions` once per evicted entry. Growing capacity leaves existing entries and `evictions` untouched.
- **Exact Boundaries & Edge Cases**
  - `capacity == 1` is valid and must work cleanly (inserting a second distinct key evicts the first).
  - `capacity <= 0` in the constructor or `capacity_new <= 0` in `resize` is invalid and must raise `ValueError`.
  - Calling `delete(key)` on an absent key (or deleting the same key twice) returns `False` without raising or modifying counters.
  - Calling `peek` on a missing key returns `None` and leaves `misses` unchanged.
  - `CacheStats` is immutable so callers cannot mutate internal cache counters through the returned object.
- **API, Return Values & Error Contracts**
  - `LRUCache(capacity: int)`: raises `ValueError` if `capacity <= 0`.
  - `get(key: K) -> V | None`: returns value on hit, `None` on miss.
  - `peek(key: K) -> V | None`: returns value if present, `None` if absent.
  - `put(key: K, value: V) -> None`: inserts or updates; no return value.
  - `delete(key: K) -> bool`: returns `True` if removed, `False` if absent.
  - `resize(capacity_new: int) -> None`: raises `ValueError` if `capacity_new <= 0`.
  - `get_stats() -> CacheStats`: returns `CacheStats(hits, misses, evictions, size, capacity)`.
  - `__len__() -> int`: returns the current number of stored entries.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no disk persistence or serialization required.
  - No clock or TTL expiration; recency is purely access-order driven.
  - Single-threaded baseline is sufficient for the core implementation; thread safety is a follow-up.
- **Scale & Non-Functional Targets**
  - `get`, `peek`, `put`, `delete`, `get_stats`, and `__len__` must run in O(1) time.
  - `resize(capacity_new)` must run in O(k) time, where k is the number of entries evicted.
  - Space complexity should be O(capacity).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Recency ordering representation:** If asked whether to use Python's `OrderedDict` or write a custom doubly linked list with sentinel head/tail nodes, bounce back: ask what tradeoffs they see between standard-library clarity and explicit pointer manipulation in an interview setting.
- **Handling `None` as a stored value vs. missing key:** If asked how to distinguish a missing key from a key mapped to `None`, bounce back and ask how they would represent presence internally while keeping the `V | None` return contract.
- **Stats tracking approach:** If asked whether to maintain counters incrementally or compute `size` dynamically from storage, bounce back and ask which invariants are easier to keep consistent under updates, deletes, and resizes.
- **Sentinel nodes vs. nullable head/tail pointers:** If building a custom list, ask what edge cases sentinel nodes eliminate (such as `capacity == 1` and removing the only node).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Thread safety and lock contention):** "Multiple worker threads now share this cache under a 90% read / 10% write workload. Why is a simple read-write lock not enough for `get()`, and how does coarse locking compare against striped (sharded) locking?"
- **Wrench 2 (Byte-budget capacity and eviction hooks):** "Instead of an item count, the cache has a `max_bytes` budget where `put(key, value, weight_bytes)` supplies each entry's cost, plus an optional `on_evict(key, value)` callback fired on eviction (never on explicit delete). How do `put` and `resize` change, and what happens if one item exceeds `max_bytes` or `on_evict` calls back into the cache?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens to recency order and the `evictions` counter when you `peek` a key, update an existing key with `put`, and then `resize` down below the current size."
- **Level 2 (Constraint/Property):** "Both key lookup and moving an entry to the most-recent position need to run in O(1) time, including removing an arbitrary key during `delete`."
- **Level 3 (Conceptual Pivot):** "Separate fast lookup by key from maintaining access order: one index can map keys to positioned records so moving or unlinking any record takes constant work."
- **Level 4 (Direct Rescue):** "Pair a dictionary mapping `key -> node` with a doubly linked list (with dummy head and tail sentinels) ordered from most recent to least recent, or use `collections.OrderedDict` with `move_to_end` and `popitem(last=False)`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Capacity unit and invalid bounds:** "Is capacity counted by entry count or byte weight, and should `capacity <= 0` raise `ValueError`?" (Default: item count, `capacity >= 1`, raise `ValueError` on `<= 0`.)
- **Recency and metrics rules for `peek` vs. `get`:** "Does `peek` leave both recency order and hit/miss counters untouched, while `get` updates both?" (Default: yes, `peek` is strictly side-effect-free.)
- **Update and deletion vs. eviction accounting:** "Does overwriting an existing key with `put` refresh recency without evicting, and does explicit `delete` leave `evictions` unchanged?" (Default: yes to both; only capacity-driven removals increment `evictions`.)
- **Shrink behavior on `resize`:** "When `resize(capacity_new)` shrinks below current size, should we immediately evict LRU entries and count each one in `evictions`?" (Default: yes, evict immediately in LRU order and increment `evictions` per evicted entry.)
- **Concurrency and immutability scope:** "Is single-threaded execution fine for the baseline, and should `get_stats()` return an immutable snapshot?" (Default: single-threaded baseline, frozen `CacheStats` dataclass.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
CacheStats (frozen dataclass)
  - hits: int
  - misses: int
  - evictions: int
  - size: int
  - capacity: int

LRUCache[K, V]
  - _capacity: int
  - _entries: OrderedDict[K, V]   (oldest/LRU at front, newest/MRU at back)
  - _hits: int
  - _misses: int
  - _evictions: int
  --------------------------------
  + get(key) -> V | None
  + peek(key) -> V | None
  + put(key, value) -> None
  + delete(key) -> bool
  + resize(capacity_new) -> None
  + get_stats() -> CacheStats
  + __len__() -> int
      |
      +--> returns snapshots of --> CacheStats
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A single `LRUCache` class backed by `collections.OrderedDict` (or one private `_Node` + dict if asked to avoid `OrderedDict`) keeps the entire 45-minute solution under 60 lines and eliminates pointer-rewiring bugs on `capacity == 1`.
- Skip abstract `EvictionPolicy` hierarchies, `Singleton` wrappers, `synchronized` method decorators, and demo runner classes found in textbook solutions; keep locking and byte-weight policies as clean follow-up extensions.

### Data Structures, Invariants & Complexity

- **Backing structure:** `OrderedDict[K, V]` maintains O(1) key lookup plus doubly linked recency order (`move_to_end(key)` moves to MRU; `popitem(last=False)` evicts LRU).
- **Invariants:** `0 <= len(_entries) <= _capacity`; `_capacity >= 1`; `evictions` increments strictly on capacity overflow during new-key `put` or shrink `resize`, never on `delete` or in-place `put` update; `peek` mutates nothing.
- **Thread safety:** Single-threaded in baseline; a coarse `threading.Lock` (or key-striped locks for lower contention) wraps every mutating method including `get`, because `get` mutates recency order.
- **Complexity:** `get`, `peek`, `put`, `delete`, `get_stats`, `__len__` are O(1) time; `resize` is O(k) time for `k` evicted items; space is O(capacity).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


@dataclass(frozen=True)
class CacheStats:
    hits: int
    misses: int
    evictions: int
    size: int
    capacity: int


class LRUCache(Generic[K, V]):
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._capacity = capacity
        self._entries: OrderedDict[K, V] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get(self, key: K) -> V | None:
        if key not in self._entries:
            self._misses += 1
            return None
        self._hits += 1
        self._entries.move_to_end(key)
        return self._entries[key]

    def peek(self, key: K) -> V | None:
        return self._entries.get(key)

    def put(self, key: K, value: V) -> None:
        if key in self._entries:
            self._entries[key] = value
            self._entries.move_to_end(key)
            return
        if len(self._entries) >= self._capacity:
            self._entries.popitem(last=False)
            self._evictions += 1
        self._entries[key] = value

    def delete(self, key: K) -> bool:
        if key not in self._entries:
            return False
        del self._entries[key]
        return True

    def resize(self, capacity_new: int) -> None:
        if capacity_new <= 0:
            raise ValueError("capacity_new must be positive")
        self._capacity = capacity_new
        while len(self._entries) > self._capacity:
            self._entries.popitem(last=False)
            self._evictions += 1

    def get_stats(self) -> CacheStats:
        return CacheStats(
            hits=self._hits,
            misses=self._misses,
            evictions=self._evictions,
            size=len(self._entries),
            capacity=self._capacity,
        )

    def __len__(self) -> int:
        return len(self._entries)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_lru_cache`.
- **Invalid capacities:** `LRUCache(0)`, `LRUCache(-1)`, and `resize(0)` / `resize(-2)` all raise `ValueError`.
- **LRU eviction and in-place update:** Updating an existing key refreshes its recency and never triggers an eviction or bumps `evictions`.
- **Side-effect-free `peek`:** `peek(present)` and `peek(missing)` leave `hits`, `misses`, and LRU order completely unchanged so the peeked key is still evicted first.
- **Explicit `delete` accounting:** Deleting a present key returns `True`, deleting again returns `False`, and `evictions` remains `0`.
- **Shrink/grow `resize` and `capacity == 1`:** Shrinking evicts the oldest entries in order with exact `evictions` increments; growing allows new inserts without evicting; `capacity == 1` cleanly replaces its sole slot.
