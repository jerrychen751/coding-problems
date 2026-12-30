# Striped Concurrent Hash Map - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Thread-safe concurrent hash map partitioned into `num_stripes` independently synchronized shards supporting `get(key)`, `put(key, value)`, `delete(key)`, atomic `compute_if_absent(key, factory_fn)`, `size()` / `__len__()`, and a point-in-time consistent `snapshot() -> dict` without deadlocking under concurrent multi-stripe operations.
- **Out of scope:** Lock-free reads via immutable bucket copies (held as a wrench), per-stripe dynamic table resizing with separate bucket arrays when built on top of standard per-stripe maps (or full custom hash table resizing held as a wrench), distributed partitioning across machines, and weak-consistency iterators.

## Opening Prompt (Given Upfront)

Design a thread-safe concurrent hash map that reduces lock contention by partitioning keys across `N` independent lock stripes rather than guarding the entire map with a single global lock. Support standard reads, writes, and deletes, an atomic `compute_if_absent(key, factory_fn)` operation, and a consistent point-in-time `snapshot()` of the entire map that never deadlocks with concurrent writers.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys are arbitrary hashable values; values may be arbitrary objects (`None` represents a missing key on `get(key)` unless the candidate asks for a `default` argument or sentinel, in which case `get(key, default=None)` cleanly supports storing `None` too).
  - The map is configured with `num_stripes` (`> 0`, e.g., default `16` or `32`) independent concurrency partitions.
  - Keys mapping to different stripes must be able to execute `get`, `put`, `delete`, and `compute_if_absent` concurrently without blocking each other.
- **Core Business Rules & Limits**
  - Single-key operations (`get`, `put`, `delete`) lock only the single stripe owning `key`.
  - Atomic `compute_if_absent(key, factory_fn)`: if `key` is already present, return its existing value without invoking `factory_fn`; if `key` is absent, invoke `factory_fn()` (or `factory_fn(key)` - agree on zero-arg `factory_fn()` for clarity) at most once for concurrent callers targeting that same `key`, store the result, and return it.
  - Consistent `snapshot()`: returns a shallow copy (`dict`) representing a point-in-time linearizable view of the entire map across all stripes, such that concurrent mutations either appear completely before the snapshot or completely after it (no torn multi-stripe state), and mutating the returned dict never mutates the map.
  - Deadlock freedom: concurrent `snapshot()` calls (or future multi-key operations) racing with each other and with single-key writers must never deadlock.
- **Exact Boundaries & Edge Cases**
  - Constructor validates `num_stripes > 0`, raising `ValueError` otherwise.
  - `delete(key)` returns `True` if `key` was present and `False` if absent; never raises `KeyError`.
  - `put(key, value)` stores `value` and returns the previous value (or `None` if `key` was absent); arbitrary values including `None` may be stored safely when `get(key, default=None)` uses a missing-key check.
  - If `factory_fn()` inside `compute_if_absent` raises an exception, propagate the exception to the caller, leave `key` absent, and release the stripe lock properly so the stripe is not wedged.
  - Re-entrant callback hazard: what if `factory_fn()` inside `compute_if_absent` calls back into the same map (for example, `put` or `get` on another key or the same key)? Clarify that non-reentrant locks will deadlock if `factory_fn` touches the same stripe or triggers `snapshot()`, and ask the candidate how they handle or document that risk.
  - `__len__()` / `size()`: clarify whether exact consistent count across all stripes (locking all stripes) or fast approximate sum is expected; exact count or atomic counter maintained per stripe is clean and easy to reason about.
- **API, Return Values & Error Contracts**
  - `StripedHashMap(num_stripes: int = 16)`
  - `get(key: K, default: V | None = None) -> V | None`
  - `put(key: K, value: V) -> V | None` (returns previous value or `None`)
  - `delete(key: K) -> bool`
  - `compute_if_absent(key: K, factory_fn: Callable[[], V]) -> V`
  - `snapshot() -> dict[K, V]`
  - `__len__() -> int`
  - Raise `ValueError` for invalid `num_stripes <= 0`; raise `TypeError` if `factory_fn` is not callable.
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency is strictly in scope; stress tests run many threads performing mixed `get`, `put`, `delete`, `compute_if_absent`, and `snapshot` operations concurrently.
  - Purely in-memory; no clock dependency or persistence.
- **Scale & Non-Functional Targets**
  - Single-key operations should be O(1) average time and touch only 1 of `N` locks.
  - `snapshot()` runs in O(N + M) time where N is `num_stripes` and M is total entries.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Holding the stripe lock while executing `factory_fn()` in `compute_if_absent` (guarantees strictly once execution and simple code, but blocks other keys on the same stripe and risks re-entrant deadlocks) vs. per-key in-flight reservation outside the stripe lock.
