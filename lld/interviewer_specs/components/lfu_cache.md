# LFU Cache - Interviewer Spec

- **Source:** lld/components/todo_lfu_cache.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Fixed-capacity in-memory Least Frequently Used (LFU) cache with LRU tie-breaking within the same frequency tier.
  - Operations: `get`, `put`, `delete`, `get_frequency`, and `__len__`.
  - Accurate eviction even after deleting the sole entry at the current minimum frequency.
  - O(1) time for every public operation.
- **Out of scope:**
  - Frequency decay/aging, maximum frequency caps, or admission filters (save for follow-up wrenches).
  - TTL expiration, persistence, resizing, and concurrency locking.

## Opening Prompt (Given Upfront)

Design and implement a fixed-capacity in-memory Least Frequently Used (LFU) cache. When the cache is full and a new key is inserted, it should evict the entry with the lowest access frequency, breaking ties by least recently used. Callers also need to delete entries explicitly and inspect a key's current access frequency. Ask any clarifying questions you need before designing the API and internals.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The cache stores generic key-value pairs (`Generic[K, V]`) in a single cache instance.
  - Each live entry tracks its value, its integer access frequency, and its recency position relative to other entries sharing the same frequency.
  - Capacity is counted by number of stored entries.
- **Core Business Rules & Limits**
  - Inserting a new key sets its initial access frequency to 1 and places it as most recently used within frequency tier 1.
  - `get(key)` on a present key returns its value, increments its frequency by 1, and marks it most recently used within its new frequency tier.
  - `put(key, value)` on an already-present key updates its value, increments its frequency by 1, and marks it most recently used within its new frequency tier (it never evicts).
  - `put(key, value)` on an absent key when `size == capacity` evicts the least frequently used entry (breaking ties by least recently used within that minimum frequency tier) before inserting the new key at frequency 1.
  - `delete(key)` removes the key if present; subsequent evictions must still pick the true lowest-frequency, least-recently-used remaining entry.
  - Reinserting a previously deleted key treats it as brand new, starting at frequency 1.
- **Exact Boundaries & Edge Cases**
  - `capacity <= 0` in the constructor is invalid and must raise `ValueError`.
  - `capacity == 1` is valid: inserting a second distinct key evicts the sole existing entry regardless of how high its frequency climbed.
  - Deleting the only entry in the minimum-frequency tier must not leave minimum-frequency tracking stale when a later eviction occurs (for example, deleting the only frequency-1 key when remaining keys have frequencies 2 and 3, then inserting/promoting a key to frequency 2 and triggering eviction, must evict the older frequency-2 key).
  - Calling `delete(key)` on an absent key or deleting twice returns `False` without raising.
  - Calling `get_frequency(key)` on a missing or deleted key returns `None` and does not modify frequencies or recency.
- **API, Return Values & Error Contracts**
  - `LFUCache(capacity: int)`: creates an empty cache; raises `ValueError` if `capacity <= 0`.
  - `get(key: K) -> V | None`: returns value on hit, `None` on miss.
  - `put(key: K, value: V) -> None`: inserts or updates; no return value.
  - `delete(key: K) -> bool`: returns `True` if removed, `False` if absent.
  - `get_frequency(key: K) -> int | None`: returns current integer frequency (`>= 1`) or `None` if absent.
  - `__len__() -> int`: returns the number of stored entries.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no persistence or disk backing.
  - No clock or TTL; frequency counts persist until eviction or explicit deletion.
  - Single-threaded baseline; concurrency is a follow-up topic.
- **Scale & Non-Functional Targets**
  - `get`, `put`, `delete`, `get_frequency`, and `__len__` must all run in O(1) time.
  - Space complexity should be O(capacity).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Maintaining minimum frequency across `delete`:** Notice that standard LeetCode LFU omits `delete`; when `delete` removes the sole key at `min_freq`, how will they find the next lowest occupied frequency in O(1) time? Ask them to compare a doubly linked list of non-empty frequency buckets vs. scanning upward from `min_freq` (and why scanning breaks worst-case O(1)).
