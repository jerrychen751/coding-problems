"""
LRU Cache

Design a fixed-capacity in-memory Least Recently Used (LRU) cache with non-mutating
inspection, explicit deletion, dynamic capacity resizing, and hit/miss/eviction metrics.

Public API:

- CacheStats(hits, misses, evictions, size, capacity): frozen dataclass returned by
  get_stats().
- LRUCache(capacity: int): creates an empty cache. Raises ValueError if capacity <= 0.
- get(key: K) -> V | None: returns the value for key and marks it as most recently used.
  Returns None if key is absent. Increments hits on a hit and misses on a miss.
- peek(key: K) -> V | None: returns the value for key WITHOUT updating recency order or
  hit/miss counters. Returns None if key is absent.
- put(key: K, value: V) -> None: inserts or updates key and marks it as most recently
  used. If inserting a new key when size == capacity, evicts the least recently used
  entry and increments evictions by 1. Updating an existing key does not evict.
- delete(key: K) -> bool: removes key if present and returns True; otherwise returns
  False. Explicit deletion does not increment evictions.
- resize(capacity_new: int) -> None: changes the capacity limit. Raises ValueError if
  capacity_new <= 0. If capacity_new < current size, evicts the least recently used
  entries until size == capacity_new, incrementing evictions for each evicted entry.
- get_stats() -> CacheStats: returns current hits, misses, evictions, size, and capacity.
- __len__() -> int: returns the number of stored entries.

Complexity Targets:

- get, peek, put, delete, get_stats, __len__: O(1) time.
- resize: O(k) time, where k is the number of entries evicted.

Follow-up Extensions:

1. Make the cache thread-safe with coarse locking, then compare against striped locking.
2. Replace item-count capacity with a maximum byte budget where each entry supplies a
   weight_bytes cost.
3. Add an optional on_evict(key, value) callback invoked on eviction (never on delete).
"""

from __future__ import annotations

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
        raise NotImplementedError

    def get(self, key: K) -> V | None:
        raise NotImplementedError

    def peek(self, key: K) -> V | None:
        raise NotImplementedError

    def put(self, key: K, value: V) -> None:
        raise NotImplementedError

    def delete(self, key: K) -> bool:
        raise NotImplementedError

    def resize(self, capacity_new: int) -> None:
        raise NotImplementedError

    def get_stats(self) -> CacheStats:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError
