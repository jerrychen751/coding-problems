# Bloom Filter (and Counting Bloom Filter) - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Space-efficient probabilistic membership set supporting `from_error_rate(items_expected, false_positive_rate)` factory sizing (plus explicit capacity/hash-count constructor), `add(item)`, `contains(item)` (or `__contains__`) guaranteeing zero false negatives and bounded false-positive rate up to `items_expected`, `union(other)` combining two compatible filters, and an optional `CountingBloomFilter` variant supporting `remove(item)` cleanly without introducing false negatives for remaining items.
- **Out of scope:** Scalable multi-slice dynamic growth (held as a wrench), Cuckoo filters (held as a wrench), disk serialization/mmap persistence, and cryptographic security against adversarial hash-flooding inputs.

## Opening Prompt (Given Upfront)

Design a space-efficient probabilistic set (Bloom filter) that tests whether an item is definitely absent or possibly present in a set, using far less memory than storing the items directly. Callers should be able to size a filter automatically from an expected item count and target false-positive rate, add and query items, and compute the union of two compatible filters. If time permits, also support a counting variant that allows removing previously added items.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Items are strings or bytes (or any serializable/stringifiable value converted cleanly to bytes; confirm `str | bytes` for deterministic cross-run hashing).
  - The standard `BloomFilter` supports insert-only membership (`add`, `contains`, `union`); deletion is not supported on the standard filter because clearing shared state could break unrelated items.
  - The optional `CountingBloomFilter` extends membership with `remove(item)` for items that were previously added.
- **Core Business Rules & Limits**
  - Probabilistic guarantee:
    - Zero false negatives: if `add(x)` was called (and not removed in the counting variant), `contains(x)` MUST always return `True`.
    - Bounded false positives: when fewer than or equal to `items_expected` distinct items have been added, the empirical false-positive rate for unseen items should stay near or below the requested `false_positive_rate`.
  - Auto-sizing (`from_error_rate(items_expected, false_positive_rate)`): computes an appropriate memory budget and hash count from `(items_expected, false_positive_rate)` rather than hardcoding magic sizes.
  - `union(other)`: returns a new filter representing the union of items from `self` and `other` without mutating either input. Only allowed when both filters are structurally compatible (same configured capacity/size and hash count/seed); incompatible filters must raise `ValueError`.
  - Counting variant `remove(item)`: decrements state only for items that appear present; must never underflow counters below 0, and must guard against counter overflow on repeated insertions of the same item.
- **Exact Boundaries & Edge Cases**
  - Validation: `items_expected <= 0`, `false_positive_rate <= 0.0`, or `false_positive_rate >= 1.0` must raise `ValueError`. Direct construction with non-positive size or hash count must also raise `ValueError`.
  - Empty filter: `contains(anything)` always returns `False`.
  - Duplicate `add(x)`: idempotent in the standard `BloomFilter`; in `CountingBloomFilter`, clarify whether adding the same item twice increments twice (so two `remove(x)` calls are needed, matching multiset semantics) or warns; multiset semantics is standard and straightforward.
  - Removing an item that was never added in `CountingBloomFilter`: if `contains(item)` is `False`, return `False` and do NOT modify internal state (note: removing a false-positive item is a known theoretical hazard of counting Bloom filters that the candidate should recognize if probed!).
  - Deterministic hashing: avoid Python's built-in `hash()`, which is randomized per process and poor at generating independent hash functions; use deterministic byte hashes instead.
  - Optional metadata helpers: expose `bit_count` (or capacity), `hash_count`, and `estimated_false_positive_rate()` (or `count_added`) for observability.
- **API, Return Values & Error Contracts**
  - `BloomFilter(bit_count: int, hash_count: int)` and `BloomFilter.from_error_rate(items_expected: int, false_positive_rate: float) -> BloomFilter`
  - `add(item: str | bytes) -> None`
  - `contains(item: str | bytes) -> bool` (and `__contains__`)
  - `union(other: BloomFilter) -> BloomFilter`
  - Optional `CountingBloomFilter`: same interface plus `remove(item: str | bytes) -> bool`.
  - Raise `ValueError` on invalid sizing parameters or incompatible `union`.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; single-threaded synchronous baseline; no clock dependency.
- **Scale & Non-Functional Targets**
  - `add` and `contains` must be O(k) time where k is the hash count (independent of total items stored).
  - Memory usage should stay close to the theoretical sub-byte-per-element probabilistic footprint (packed bit-level representation rather than storing full objects or multi-byte booleans per slot).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Sizing math: deriving optimal bit count `m = ceil(-n * ln(p) / (ln 2)^2)` and hash count `k = max(1, round((m / n) * ln 2))` vs. simpler approximations, and how rounding `m` and `k` affects memory vs. false-positive rate.
