"""
TTL Expiring Cache

Design a bounded in-memory key-value cache where every entry expires after a
time-to-live (TTL) measured in milliseconds, with LRU eviction among live entries.

Time Convention:

- The constructor accepts an optional clock: Callable[[], int] returning monotonic time
  in integer milliseconds. When omitted, use time.monotonic_ns() // 1_000_000.
- An entry written at time t with ttl_ms expires at expires_at_ms = t + ttl_ms.
- An entry is expired whenever clock() >= expires_at_ms.

Public API:

- TTLCache(capacity: int, default_ttl_ms: int, clock: Callable[[], int] | None = None):
  creates an empty cache. Raises ValueError if capacity <= 0 or default_ttl_ms <= 0.
- put(key: K, value: V, ttl_ms: int | None = None) -> None: stores key -> value with
  ttl_ms (or default_ttl_ms when ttl_ms is None). Raises ValueError if resolved
  ttl_ms <= 0. Updating an existing key replaces its value, resets its expiration from
  clock(), and marks it most recently used. When inserting a new key at capacity,
  remove expired entries first; only if still at capacity, evict the least recently
  used live entry.
- get(key: K) -> V | None: returns the value and marks key most recently used if key is
  present and unexpired. If absent or expired, removes any expired entry and returns None.
- delete(key: K) -> bool: removes key if present. Returns True only if key was live at
  the time of deletion; returns False if absent or already expired.
- get_ttl_remaining_ms(key: K) -> int | None: returns expires_at_ms - clock() if key is
  present and live (> 0); otherwise removes any expired entry and returns None.
- purge_expired() -> int: removes all currently expired entries and returns how many
  entries were purged.
- __len__() -> int: returns the count of currently live (unexpired) entries.

Complexity Targets:

- get, delete, get_ttl_remaining_ms: O(1) time.
- put: O(1) amortized when expired entries are not scanned on every write.
- purge_expired: O(n) worst case, or O(k log n) with an expiration order structure.

Follow-up Extensions:

1. Support sliding TTL mode where get() refreshes an entry's expiration window.
2. Add a background reaper thread that expires at most batch_max entries per tick.
3. Combine with a thread-safe singleflight loader for cache-aside population.
"""

from __future__ import annotations

from collections.abc import Callable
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
        raise NotImplementedError

    def put(self, key: K, value: V, ttl_ms: int | None = None) -> None:
        raise NotImplementedError

    def get(self, key: K) -> V | None:
        raise NotImplementedError

    def delete(self, key: K) -> bool:
        raise NotImplementedError

    def get_ttl_remaining_ms(self, key: K) -> int | None:
        raise NotImplementedError

    def purge_expired(self) -> int:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError
