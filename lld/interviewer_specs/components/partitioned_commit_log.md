# Append-Only Partitioned Commit Log - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** In-memory Kafka-style partitioned append-only log for a topic (or multiple topics) supporting append with monotonic per-partition offsets, deterministic partition routing by optional key (or explicit partition ID), sequential batch reads from an offset up to `max_records`, consumer-group offset commits and lookups per `(group_id, partition)`, and retention truncation by max record count or record age using an injectable monotonic integer-ms clock.
- **Out of scope:** Disk-backed segmented log files and sparse offset indexes (held as a wrench), automatic consumer-group partition rebalancing across live workers (held as a wrench), replication across brokers, and network protocols.

## Opening Prompt (Given Upfront)

Design an in-memory, append-only partitioned commit log similar to Apache Kafka. Producers should be able to append records to a partitioned log and receive monotonic offsets, while independent consumer groups read batches starting from any offset and commit their own progress without deleting messages for other readers. The log should also support truncating old records based on retention limits.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A log manages one topic with `num_partitions` partitions numbered `0 .. num_partitions - 1` (or multiple named topics if the candidate prefers a broker wrapper; single-topic `PartitionedCommitLog` is enough for 45 min).
  - Each appended `Record` stores `offset` (monotonic 0-based int per partition), `timestamp_ms` (from injectable clock), optional `key` (string/bytes or `None`), and `value` (arbitrary payload).
  - Consumer groups are identified by a string `group_id`. Each consumer group tracks its committed offset independently per partition.
- **Core Business Rules & Limits**
  - Append semantics: every append to partition `p` assigns the next strictly increasing offset (`0, 1, 2, ...`) and never reuses offsets even after older records are truncated.
  - Partition routing: if the caller passes an explicit `partition`, validate it; if `partition is None` and `key` is provided, deterministically map `key` to a partition so all records with the same key land in the same partition in order; if both are `None`, distribute across partitions (for example, round-robin).
  - Read semantics: `read(partition, start_offset, max_records)` returns up to `max_records` records in ascending offset order starting from `start_offset`. Reading never deletes or mutates the log.
  - Retention truncation: `enforce_retention()` (or automatic cleanup on append/explicit call) drops only a contiguous prefix of oldest records per partition that exceed `retention_max_records` (count limit) or `retention_max_age_ms` (age limit). Log offsets of remaining records never shift; the partition's `base_offset` advances to the earliest retained offset (or `next_offset` if all records were dropped).
  - Consumer-group commits: `commit_offset(group_id, partition, offset)` stores the next offset to consume for `(group_id, partition)` (standard Kafka convention; uncommitted pairs return `None`).
- **Exact Boundaries & Edge Cases**
  - Constructor validates `num_partitions > 0` and any configured retention limits (`> 0`), raising `ValueError` otherwise.
  - Invalid `partition` (`< 0` or `>= num_partitions`) or `max_records <= 0` or negative `start_offset` raises `ValueError`.
  - Reading an offset beyond the log end (`start_offset >= next_offset`) returns an empty list `[]`.
  - Reading a truncated offset (`start_offset < base_offset`): raise a dedicated `OffsetOutOfRangeError` so consumers explicitly detect data truncation.
  - Retention age boundary: a record written at `timestamp_ms` is eligible for truncation when `clock() - timestamp_ms >= retention_max_age_ms`.
  - Committing an offset for a brand-new `group_id` creates the group state; committing an offset `< 0` or `> next_offset` raises `ValueError` (committing an older offset in `[0, next_offset]` for rewind is allowed).
  - Key-to-partition routing must be deterministic across process restarts (do not rely on process-salted hashing).
- **API, Return Values & Error Contracts**
  - `PartitionedCommitLog(num_partitions, retention_max_records=None, retention_max_age_ms=None, clock=None)`
  - `append(value, key=None, partition=None) -> tuple[int, int]` (returns `(partition, offset)` or `Record`)
  - `read(partition, start_offset, max_records) -> list[Record]`
  - `commit_offset(group_id, partition, offset) -> None` and `get_committed_offset(group_id, partition) -> int | None`
  - `get_offsets(partition) -> tuple[int, int]` (returns `(base_offset, next_offset)`)
  - `enforce_retention() -> int` (count of evicted records across partitions)
- **Time, Persistence & Concurrency Scope**
  - Injectable monotonic integer-ms clock (`clock: Callable[[], int] | None = None`, defaulting to monotonic ms) timestamps every appended record and governs age-based retention.
  - Purely in-memory in the baseline; single-threaded baseline is fine, with per-partition locking probed if time permits.
- **Scale & Non-Functional Targets**
  - `append` should be O(1) amortized time; `read(partition, start_offset, max_records)` should locate `start_offset` in O(1) time (not scanning from offset 0) and return `k` records in O(k) time.
  - Expect millions of logical offsets over a long-running partition while retaining only the latest few thousand records in memory.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Offset-to-record indexing after prefix truncation: translating logical `offset` via `offset - base_offset` into a sequential container vs. an offset map, and how each handles memory overhead and O(1) slicing.
- Retention execution timing: eager truncation on every `append` vs. explicit `enforce_retention()` sweeps vs. lazy checks on `read` (and whether age-expired records can still be read before compaction runs).
- Consumer offset semantics: storing `last_processed_offset` vs. `next_offset_to_read`, and what happens when a consumer group's committed offset falls behind `base_offset` after retention truncation.
- Concurrency granularity: per-partition locks so producers and consumers on different partitions never contend.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Disk-Backed Segmented Log with Sparse Index):** Move storage from memory to append-only segment files on disk that roll over every `segment_max_bytes` bytes. Ask how to support fast random-offset `read` without loading every offset into RAM and how retention drops entire expired segments in O(1) file unlinks.
- **Wrench 2 (Consumer Group Partition Rebalancing):** Multiple consumer instances join and leave a `group_id` dynamically (`join_group`, `leave_group`). Ask how to assign partitions evenly across active members of a group so each partition is owned by at most one member per group, and how to prevent a stale member from committing offsets after a rebalance.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** After you truncate the first 1,000 records from partition 0, what index does logical offset `1005` sit at, and what happens if a slow consumer still asks to read from offset `500`?
- **Level 2 (Constraint/Property):** Because offsets within a partition are strictly contiguous integers starting at `base_offset`, any retained offset's position is determined directly by `offset - base_offset` with no search needed.
- **Level 3 (Conceptual Pivot):** Decouple each partition's log (`base_offset`, `next_offset`, retained records) from the consumer-group offset table so multiple groups read at different speeds and retention simply pops expired records from the head while incrementing `base_offset`.
- **Level 4 (Direct Rescue):** Represent each partition with a double-ended buffer of `Record`s plus `base_offset = 0` and `next_offset = 0`. On `append`, assign `offset = next_offset`, increment `next_offset`, append `Record(offset, now, key, value)`, and enforce retention by popping from the left while `len(buf) > max_records` or `now - buf[0].timestamp_ms >= max_age_ms`, incrementing `base_offset` on each pop. On `read(p, start_offset, max_records)`, raise `OffsetOutOfRangeError` if `start_offset < base_offset`, return `[]` if `start_offset >= next_offset`, and slice starting at `idx = start_offset - base_offset`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Single topic vs. multi-topic broker:** "Should we scope the baseline to a single-topic `PartitionedCommitLog` with `num_partitions` partitions, since multiple topics are a thin map wrapper?" (Default assumption: yes, single topic.)
- **2. Partition routing rules:** "When `partition` is omitted, should a non-`None` key route deterministically across restarts and a `None` key distribute round-robin?" (Default assumption: yes, stable hash on key, round-robin on `None`.)
- **3. Out-of-range read behavior:** "What happens when `read` asks for an offset `< base_offset` (truncated) vs. `>= next_offset` (past log end)?" (Default assumption: raise `OffsetOutOfRangeError` for `< base_offset`; return `[]` for `>= next_offset`.)
- **4. Consumer offset convention:** "Does `commit_offset` store the next offset to read (`[0, next_offset]`), independent of retention truncation?" (Default assumption: yes, next offset to read; multiple groups track offsets independently.)
- **5. Retention timing:** "Should retention drop only a contiguous head prefix when `enforce_retention()` runs (and on `append`), advancing `base_offset` without renumbering surviving records?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
OffsetOutOfRangeError (Exception)

Record (dataclass, frozen)
  +-- offset: int
  +-- timestamp_ms: int
  +-- key: str | None
  +-- value: Any

_Partition
  +-- records: deque[Record]
  +-- base_offset: int
  +-- next_offset: int

PartitionedCommitLog
  +-- _partitions: list[_Partition]
  +-- _committed: dict[tuple[str, int], int]
  +-- _rr_cursor: int
  +-- _retention_max_records: int | None
  +-- _retention_max_age_ms: int | None
  +-- _clock: Callable[[], int]
  +-- append(value, key=None, partition=None) -> tuple[int, int]
  +-- read(partition, start_offset, max_records) -> list[Record]
  +-- commit_offset(group_id, partition, offset) -> None
  +-- get_committed_offset(group_id, partition) -> int | None
  +-- get_offsets(partition) -> tuple[int, int]
  +-- enforce_retention() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses an in-memory `deque[Record]` per partition with direct `offset - base_offset` indexing instead of disk segment files, sparse `.index` files, and mmap wrappers (which belong in Wrench 1).
- Stores consumer offsets in a flat `dict[tuple[str, int], int]` instead of an internal `__consumer_offsets` compacted topic.
- Uses `hashlib.blake2b` for stable cross-process key routing without external hash dependencies.

### Data Structures, Invariants & Complexity

- **Backing structures:** `list[_Partition]` where each `_Partition` holds a `collections.deque[Record]` plus `base_offset` and `next_offset`; `dict[tuple[str, int], int]` for consumer group commits.
- **Key invariants:**
  - `len(p.records) == p.next_offset - p.base_offset` always holds.
  - For every valid index `i` in `p.records`, `p.records[i].offset == p.base_offset + i` (contiguous monotonic offsets).
  - Retention only pops from the left of `p.records`, incrementing `p.base_offset` by 1 per pop; `p.next_offset` is strictly monotonic and never decreases.
- **Complexity:** O(1) amortized `append` and `commit_offset`; O(k) for `read` returning k records (O(1) offset lookup via `deque` index `start_offset - base_offset`, noting Python `deque` indexing is O(min(idx, n-idx)) - if random middle reads dominate at large `n`, use a chunked ring buffer or `list` with periodic compaction); O(evicted) amortized for `enforce_retention`.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import hashlib
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class OffsetOutOfRangeError(Exception):
    pass


@dataclass(frozen=True)
class Record:
    offset: int
    timestamp_ms: int
    key: str | None
    value: Any


class _Partition:
    def __init__(self) -> None:
        self.records: deque[Record] = deque()
        self.base_offset = 0
        self.next_offset = 0


class PartitionedCommitLog:
    def __init__(
        self,
        num_partitions: int,
        retention_max_records: int | None = None,
        retention_max_age_ms: int | None = None,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if num_partitions <= 0:
            raise ValueError("num_partitions must be positive")
        if retention_max_records is not None and retention_max_records <= 0:
            raise ValueError("retention_max_records must be positive")
        if retention_max_age_ms is not None and retention_max_age_ms <= 0:
            raise ValueError("retention_max_age_ms must be positive")
        self._partitions = [_Partition() for _ in range(num_partitions)]
        self._max_records = retention_max_records
        self._max_age_ms = retention_max_age_ms
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._committed: dict[tuple[str, int], int] = {}
        self._rr = 0

    def _validate_partition(self, partition: int) -> _Partition:
        if not (0 <= partition < len(self._partitions)):
            raise ValueError("invalid partition")
        return self._partitions[partition]

    def _trim_partition(self, part: _Partition, now: int) -> int:
        dropped = 0
        while part.records and (
            (self._max_records is not None and len(part.records) > self._max_records)
            or (self._max_age_ms is not None and now - part.records[0].timestamp_ms >= self._max_age_ms)
        ):
            part.records.popleft()
            part.base_offset += 1
            dropped += 1
        return dropped

    def append(self, value: Any, key: str | None = None, partition: int | None = None) -> tuple[int, int]:
        if partition is None:
            if key is not None:
                digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest()
                partition = int.from_bytes(digest, "big") % len(self._partitions)
            else:
                partition = self._rr % len(self._partitions)
                self._rr += 1
        part = self._validate_partition(partition)
        now = self._clock()
        offset = part.next_offset
        part.records.append(Record(offset, now, key, value))
        part.next_offset += 1
        self._trim_partition(part, now)
        return partition, offset

    def read(self, partition: int, start_offset: int, max_records: int) -> list[Record]:
        if start_offset < 0 or max_records <= 0:
            raise ValueError("invalid read arguments")
        part = self._validate_partition(partition)
        if start_offset < part.base_offset:
            raise OffsetOutOfRangeError(f"offset {start_offset} < base_offset {part.base_offset}")
        if start_offset >= part.next_offset:
            return []
        start_idx = start_offset - part.base_offset
        end_idx = min(len(part.records), start_idx + max_records)
        return [part.records[i] for i in range(start_idx, end_idx)]

    def commit_offset(self, group_id: str, partition: int, offset: int) -> None:
        part = self._validate_partition(partition)
        if not group_id or offset < 0 or offset > part.next_offset:
            raise ValueError("invalid commit arguments")
        self._committed[(group_id, partition)] = offset

    def get_committed_offset(self, group_id: str, partition: int) -> int | None:
        self._validate_partition(partition)
        return self._committed.get((group_id, partition))

    def get_offsets(self, partition: int) -> tuple[int, int]:
        part = self._validate_partition(partition)
        return part.base_offset, part.next_offset

    def enforce_retention(self) -> int:
        now = self._clock()
        return sum(self._trim_partition(p, now) for p in self._partitions)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Deterministic key routing and per-partition monotonicity:** Append 10 records with key `"order-42"`; assert every record lands in the exact same partition with strictly contiguous offsets `0..9`, while keyless appends cycle round-robin across partitions.
- **2. Independent consumer groups and non-destructive reads:** Have group A read and commit offset `3` on partition 0 while group B reads from offset `0`; assert group B still reads records `0..9` and both groups keep independent committed offsets.
- **3. Count-based retention and `OffsetOutOfRangeError`:** Configure `retention_max_records=3`, append 5 records (`0..4`); assert `get_offsets(0) == (2, 5)`, `read(0, 1, 2)` raises `OffsetOutOfRangeError`, `read(0, 2, 10)` returns offsets `[2, 3, 4]`, and `read(0, 5, 10)` returns `[]`.
- **4. Age-based retention half-open boundary:** Append at `t=0` and `t=500` with `retention_max_age_ms=1000`; at `t=999` `enforce_retention()` drops 0 records; at `t=1000` it drops only offset 0 (`base_offset == 1`).
- **5. Invalid commit and read validation:** Verify negative `start_offset`, `max_records <= 0`, out-of-bounds `partition`, and `commit_offset` beyond `next_offset` all raise `ValueError`.