- Generating `k` hash positions cleanly: double hashing (`(h1 + i * h2) % m`) using two independent 64-bit hashes (or splitting one 128-bit digest) vs. running `k` separate salted hashes, and edge cases when `h2 == 0`.
- Bit storage representation in Python (`bytearray` with bit shifts vs. big integer bitmask vs. `array`) and how it affects `union` speed and memory footprint.
- In `CountingBloomFilter`, choosing counter width (4-bit nibbles vs. 8-bit bytes) and saturation vs. error on counter overflow.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Scalable Bloom Filter for Unknown Capacity):** Callers do not know `items_expected` in advance and keep inserting 10x more items than planned, causing the false-positive rate to degrade toward 100%. Design a `ScalableBloomFilter` that dynamically appends a new, larger slice with a tighter target error rate (`p * r^i`, e.g., `r = 0.5`) whenever the current slice reaches its capacity, keeping the overall false-positive probability bounded.
- **Wrench 2 (Space/Deletion Tradeoff vs. Cuckoo Filter):** A reviewer points out that `CountingBloomFilter` uses 4x-8x more memory than a standard Bloom filter and still risks false negatives if a caller mistakenly calls `remove()` on an item that was a false positive. Ask how a Cuckoo filter (or fingerprint table) compares on memory overhead, deletion safety, and worst-case insertion failure.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** If you store 1,000,000 bits in a Python `list[bool]`, roughly how many megabytes of RAM does it consume compared to a packed byte buffer? And what happens if you use Python's `hash(item + str(i))` across two different processes?
- **Level 2 (Constraint/Property):** You do not need `k` completely separate cryptographic hash invocations per item: two independent hash values derived from one digest are enough to generate `k` well-distributed indices in `[0, m)`.
- **Level 3 (Conceptual Pivot):** Size the bit vector with `m = ceil(-n * ln(p) / (ln 2)^2)` and `k = max(1, round((m / n) * ln 2))`, pack bits into a `bytearray((m + 7) // 8)`, and compute `k` positions via double hashing `(h1 + i * h2) % m` from a single deterministic digest (like `blake2b` or `sha256`).
- **Level 4 (Direct Rescue):** In `BloomFilter`, store `self._m`, `self._k`, and `self._bits = bytearray((m + 7) // 8)`. Compute a 16-byte `blake2b(data, digest_size=16).digest()`, unpack two unsigned 64-bit ints `h1, h2` (setting `h2 = h2 or 1`), and yield `(h1 + i * h2) % self._m` for `i in range(self._k)`. Set bit `pos` via `self._bits[pos >> 3] |= 1 << (pos & 7)` and test via `&`. For `union`, verify `(m, k)` match and bitwise-OR corresponding bytes. For `CountingBloomFilter`, replace the bit array with `bytearray(m)` counters incremented on `add` (capped at 255) and decremented on `remove` only when all `k` counters are `> 0`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Input types and cross-run determinism:** "Should items be `str | bytes` hashed with a deterministic digest rather than Python's process-salted `hash()`?" (Default assumption: yes, deterministic UTF-8/bytes hashing.)
- **2. Optimal sizing formula:** "Should `from_error_rate(n, p)` compute theoretical optimal `m = ceil(-n * ln(p) / (ln 2)^2)` and `k = max(1, round((m / n) * ln 2))`?" (Default assumption: yes.)
- **3. `union(other)` compatibility and immutability:** "Should `union` return a new `BloomFilter` without mutating either operand, and raise `ValueError` if `bit_count` or `hash_count` differ?" (Default assumption: yes.)
- **4. Counting variant removal and overflow:** "In `CountingBloomFilter`, should `remove(item)` return `False` without modifying counters if `item` is not present, and guard against counter underflow/overflow?" (Default assumption: yes, multiset semantics with 8-bit saturating or checked counters.)
- **5. Scope cuts (Scalable / Cuckoo filters):** "Are dynamic multi-slice growth and Cuckoo filters out of scope for the baseline?" (Default assumption: yes, held as follow-up extensions.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
BloomFilter
  +-- _m: int                  (total bits)
  +-- _k: int                  (number of hash positions per item)
  +-- _bits: bytearray         (len == (m + 7) // 8)
  +-- from_error_rate(items_expected, false_positive_rate) -> BloomFilter
  +-- add(item) -> None
  +-- contains(item) -> bool   (__contains__)
  +-- union(other) -> BloomFilter

CountingBloomFilter (parallel class sharing double-hash helper)
  +-- _m: int
  +-- _k: int
  +-- _counts: bytearray       (1 byte per bucket, saturated at 255)
  +-- add(item) -> None
  +-- contains(item) -> bool
  +-- remove(item) -> bool
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses Kirsch-Mitzenmacher double hashing `(h1 + i * h2) % m` from a single 16-byte `hashlib.blake2b` digest instead of running `k` separate SHA-256 calls or pulling in third-party MurmurHash3 C extensions.
- Packs bits tightly in a standard `bytearray` (`pos >> 3`, `1 << (pos & 7)`) for real ~1-bit-per-slot memory efficiency without needing `bitarray` or `numpy`.
- Uses 1-byte counters (`bytearray(m)`) in `CountingBloomFilter` instead of bit-packed 4-bit nibbles, trading 2x space for much cleaner, bug-free interview code.

### Data Structures, Invariants & Complexity

- **Backing structures:** `bytearray((m + 7) // 8)` for `BloomFilter`; `bytearray(m)` for `CountingBloomFilter`.
- **Key invariants:**
  - `m > 0`, `k > 0`; `h2` is forced non-zero (`h2 or 1`) so double hashing does not collapse all `k` probes onto a single bit `h1 % m`.
  - Zero false negatives on `BloomFilter` (bits only transition `0 -> 1`).
  - `union(other)` checks `(self._m, self._k) == (other._m, other._k)` and creates a brand-new `BloomFilter` via byte-wise OR.
  - `CountingBloomFilter.remove(item)` verifies ALL `k` counters are `> 0` before decrementing ANY counter, preventing counter underflow.
- **Complexity:** O(k) time for `add`, `contains`, and `remove`; O(m / 8) for `union`; O(m / 8) bytes space for `BloomFilter` (~1.2 bytes per item at 1% FPR).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import hashlib
import math
from collections.abc import Iterator


def _sizing(items_expected: int, fpr: float) -> tuple[int, int]:
    if items_expected <= 0 or not (0.0 < fpr < 1.0):
        raise ValueError("invalid items_expected or false_positive_rate")
    m = max(1, math.ceil(-items_expected * math.log(fpr) / (math.log(2) ** 2)))
    k = max(1, round((m / items_expected) * math.log(2)))
    return m, k


def _positions(item: str | bytes, m: int, k: int) -> Iterator[int]:
    data = item.encode("utf-8") if isinstance(item, str) else item
    digest = hashlib.blake2b(data, digest_size=16).digest()
    h1 = int.from_bytes(digest[:8], "big")
    h2 = int.from_bytes(digest[8:], "big") or 1
    for i in range(k):
        yield (h1 + i * h2) % m


class BloomFilter:
    def __init__(self, bit_count: int, hash_count: int) -> None:
        if bit_count <= 0 or hash_count <= 0:
            raise ValueError("bit_count and hash_count must be positive")
        self._m, self._k = bit_count, hash_count
        self._bits = bytearray((bit_count + 7) // 8)

    @classmethod
    def from_error_rate(cls, items_expected: int, false_positive_rate: float) -> BloomFilter:
        return cls(*_sizing(items_expected, false_positive_rate))

    def add(self, item: str | bytes) -> None:
        for pos in _positions(item, self._m, self._k):
            self._bits[pos >> 3] |= 1 << (pos & 7)

    def contains(self, item: str | bytes) -> bool:
        return all(self._bits[pos >> 3] & (1 << (pos & 7)) for pos in _positions(item, self._m, self._k))

    __contains__ = contains

    def union(self, other: BloomFilter) -> BloomFilter:
        if self._m != other._m or self._k != other._k:
            raise ValueError("incompatible bloom filters")
        merged = BloomFilter(self._m, self._k)
        merged._bits = bytearray(a | b for a, b in zip(self._bits, other._bits))
        return merged


class CountingBloomFilter:
    def __init__(self, bucket_count: int, hash_count: int) -> None:
        if bucket_count <= 0 or hash_count <= 0:
            raise ValueError("bucket_count and hash_count must be positive")
        self._m, self._k = bucket_count, hash_count
        self._counts = bytearray(bucket_count)

    def add(self, item: str | bytes) -> None:
        for pos in _positions(item, self._m, self._k):
            if self._counts[pos] < 255:
                self._counts[pos] += 1

    def contains(self, item: str | bytes) -> bool:
        return all(self._counts[pos] > 0 for pos in _positions(item, self._m, self._k))

    def remove(self, item: str | bytes) -> bool:
        idxs = list(_positions(item, self._m, self._k))
        if not all(self._counts[pos] > 0 for pos in idxs):
            return False
        for pos in idxs:
            self._counts[pos] -= 1
        return True
```

### Must-Pass Verification & Edge-Case Tests

- **1. Zero false negatives and empirical FPR check:** Build `from_error_rate(2000, 0.01)`, insert 2,000 keys, assert 100% of inserted keys return `True`, and test 10,000 unseen keys verifying empirical FPR is near 1% (e.g., `< 2.5%`).
- **2. Empty filter and invalid sizing:** Assert empty filter returns `False` for any key; assert `items_expected <= 0`, `fpr <= 0.0`, `fpr >= 1.0`, or non-positive `(m, k)` raise `ValueError`.
- **3. Non-mutating `union` and incompatibility error:** Add `"a"` to `f1` and `"b"` to `f2`; assert `u = f1.union(f2)` contains both while `f1` still lacks `"b"` and `f2` still lacks `"a"`; assert union of differently sized filters raises `ValueError`.
- **4. `CountingBloomFilter` multiset add/remove without underflow:** Add `"x"` twice and `"y"` once; remove `"x"` once (`"x"` still present), remove `"x"` again (`"x"` gone, `"y"` still present), and remove `"missing"` (`False`, no negative counters).
- **5. Packed memory sanity:** Verify `len(BloomFilter.from_error_rate(10_000, 0.01)._bits) < 15_000` bytes (~12 KB rather than hundreds of KB).