- **Per-tier recency storage:** If asked whether each frequency bucket should use `OrderedDict` or a custom doubly linked list of entry nodes, bounce back and ask how each handles O(1) deletion and empty-bucket cleanup.
- **Updating an existing key's frequency on `put`:** If they question whether overwriting a value should bump frequency, confirm the rule (yes, updating `put` increments frequency by 1) and ask how they keep `get` and updating `put` sharing the same promotion path to avoid bugs.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Frequency pollution / aging):** "A key gets a huge traffic burst in hour 1 (frequency 100,000) and is never touched again, permanently occupying a slot. How would you add periodic frequency aging/decay (for example, halving counts every N operations) without breaking your O(1) hot path?"
- **Wrench 2 (Bounded counters or concurrency):** "Either cap the maximum frequency counter / add an admission filter (such as W-TinyLFU) so one-hit-wonder scans do not evict useful items, or make this cache safe for concurrent readers and writers. Walk through the exact invariants that break first."

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if you insert `a` (freq 3), `b` (freq 2), and `c` (freq 1), call `delete('c')`, insert `d` and promote it to freq 2, and then insert `e` at capacity. What value does your minimum-frequency tracker hold when `e` needs to evict?"
- **Level 2 (Constraint/Property):** "When `delete` removes the last item from the lowest frequency tier, the next lowest occupied tier could be arbitrarily higher than `min_freq + 1`, yet `delete` and the next eviction still need O(1) time."
- **Level 3 (Conceptual Pivot):** "Think about linking the active frequency buckets themselves in sorted frequency order, rather than assuming consecutive integers always exist between the smallest and next-smallest active frequencies."
- **Level 4 (Direct Rescue):** "Maintain a doubly linked list of non-empty frequency buckets (each bucket holding a doubly linked list or `OrderedDict` of entries in LRU order) plus a key-to-entry map. Promotion moves an entry to `bucket.next` (creating `freq + 1` if needed), deleting removes any emptied bucket in O(1), and the head bucket is always the true minimum frequency."

## Optimal Clarifying Questions (Candidate Checklist)

- **Tie-breaking within a frequency tier:** "When multiple entries share the minimum frequency, should we evict the least recently used among them?" (Default: yes, LFU with LRU tie-breaking.)
- **Frequency rules on updating `put` and reinsertion:** "Does overwriting an existing key via `put` increment its frequency and refresh recency, and does reinserting a deleted key start back at frequency 1?" (Default: yes to both.)
- **Explicit `delete` and O(1) minimum-frequency tracking:** "Since `delete(key)` can remove the sole entry at the current minimum frequency, must `delete` and subsequent evictions still run in O(1)?" (Default: yes, all operations are O(1).)
- **Invalid capacity and `capacity == 1`:** "Should `capacity <= 0` raise `ValueError`, and can `capacity == 1` evict a high-frequency sole entry when a new key arrives?" (Default: yes, raise `ValueError` for `<= 0` and evict the sole entry at `capacity == 1`.)
- **Persistence, aging, and thread safety:** "Is this purely in-memory and single-threaded without frequency decay for the baseline?" (Default: yes; keep aging and concurrency for follow-up.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
_FreqBucket[K, V]
  - freq: int
  - entries: OrderedDict[K, V]   (LRU at front, MRU at back)
  - prev: _FreqBucket | None
  - next: _FreqBucket | None

LFUCache[K, V]
  - _capacity: int
  - _head: _FreqBucket           (sentinel; _head.next is always min-freq bucket)
  - _tail: _FreqBucket           (sentinel)
  - _key_to_bucket: dict[K, _FreqBucket]
  --------------------------------
  + get(key) -> V | None
  + put(key, value) -> None
  + delete(key) -> bool
  + get_frequency(key) -> int | None
  + __len__() -> int
      |
      +--> owns doubly linked list of non-empty --> _FreqBucket
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Using a doubly linked list of `_FreqBucket` nodes where each bucket wraps an `OrderedDict[K, V]` gives true O(1) `delete` without writing a second custom doubly linked list for entry nodes.
- Avoid maintaining a separate `min_freq` integer that breaks when `delete` empties the lowest tier and forces a linear scan; the first real bucket `_head.next` is always the true minimum frequency in O(1).
- Skip generic eviction strategy interfaces, frequency-decay schedulers, and W-TinyLFU sketches in the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_key_to_bucket: dict[K, _FreqBucket]` for O(1) lookup, plus a sentinel-bounded doubly linked list of strictly ascending, non-empty `_FreqBucket` nodes, each containing an `OrderedDict[K, V]` ordered LRU -> MRU.
- **Invariants:** Every bucket between `_head` and `_tail` is non-empty and strictly ordered by `freq`; `_head.next` is always the minimum occupied frequency whenever the cache is non-empty; every key in `_key_to_bucket` exists in exactly one bucket.
- **Thread safety:** Single-threaded baseline; concurrent access would wrap all mutating methods (including `get`) with a lock because every hit promotes a key between buckets.
- **Complexity:** `get`, `put`, `delete`, `get_frequency`, and `__len__` are all O(1) worst-case time; space is O(capacity).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import OrderedDict
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class _FreqBucket(Generic[K, V]):
    def __init__(self, freq: int) -> None:
        self.freq = freq
        self.entries: OrderedDict[K, V] = OrderedDict()
        self.prev: _FreqBucket[K, V] | None = None
        self.next: _FreqBucket[K, V] | None = None


class LFUCache(Generic[K, V]):
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._capacity = capacity
        self._key_to_bucket: dict[K, _FreqBucket[K, V]] = {}
        self._head: _FreqBucket[K, V] = _FreqBucket(0)
        self._tail: _FreqBucket[K, V] = _FreqBucket(0)
        self._head.next, self._tail.prev = self._tail, self._head

    def _insert_after(self, node: _FreqBucket[K, V], new_bucket: _FreqBucket[K, V]) -> None:
        nxt = node.next
        assert nxt is not None
        new_bucket.prev, new_bucket.next = node, nxt
        node.next = nxt.prev = new_bucket

    def _remove_if_empty(self, bucket: _FreqBucket[K, V]) -> None:
        if not bucket.entries:
            assert bucket.prev is not None and bucket.next is not None
            bucket.prev.next, bucket.next.prev = bucket.next, bucket.prev

    def _promote(self, key: K, value: V) -> None:
        bucket = self._key_to_bucket[key]
        nxt = bucket.next
        if nxt is self._tail or nxt is None or nxt.freq != bucket.freq + 1:
            nxt = _FreqBucket(bucket.freq + 1)
            self._insert_after(bucket, nxt)
        del bucket.entries[key]
        nxt.entries[key] = value
        self._key_to_bucket[key] = nxt
        self._remove_if_empty(bucket)

    def get(self, key: K) -> V | None:
        bucket = self._key_to_bucket.get(key)
        if bucket is None:
            return None
        val = bucket.entries[key]
        self._promote(key, val)
        return val

    def put(self, key: K, value: V) -> None:
        if key in self._key_to_bucket:
            self._promote(key, value)
            return
        if len(self._key_to_bucket) >= self._capacity:
            min_bucket = self._head.next
            assert min_bucket is not None and min_bucket is not self._tail
            evicted_key, _ = min_bucket.entries.popitem(last=False)
            del self._key_to_bucket[evicted_key]
            self._remove_if_empty(min_bucket)
        first = self._head.next
        if first is self._tail or first is None or first.freq != 1:
            first = _FreqBucket(1)
            self._insert_after(self._head, first)
        first.entries[key] = value
        self._key_to_bucket[key] = first

    def delete(self, key: K) -> bool:
        bucket = self._key_to_bucket.pop(key, None)
        if bucket is None:
            return False
        del bucket.entries[key]
        self._remove_if_empty(bucket)
        return True

    def get_frequency(self, key: K) -> int | None:
        bucket = self._key_to_bucket.get(key)
        return None if bucket is None else bucket.freq

    def __len__(self) -> int:
        return len(self._key_to_bucket)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_lfu_cache`.
- **Invalid capacity:** `LFUCache(0)` and negative capacities raise `ValueError`.
- **LFU eviction with LRU tie-breaking:** Evicts lower-frequency keys first, then evicts the least recently accessed key among tied minimum-frequency entries.
- **Updating `put` promotes frequency:** Overwriting an existing key increments its frequency by 1 and protects it from eviction ahead of lower-frequency peers.
- **Deleting the sole min-frequency key:** Deleting the only frequency-1 entry when remaining keys are at frequencies 2 and 3, then triggering eviction, evicts the LRU frequency-2 key cleanly without stale `min_freq` bugs.
- **Reinsertion reset and `capacity == 1`:** Reinserting a deleted key resets its frequency to 1; a `capacity == 1` cache evicts even a high-frequency sole entry when a new key is inserted.
