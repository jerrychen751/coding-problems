# Mini LSM-Tree Storage Engine - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Single-process mini LSM-tree key-value store supporting `put(key, value)`, `get(key)`, `delete(key)` via deletion tombstones, sorted `scan(start_key, end_key)` range queries, automatic flushing of the mutable in-memory table into immutable sorted runs (either minimal local files or an in-memory immutable SSTable abstraction so a 45-min round focuses on LSM semantics rather than binary serialization boilerplate), newest-to-oldest lookup resolution, and explicit `compact()` merging immutable runs while reclaiming shadowed keys and eligible tombstones.
- **Out of scope:** Multi-level leveled compaction strategies (held as a wrench), write-ahead log (WAL) crash recovery for the mutable buffer (held as a wrench), block compression, block cache, concurrent background compaction threads, and multi-process file locking.

## Opening Prompt (Given Upfront)

Design a mini Log-Structured Merge-Tree (LSM-Tree) key-value storage engine supporting point writes, deletes, point lookups, and sorted range scans. Writes should accumulate in a bounded in-memory mutable table that flushes into immutable sorted tables once full, and the engine should support merging immutable tables through compaction so reads stay fast and obsolete data is reclaimed.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys and values are non-empty UTF-8 strings (or arbitrary strings/bytes; confirm strings for simplicity). `None` is not a valid user value and represents a missing key on `get`.
  - The engine maintains one active mutable write buffer (`memtable_max_entries` threshold) and zero or more immutable sorted tables ordered from newest to oldest.
  - Deletes do not rewrite existing immutable tables in place; instead, they record a deletion tombstone so older copies of the key in earlier immutable tables are masked.
- **Core Business Rules & Limits**
  - `put(key, value)` writes into the active mutable table. When the active mutable table reaches `memtable_max_entries` distinct keys (or entries), flush it into a new immutable sorted table and reset the mutable table to empty.
  - `delete(key)` writes a tombstone into the active mutable table (triggering a flush if the threshold is reached), even if `key` only existed in an older immutable table or did not exist at all.
  - `get(key)` resolves the newest version of `key` across the mutable table first, then immutable tables from newest to oldest. If the newest record is a tombstone (or the key is absent everywhere), return `None`.
  - `scan(start_key, end_key)` returns `(key, value)` pairs in ascending lexicographical key order across the mutable table and all immutable tables, keeping only the newest version of each key and omitting any key whose newest version is a tombstone.
  - `compact()` merges all existing immutable sorted tables (or a specified set of runs) into a single new immutable sorted table containing only the latest entry per key. During a full compaction of all immutable tables (when no older tables remain beneath the compacted output), tombstones can be safely dropped; if older uncompacted tables still exist beneath the output, tombstones must be preserved so deleted keys do not reappear.
- **Exact Boundaries & Edge Cases**
  - Constructor validates `memtable_max_entries > 0`, raising `ValueError` otherwise.
  - Range scan bounds: half-open `[start_key, end_key)` (`start_key <= key < end_key`), returning `[]` if `start_key >= end_key`.
  - Reject empty-string keys or `None` keys/values with `ValueError`.
  - Re-inserting a previously deleted key writes a fresh live value in the newer table, superseding older tombstones.
  - Deleting a key that was never inserted is a valid no-op externally (`get` still returns `None`).
  - Updating an existing key already present in the active mutable table overwrites it in place and should not prematurely inflate the distinct-key count toward `memtable_max_entries`.
  - Calling `compact()` when there are fewer than 2 immutable tables (or 0 tables) is a safe no-op (or drops tombstones if 1 bottommost table contains only obsolete tombstones).
- **API, Return Values & Error Contracts**
  - `MiniLSMStore(memtable_max_entries, data_dir=None)` (disk directory optional if candidate uses local SSTable files; in-memory immutable SSTable objects are fine when agreed during scoping).
  - `put(key: str, value: str) -> None`
  - `get(key: str) -> str | None`
  - `delete(key: str) -> None`
  - `scan(start_key: str, end_key: str) -> list[tuple[str, str]]`
  - `flush() -> None` and `compact() -> None`
  - Raise `ValueError` on invalid configuration or invalid key/value types (for example, `None` key or `None` value).
