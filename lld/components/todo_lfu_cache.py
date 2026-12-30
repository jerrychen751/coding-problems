"""
LFU Cache

Design a fixed-capacity in-memory Least Frequently Used (LFU) cache with LRU
tie-breaking among entries sharing the same frequency.

Public API:

- LFUCache(capacity: int): creates an empty cache. Raises ValueError if capacity <= 0.
- get(key: K) -> V | None: returns the value for key, increments its access frequency
  by 1, and marks it as most recently used within its new frequency tier. Returns None
  if key is absent.
- put(key: K, value: V) -> None:
  - If key is already present, updates its value, increments its frequency by 1, and
    marks it as most recently used within its new frequency tier.
  - If key is absent and size == capacity, evicts the least frequently used entry
    (breaking ties by least recently used) before inserting key with frequency 1.
- delete(key: K) -> bool: removes key if present and returns True; otherwise returns
  False. Deleting entries must leave subsequent evictions accurate.
- get_frequency(key: K) -> int | None: returns the current access frequency of key
  (1 after initial insertion, +1 on each get or updating put), or None if key is absent.
- __len__() -> int: returns the number of stored entries.

Complexity Targets:

- get, put, delete, get_frequency, __len__: O(1) time.

Follow-up Extensions:

1. Add periodic frequency aging/decay (halve counts every N operations) so stale hot
   keys do not permanently occupy cache slots.
2. Cap the maximum frequency counter or implement a W-TinyLFU admission filter.
3. Make the cache thread-safe for concurrent readers and writers.
"""

from __future__ import annotations

from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class LFUCache(Generic[K, V]):
    def __init__(self, capacity: int) -> None:
        raise NotImplementedError

    def get(self, key: K) -> V | None:
        raise NotImplementedError

    def put(self, key: K, value: V) -> None:
        raise NotImplementedError

    def delete(self, key: K) -> bool:
        raise NotImplementedError

    def get_frequency(self, key: K) -> int | None:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError
