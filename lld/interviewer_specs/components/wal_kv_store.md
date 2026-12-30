# Crash-Recoverable Key-Value Store with Write-Ahead Log (WAL) - Interviewer Spec

- **Source:** lld/components/todo_wal_kv_store.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Durable file-backed key-value store persisting every mutation to an append-only WAL, replaying on reopen to rebuild in-memory state.
  - Crash recovery tolerating a truncated or malformed trailing record by ignoring the torn tail and truncating the WAL back to the last valid record offset.
  - Atomic log compaction dropping superseded writes and tombstones, plus clean resource lifecycle (`close` and context manager).
  - Operations: `get`, `set`, `delete`, `compact`, `close`, `__enter__`/`__exit__`, and `__len__`.
- **Out of scope:**
  - Per-frame CRC32 checksums for mid-file bit-rot, group-commit batching across concurrent writers, and binary snapshot checkpoints with WAL segment rotation (save for follow-up wrenches).
  - Multi-process file locking, transactions, or range queries.

## Opening Prompt (Given Upfront)

Design and implement a durable key-value store backed by a single append-only Write-Ahead Log (WAL) file. Every write and delete should persist to disk before updating memory, reopening the file should rebuild the exact state even if a previous process crashed halfway through writing the last record, and callers should be able to compact the log to reclaim space from overwrites and deletions. Clarify data types, crash-recovery behavior, compaction safety, and lifecycle expectations before designing your storage format and API.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys and values are arbitrary UTF-8 strings (`str`), including empty strings (`""`), newlines (`\n`), tabs (`\t`), quotes (`"`), and backslashes (`\`).
  - `wal_path` is a `pathlib.Path` pointing to the WAL file.
  - Empty string `""` is a valid stored value and is distinct from `None` (absent key).
- **Core Business Rules & Limits**
  - `WALKeyValueStore(wal_path)`: creates missing parent directories if needed, opens or creates `wal_path`, and replays all valid complete records in order to rebuild the in-memory state.
  - Crash recovery on open: if the final record in `wal_path` is truncated or malformed (simulating a mid-write crash), ignore that incomplete trailing record and truncate `wal_path` back to the exact byte offset of the end of the last valid record so all earlier mutations recover intact and subsequent appends persist cleanly.
  - `set(key, value)`: durably appends a write record to `wal_path` (flushed to disk) and updates the in-memory store.
  - `delete(key)`: if `key` exists, durably appends a delete record to `wal_path`, removes `key` from memory, and returns `True`. If `key` does not exist, returns `False` WITHOUT appending a redundant record.
  - `compact()`: rewrites the WAL to contain only the minimal set of currently live key-value pairs (dropping superseded writes and deletion records), replacing `wal_path` atomically so a crash mid-compaction never destroys the old WAL. Subsequent `set`/`delete` calls must continue appending cleanly to the newly compacted file.
  - `close()`: closes any open file handles and is idempotent (safe to call multiple times).
  - Supports Python's context manager protocol (`__enter__` returning `self`, `__exit__` calling `close()`).
  - `__len__()`: returns the number of currently live keys.
- **Exact Boundaries & Edge Cases**
  - Arbitrary special characters (`\n`, `\t`, `"`, `\`, unicode) in both keys and values must round-trip identically across reopen without breaking record framing.
  - Storing `""` as a value must return `""` (not `None`) after reopen, and count toward `__len__()`.
  - A torn trailing line/record (e.g., partial bytes appended without record delimiter/completion) must NOT raise an exception on reopen, must NOT corrupt earlier valid records, and must NOT corrupt the next `set()` appended after recovery (truncation back to last valid offset is critical!).
  - Calling `delete` on an absent key or deleting the same key twice returns `False` and writes nothing to the WAL.
  - Compaction after hundreds of overwrites and deleted ephemeral keys must visibly shrink the WAL file to just the live entries and preserve all live entries plus subsequent post-compaction writes across reopen.
  - Empty or brand-new `wal_path` opens cleanly with `len(store) == 0`.
- **API, Return Values & Error Contracts**
  - `WALKeyValueStore(wal_path: Path)`: creates parent dirs if needed, recovers/replays existing WAL.
  - `get(key: str) -> str | None`: returns stored string or `None`.
  - `set(key: str, value: str) -> None`.
  - `delete(key: str) -> bool`: returns `True` if deleted, `False` if absent.
  - `compact() -> None`: atomically compacts WAL and keeps store writable.
  - `close() -> None`: idempotent handle close.
  - `__enter__() -> WALKeyValueStore` and `__exit__(...) -> None`.
  - `__len__() -> int`: count of live keys.
- **Time, Persistence & Concurrency Scope**
  - Disk-backed persistence via `wal_path`; no clock needed.
  - Single-process, single-threaded baseline; concurrent writers and group commit are follow-ups.
- **Scale & Non-Functional Targets**
  - `get`, `set`, and `delete` should be O(1) in-memory plus a single sequential append on write/delete.
  - `compact` and startup recovery are O(log size) / O(live keys).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **WAL on-disk framing format:** If asked whether to use newline-delimited JSON (JSONL) vs. length-prefixed binary records, bounce back: ask how each handles embedded newlines/quotes, detects a truncated tail record, and determines the exact valid byte offset to truncate back to.
- **Durability level (`flush` vs. `os.fsync`):** Ask what the difference is between Python's userspace `file.flush()` and `os.fsync(fd)` (plus directory fsync after atomic rename), and what latency vs. power-loss durability tradeoff each makes.
- **Atomic compaction strategy:** Ask how they ensure a crash halfway through `compact()` never leaves a half-written `wal_path` (writing to a sibling temp file in the same directory, flushing/fsyncing, closing the old handle, `os.replace(tmp, wal_path)`, and reopening the append handle).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Silent mid-file corruption vs. torn tail):** "Your parser currently discards a malformed trailing record. What if a cosmic ray flips a byte in the middle of the WAL file? How do you add a per-frame CRC32 checksum so you can distinguish a torn trailing write (safe to truncate) from mid-file corruption (must raise an error instead of silently dropping half the database)?"
- **Wrench 2 (High-throughput fsync bottleneck & snapshots):** "Calling `os.fsync()` on every `set()` caps throughput at ~100 writes/sec on SSDs, and recovery slows down as the WAL grows to gigabytes. How would you introduce group-commit batching for concurrent writers and combine periodic binary snapshots with WAL segment rotation?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Suppose a crash leaves `{"op": "set", "key": "k3", "val` at the end of the file without a trailing newline. If you ignore it on read but do NOT truncate the file before appending the next record, what happens when you reopen the store again?"
- **Level 2 (Constraint/Property):** "Your record framing must safely escape or length-prefix arbitrary UTF-8 strings containing newlines and quotes, track the exact byte offset after each complete valid record during replay, and atomically swap a sibling temp file on `compact()`."
- **Level 3 (Conceptual Pivot):** "Use JSONL records terminated by `\\n` (since JSON escapes newlines/quotes/backslashes cleanly), replay line-by-line in binary mode tracking `valid_offset` only when a line ends with `b'\\n'` and parses validly, truncate the file to `valid_offset`, and for `compact()` write live entries to a temp file in the same directory before `os.replace()` and reopening the append handle."
- **Level 4 (Direct Rescue):** "Open/read `wal_path` in `'rb'` mode tracking `valid_offset = 0`; for each raw line, stop if it does not end with `b'\\n'` or `json.loads` fails/lacks valid `op`, otherwise apply `set`/`del` to `self._data` and advance `valid_offset += len(raw_line)`. Truncate `wal_path` to `valid_offset`, then open in `'ab'` mode for appends (`flush()` + `os.fsync()`). In `compact()`, write all live `set` records to `wal_path.with_suffix('.wal.tmp')`, flush+fsync+close both handles, call `os.replace(tmp_path, wal_path)`, and reopen `wal_path` in `'ab'` mode."

## Optimal Clarifying Questions (Candidate Checklist)

- **Key/value domain and empty strings:** "Are keys and values arbitrary UTF-8 strings (including newlines, quotes, and backslashes), and is empty string `""` a valid stored value distinct from `None`?" (Default: yes.)
- **Torn-tail recovery behavior:** "If a crash left a truncated trailing record in the WAL, should reopen silently discard the incomplete tail and truncate the file back to the last valid record offset?" (Default: yes, so earlier records recover and subsequent appends do not glue onto garbage bytes.)
- **Atomic compaction guarantees:** "Should `compact()` rewrite only live keys via a temp file + atomic `os.replace()` so a mid-compaction crash never destroys the existing WAL, and keep the store writable afterward?" (Default: yes.)
- **No-op `delete` and parent directory creation:** "Should deleting a missing key return `False` without appending to the WAL, and should `__init__` create missing parent directories for `wal_path`?" (Default: yes.)
- **Durability and concurrency scope:** "Is single-process single-threaded synchronous `flush()` + `os.fsync()` expected, leaving CRC32 frames and group commit for follow-ups?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
WALKeyValueStore
  - _wal_path: Path
  - _data: dict[str, str]
  - _fh: BinaryIO | None             (open append-binary handle to _wal_path)
  --------------------------------
  + get(key) -> str | None
  + set(key, value) -> None
  + delete(key) -> bool
  + compact() -> None
  + close() -> None
  + __enter__() -> WALKeyValueStore
  + __exit__(exc_type, exc_val, exc_tb) -> None
  + __len__() -> int
  - _recover() -> None
  - _append_record(record) -> None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Newline-delimited UTF-8 JSON (`JSONL`) automatically escapes newlines, tabs, quotes, and backslashes without custom binary framing bugs, while checking `raw.endswith(b"\n")` plus `json.loads` reliably detects truncated tail writes.
- Truncating `wal_path` to `valid_offset` on recovery and using `os.replace(tmp_path, wal_path)` during `compact()` deliver real crash-safety in ~65 lines without needing an LSM-tree, segment manager, or custom WAL serializer hierarchy.
- Skip CRC32 checksums, group-commit queues, and snapshot rotation until follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_data: dict[str, str]` mirrors the exact live state on disk; `_fh` stays open in `"ab"` mode for sequential appends.
- **Invariants:** Every mutation writes and flushes+fsyncs to disk BEFORE mutating `_data` (write-ahead rule); `_wal_path` ends on a complete record boundary immediately after `_recover()`; `delete` on a missing key appends nothing; `compact()` writes a sibling temp file in the same directory so `os.replace()` is atomic on the same filesystem; `close()` is idempotent.
- **Thread safety:** Single-process, single-threaded baseline; concurrent threads would synchronize appends and compaction with a lock (or batch writes in a group-commit queue).
- **Complexity:** `get`, `set`, `delete`, `__len__` are O(1) in-memory (plus O(key + value) sequential append for writes); `_recover` is O(WAL bytes); `compact` is O(live bytes); space is O(live keys + values).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import json
import os
from pathlib import Path
from types import TracebackType
from typing import BinaryIO