- Canonical lock ordering for multi-stripe operations (`snapshot()`, or multi-key atomic `transfer(k1, k2)`): acquiring stripe locks strictly in ascending index order `0 .. num_stripes - 1` and releasing in reverse inside `try/finally`.
- Implementing each stripe over a language-native map vs. building custom per-stripe hash buckets with explicit load-factor resizing.
- Tracking `len()` via a dedicated atomic/locked size counter vs. summing per-stripe sizes under locks.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Per-Stripe Custom Bucket Resizing Without Stopping Other Stripes):** Replace each stripe's built-in `dict` with custom open-chaining bucket arrays and add dynamic resizing when a stripe's load factor exceeds `0.75`. Ask how to resize one stripe independently without blocking unrelated stripes, and how `snapshot()` coordinates safely during a stripe resize.
- **Wrench 2 (Lock-Free Reads / Slow `factory_fn` Contention):** Suppose `compute_if_absent` runs a 50 ms `factory_fn` and reads outnumber writes 100:1. Ask how to prevent a slow `factory_fn` on key `"a"` from blocking unrelated key `"b"` on the same stripe, and discuss how immutable bucket snapshots or read-write stripe locks could speed up concurrent readers.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose Thread 1 runs `snapshot()` while Thread 2 runs `snapshot()` and Thread 3 runs `put(k, v)`. Could any combination of lock acquisition orders cause two threads to wait on each other forever?
- **Level 2 (Constraint/Property):** Enforcing a single global order on stripe indices whenever more than one stripe lock is held eliminates circular wait completely, and wrapping multi-lock acquisition in `try/finally` guarantees no lock leaks if an error occurs.
- **Level 3 (Conceptual Pivot):** Partition the map into a fixed list of `Stripe(lock, data)` objects indexed by `hash(key) % num_stripes`. Use a helper context manager that acquires stripes in sorted index order for `snapshot()`, and use the single owning stripe's lock for `get`, `put`, `delete`, and `compute_if_absent`.
- **Level 4 (Direct Rescue):** Create `self._stripes = [(threading.Lock(), {}) for _ in range(num_stripes)]`. Map any key via `idx = hash(key) % self._num_stripes`. For `get`/`put`/`delete`/`compute_if_absent`, lock only `self._stripes[idx]`. For `snapshot()`, acquire every stripe lock in ascending order `0 -> num_stripes - 1` (tracking acquired locks so `finally` always releases every acquired lock in reverse order), copy all key-value pairs into a new `dict`, release all locks, and return the copy.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Stripe backing storage:** "Can each stripe wrap a native Python `dict` protected by its own `threading.Lock`, rather than implementing open-chaining hash buckets from scratch in the baseline?" (Default assumption: yes, per-stripe `dict` + lock; custom bucket resizing is a follow-up.)
- **2. `compute_if_absent` lock duration and re-entrancy:** "Should `compute_if_absent(key, factory_fn)` hold the stripe lock while running `factory_fn()` to guarantee at-most-once execution, and document that re-entrant calls from `factory_fn` back into the map are unsupported?" (Default assumption: yes for fast in-memory factories; per-key reservations for slow I/O factories is a follow-up.)
- **3. `snapshot()` consistency and deadlock freedom:** "Must `snapshot()` return a linearizable point-in-time shallow copy across all stripes without deadlocking against concurrent `snapshot()` or single-key writes?" (Default assumption: yes, acquire all stripe locks strictly in ascending index order `0..N-1`.)
- **4. `__len__()` accuracy:** "Should `len(map)` be exact across all stripes or a fast approximate sum?" (Default assumption: maintain an exact locked/per-stripe count or lock all stripes; locking stripes in order is exact and shares the same helper as `snapshot()`.)
- **5. `None` values:** "Should storing `None` as a value be supported cleanly so `compute_if_absent` and `get(key, default)` distinguish absent keys from stored `None`?" (Default assumption: yes, check key membership with `key in stripe.data`.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
_Stripe
  +-- lock: threading.Lock
  +-- data: dict[K, V]

StripedHashMap
  +-- _stripes: list[_Stripe]
  +-- get(key, default=None) -> V | None
  +-- put(key, value) -> V | None
  +-- delete(key) -> bool
  +-- compute_if_absent(key, factory_fn) -> V
  +-- snapshot() -> dict[K, V]
  +-- __len__() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses a fixed `list[_Stripe]` of `(threading.Lock, dict)` pairs instead of hand-coding custom hash buckets, probe arrays, or Java-style CAS segment trees, letting a candidate focus on lock granularity and deadlock-free multi-stripe locking in 45 minutes.
- Reuses one `_lock_all_stripes()` context manager (strictly ascending acquisition, reverse release inside `try/finally`) for both `snapshot()` and `__len__()`.
- Keeps `factory_fn()` synchronous under the single stripe lock rather than layering an internal singleflight map inside every stripe.

### Data Structures, Invariants & Complexity

- **Backing structures:** Fixed array `_stripes` of length `num_stripes`, each containing one `threading.Lock` and one `dict[K, V]`.
- **Key invariants:**
  - Key-to-stripe mapping `hash(key) % num_stripes` is pure and deterministic within the process, so every key belongs to exactly one stripe.
  - Deadlock freedom: single-key operations hold at most 1 lock; multi-stripe operations (`snapshot`, `__len__`) ALWAYS acquire locks strictly in ascending order `0, 1, ..., N - 1`, making circular wait impossible.
  - If `factory_fn()` raises inside `compute_if_absent`, the stripe lock is released via `with` and `key` remains absent.
  - `snapshot()` returns a freshly allocated `dict` so caller mutations never affect internal stripes.
- **Complexity:** O(1) average time for `get`, `put`, `delete`, `compute_if_absent` touching only 1 stripe lock; O(N + M) for `snapshot()` across N stripes and M total entries; O(N + M) space.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class _Stripe(Generic[K, V]):
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.data: dict[K, V] = {}


class StripedHashMap(Generic[K, V]):
    def __init__(self, num_stripes: int = 16) -> None:
        if num_stripes <= 0:
            raise ValueError("num_stripes must be positive")
        self._stripes = [_Stripe[K, V]() for _ in range(num_stripes)]

    def _stripe_for(self, key: K) -> _Stripe[K, V]:
        return self._stripes[hash(key) % len(self._stripes)]

    @contextmanager
    def _lock_all(self) -> Iterator[None]:
        acquired: list[threading.Lock] = []
        try:
            for stripe in self._stripes:  # strict ascending order prevents deadlock
                stripe.lock.acquire()
                acquired.append(stripe.lock)
            yield
        finally:
            for lock in reversed(acquired):
                lock.release()

    def get(self, key: K, default: V | None = None) -> V | None:
        stripe = self._stripe_for(key)
        with stripe.lock:
            return stripe.data.get(key, default)

    def put(self, key: K, value: V) -> V | None:
        stripe = self._stripe_for(key)
        with stripe.lock:
            prev = stripe.data.get(key)
            stripe.data[key] = value
            return prev

    def delete(self, key: K) -> bool:
        stripe = self._stripe_for(key)
        with stripe.lock:
            return stripe.data.pop(key, None) is not None

    def compute_if_absent(self, key: K, factory_fn: Callable[[], V]) -> V:
        if not callable(factory_fn):
            raise TypeError("factory_fn must be callable")
        stripe = self._stripe_for(key)
        with stripe.lock:
            if key in stripe.data:
                return stripe.data[key]
            val = factory_fn()
            stripe.data[key] = val
            return val

    def snapshot(self) -> dict[K, V]:
        with self._lock_all():
            out: dict[K, V] = {}
            for stripe in self._stripes:
                out.update(stripe.data)
            return out

    def __len__(self) -> int:
        with self._lock_all():
            return sum(len(s.data) for s in self._stripes)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Atomic `compute_if_absent` under contention:** Spawn 16 threads concurrently calling `compute_if_absent("k", counter_factory)`; assert `counter_factory` runs exactly once and all 16 threads receive the same value.
- **2. Cross-stripe parallelism:** Hold one stripe lock inside a blocked `compute_if_absent(k1, wait_on_event)` while another thread reads/writes a key `k2` hashed to a different stripe; assert `k2` completes immediately.
- **3. Exception safety inside `factory_fn`:** Have `factory_fn` raise `RuntimeError` on `k`; assert the exception propagates, `k` is not inserted, the lock is released, and a later `compute_if_absent(k, ok_factory)` succeeds.
- **4. Deadlock-free concurrent `snapshot()` stress test:** Run 8 writer threads and 4 snapshot threads for 500 iterations each; assert zero deadlocks and mutating returned snapshots never alters the map.
- **5. Storing `None` and deleting absent keys:** Store `put("n", None)` and verify `key` presence in `snapshot()`, `delete("missing")` returns `False`, and `StripedHashMap(0)` raises `ValueError`.