- **Time, Persistence & Concurrency Scope**
  - Single-threaded synchronous execution in the baseline.
  - No clock dependency; recency is determined strictly by table generation/sequence order (mutable table > newest immutable table > ... > oldest immutable table).
  - Persistence: local disk SSTable files (e.g., line-delimited JSON or length-prefixed records in a temp directory) or an in-memory immutable SSTable representation are both acceptable if scoped explicitly; clarify which one fits the remaining time budget.
- **Scale & Non-Functional Targets**
  - Point lookups should avoid linear scans over every entry in an immutable table (target sub-linear lookup per immutable table, e.g., O(log M) per table of size M).
  - Compaction should merge K sorted tables of total size N in O(N log K) time (or O(N) for two runs) without re-sorting from scratch.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Mutable table representation: keeping entries sorted on every write (balanced tree or skip list) vs. hashing for O(1) writes and sorting only on flush (and how that affects `scan` performance).
- Immutable table lookup acceleration: full binary search on an in-memory sorted list vs. sparse offset index + per-table probabilistic membership filter to skip tables that definitely lack a key.
- File-backed SSTables vs. in-memory immutable run objects for the 45-minute scope, and how to make file replacement during compaction atomic.
- Tombstone retention during partial vs. full compaction: why dropping a tombstone too early resurrects deleted keys from older tables.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (WAL for Mutable Table Durability):** A process crash loses everything currently sitting in the active mutable table before flush. Add a write-ahead log paired with the mutable table: ask when records are appended to the WAL, how state recovers on startup, and when it is safe to truncate or rotate the WAL after a flush.
- **Wrench 2 (Leveled vs. Size-Tiered Compaction + Read Amplification):** After thousands of flushes, point lookups for missing keys now check 50 immutable tables. Ask how to avoid scanning every table on missing keys (key-range bounds, membership filters) and how to organize compaction (size-tiered vs. leveled non-overlapping key ranges) to bound read and space amplification.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose `"k1"` was written to immutable table 0 as `"v1"`, deleted later in immutable table 1, and then you compact only tables 1 and 2 while leaving table 0 untouched. What happens if compaction drops the tombstone?
- **Level 2 (Constraint/Property):** Because immutable tables are already sorted by key and ordered by recency, merging them requires only walking their keys in lockstep while always preferring the record from the newest table.
- **Level 3 (Conceptual Pivot):** Model every stored entry as `(key, value_or_tombstone)` with a table generation order; enforce tombstone preservation unless the compaction reaches the oldest (bottommost) level where no older copy of any key can exist.
- **Level 4 (Direct Rescue):** Keep an active mutable map flushed to a sorted list of immutable `SSTable` objects (newest at index 0, each storing sorted `(key, value | TOMBSTONE)` entries plus min/max key bounds). For `get`, check the mutable table then each `SSTable` from newest to oldest via binary search, returning `None` on first `TOMBSTONE`. For `scan` and `compact`, run a K-way merge over sorted iterators ordered by `(key, table_age)` keeping only the youngest entry per key, and omit `TOMBSTONE` entries from `scan` output and from full bottommost compaction output.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. File-backed SSTables vs. in-memory immutable runs:** "For a 45-minute scope, should immutable tables be in-memory sorted SSTable objects or serialized files on disk?" (Default assumption: in-memory immutable `SSTable` objects in baseline, with clean serialization seam for disk.)
- **2. Tombstone semantics and compaction drop rule:** "When `delete(key)` runs, must we write a tombstone even if the key is only in an older table, and can `compact()` drop tombstones only when compacting down to the oldest (bottommost) table?" (Default assumption: yes, full compaction drops tombstones; partial compaction preserves them.)
- **3. MemTable flush trigger:** "Does `memtable_max_entries` count distinct keys in the active MemTable (so overwriting an existing MemTable key does not double-count)?" (Default assumption: yes, distinct keys including tombstones.)
- **4. Range scan boundary convention:** "Should `scan(start_key, end_key)` use half-open `[start_key, end_key)` semantics and omit deleted keys?" (Default assumption: yes.)
- **5. Scope cuts (WAL, Bloom filters, multi-level compaction):** "Are WAL durability, per-table Bloom filters, and leveled background compaction out of scope for the baseline?" (Default assumption: yes, held as follow-up extensions.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
_TOMBSTONE (unique sentinel object)

SSTable (immutable sorted run)
  +-- keys: tuple[str, ...]        (sorted ascending)
  +-- values: tuple[object, ...]   (str or _TOMBSTONE, aligned with keys)
  +-- min_key / max_key: str
  +-- get(key) -> tuple[bool, object]
  +-- iter_range(start_key, end_key) -> Iterator[tuple[str, object]]

MiniLSMStore
  +-- _memtable_max: int
  +-- _memtable: dict[str, object]
  +-- _sstables: list[SSTable]     (index 0 = newest, -1 = oldest)
  +-- put(key, value) -> None
  +-- get(key) -> str | None
  +-- delete(key) -> None
  +-- scan(start_key, end_key) -> list[tuple[str, str]]
  +-- flush() -> None
  +-- compact(drop_tombstones=True) -> None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses a Python `dict` for the active MemTable and sorts once on `flush()` instead of hand-coding a skip list or red-black tree, giving O(1) writes and clean O(M log M) flushes.
- Models immutable `SSTable` runs in memory with parallel sorted `keys`/`values` tuples and `bisect_left` binary search instead of writing binary block framing, CRC checksums, and file descriptors in a 45-minute slot.
- Reuses one K-way `heapq.merge` helper for both `scan()` and `compact()`, eliminating duplicate merge logic.

### Data Structures, Invariants & Complexity

- **Backing structures:** Mutable `dict[str, object]` MemTable; `list[SSTable]` ordered newest-first (`_sstables[0]` is newest); each `SSTable` stores parallel sorted `keys` and `values` tuples with `min_key`/`max_key` fast-reject bounds.
- **Key invariants:**
  - Every `SSTable` is strictly immutable and sorted with unique keys.
  - Lookup priority is strictly `_memtable` > `_sstables[0]` > ... > `_sstables[-1]`; the first hit (live value or `_TOMBSTONE`) shadows all older tables.
  - `len(_memtable) < _memtable_max` after every `put`/`delete` once automatic flush runs.
  - `compact()` drops `_TOMBSTONE` entries ONLY when merging down to the bottommost table (`drop_tombstones=True` on full compaction).
- **Complexity:** O(1) `put`/`delete` (amortized O(log M) with flush); O(K log M) worst-case `get` across K immutable tables of size M (skipping tables outside `[min_key, max_key]`); O(N log K) for full `compact()` over N total entries across K tables.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import bisect
import heapq
from collections.abc import Iterator

_TOMBSTONE = object()


class SSTable:
    def __init__(self, items: list[tuple[str, object]]) -> None:
        self.keys = tuple(k for k, _ in items)
        self.values = tuple(v for _, v in items)
        self.min_key = self.keys[0]
        self.max_key = self.keys[-1]

    def get(self, key: str) -> tuple[bool, object]:
        if key < self.min_key or key > self.max_key:
            return False, None
        idx = bisect.bisect_left(self.keys, key)
        if idx < len(self.keys) and self.keys[idx] == key:
            return True, self.values[idx]
        return False, None

    def iter_range(self, start: str | None = None, end: str | None = None) -> Iterator[tuple[str, object]]:
        i = 0 if start is None else bisect.bisect_left(self.keys, start)
        while i < len(self.keys) and (end is None or self.keys[i] < end):
            yield self.keys[i], self.values[i]
            i += 1


class MiniLSMStore:
    def __init__(self, memtable_max_entries: int) -> None:
        if memtable_max_entries <= 0:
            raise ValueError("memtable_max_entries must be positive")
        self._max_entries = memtable_max_entries
        self._mem: dict[str, object] = {}
        self._sstables: list[SSTable] = []

    def put(self, key: str, value: str) -> None:
        if not key or value is None:
            raise ValueError("key and value must be valid")
        self._mem[key] = value
        if len(self._mem) >= self._max_entries:
            self.flush()

    def delete(self, key: str) -> None:
        if not key:
            raise ValueError("key must be non-empty")
        self._mem[key] = _TOMBSTONE
        if len(self._mem) >= self._max_entries:
            self.flush()

    def get(self, key: str) -> str | None:
        if key in self._mem:
            val = self._mem[key]
            return None if val is _TOMBSTONE else str(val)
        for tbl in self._sstables:
            found, val = tbl.get(key)
            if found:
                return None if val is _TOMBSTONE else str(val)
        return None

    def flush(self) -> None:
        if not self._mem:
            return
        self._sstables.insert(0, SSTable(sorted(self._mem.items())))
        self._mem.clear()

    def _merge(self, sources: list[Iterator[tuple[str, object]]]) -> Iterator[tuple[str, object]]:
        # Tuple (key, age, value): lower age is newer so newest version wins per key
        tagged = (((k, age, v) for k, v in src) for age, src in enumerate(sources))
        last_key: str | None = None
        for k, _, v in heapq.merge(*tagged, key=lambda x: (x[0], x[1])):
            if k != last_key:
                last_key = k
                yield k, v

    def scan(self, start_key: str, end_key: str) -> list[tuple[str, str]]:
        if start_key >= end_key:
            return []
        mem_iter = iter(sorted((k, v) for k, v in self._mem.items() if start_key <= k < end_key))
        sources = [mem_iter] + [t.iter_range(start_key, end_key) for t in self._sstables]
        return [(k, str(v)) for k, v in self._merge(sources) if v is not _TOMBSTONE]

    def compact(self) -> None:
        if not self._sstables:
            return
        merged = [(k, v) for k, v in self._merge([t.iter_range() for t in self._sstables]) if v is not _TOMBSTONE]
        self._sstables = [SSTable(merged)] if merged else []
```

### Must-Pass Verification & Edge-Case Tests

- **1. Newest-version shadowing across MemTable and SSTables:** Set `memtable_max_entries=2`, write `a=1, b=1` (flushes), overwrite `a=2, c=1` (flushes), overwrite `a=3` in MemTable; assert `get("a") == "3"`, and after `flush()` + `compact()`, assert only 1 SSTable remains with `a=3, b=1, c=1`.
- **2. Tombstone masking and re-insertion:** Flush `a=1`, flush `delete("a")`, assert `get("a") is None` and `"a"` is omitted from `scan("a", "z")`; then `put("a", "9")` and assert `get("a") == "9"`.
- **3. Compaction drops shadowed keys and bottommost tombstones:** Flush `a=1, b=1`, flush `delete("a"), c=1`, run `compact()`; assert `a` is absent from the compacted SSTable and `get("a") is None`, `get("b") == "1"`, `get("c") == "1"`.
- **4. Half-open range scan across multiple runs:** Insert keys `"a"`, `"b"`, `"c"`, `"d"` across MemTable and multiple SSTables with an overwrite on `"b"` and delete on `"c"`; assert `scan("a", "d") == [("a", ...), ("b", new_val)]` (excludes `"c"` and `"d"`).
- **5. In-place MemTable overwrite does not prematurely flush:** With `memtable_max_entries=3`, call `put("k", "1")` then `put("k", "2")` then `put("k", "3")`; assert 0 SSTables have been flushed yet.