class WALKeyValueStore:
    def __init__(self, wal_path: Path) -> None:
        self._wal_path = Path(wal_path)
        self._wal_path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, str] = {}
        self._fh: BinaryIO | None = None
        self._recover()
        self._fh = self._wal_path.open("ab")

    def _recover(self) -> None:
        if not self._wal_path.exists():
            return
        valid_offset = 0
        with self._wal_path.open("rb") as fh:
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break
                try:
                    rec = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    break
                if not isinstance(rec, dict) or not isinstance(rec.get("key"), str):
                    break
                op = rec.get("op")
                if op == "set" and isinstance(rec.get("val"), str):
                    self._data[rec["key"]] = rec["val"]
                elif op == "del":
                    self._data.pop(rec["key"], None)
                else:
                    break
                valid_offset += len(raw)
        if self._wal_path.stat().st_size != valid_offset:
            os.truncate(self._wal_path, valid_offset)

    def _append_record(self, record: dict[str, str]) -> None:
        if self._fh is None:
            raise ValueError("store is closed")
        line = (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")
        self._fh.write(line)
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def set(self, key: str, value: str) -> None:
        self._append_record({"op": "set", "key": key, "val": value})
        self._data[key] = value

    def delete(self, key: str) -> bool:
        if key not in self._data:
            return False
        self._append_record({"op": "del", "key": key})
        del self._data[key]
        return True

    def compact(self) -> None:
        tmp_path = self._wal_path.with_name(f"{self._wal_path.name}.tmp")
        with tmp_path.open("wb") as tmp:
            for key, val in self._data.items():
                line = (
                    json.dumps({"op": "set", "key": key, "val": val}, separators=(",", ":"))
                    + "\n"
                ).encode("utf-8")
                tmp.write(line)
            tmp.flush()
            os.fsync(tmp.fileno())
        self.close()
        os.replace(tmp_path, self._wal_path)
        self._fh = self._wal_path.open("ab")

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def __enter__(self) -> WALKeyValueStore:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def __len__(self) -> int:
        return len(self._data)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_wal_kv_store`.
- **Persistence and special characters:** Empty string `""` values, newlines, tabs, quotes, and backslashes in both keys and values survive reopen identically; missing parent dirs are auto-created.
- **Torn trailing record recovery:** Appending partial JSON bytes (`b'{"op": "set", "key": "k3", "val'`) simulates a crash; reopen recovers earlier keys cleanly, truncates the bad tail, and allows clean new writes that persist across a second reopen.
- **Idempotent delete and close:** Deleting a missing or already-deleted key returns `False` without bloating the WAL; calling `close()` multiple times is safe.
- **Atomic compaction:** After 200 overwrites and 50 deleted ephemeral keys, `compact()` shrinks the WAL file by >4x, preserves live keys, and allows subsequent writes to persist across reopen.
