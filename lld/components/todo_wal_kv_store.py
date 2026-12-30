"""
Crash-Recoverable Key-Value Store with Write-Ahead Log (WAL)

Design a durable file-backed key-value store that persists every mutation to an
append-only write-ahead log (WAL), reconstructs its in-memory state when reopened,
tolerates a truncated/corrupted trailing record left by a mid-write crash, and
supports atomic log compaction.

Public API:

- WALKeyValueStore(wal_path: Path): creates parent directories if needed, opens or
  creates wal_path, and replays all valid complete records in order to rebuild state.
  If the final record in the file is truncated or malformed (simulating a crash during
  an append), ignore that incomplete tail and truncate wal_path back to the end of the
  last valid record so all earlier committed mutations recover intact and subsequent
  appends persist cleanly.
- get(key: str) -> str | None: returns the current value for key, or None if absent.
  Note that an empty string "" is a valid stored value distinct from None.
- set(key: str, value: str) -> None: durably appends the write record to wal_path
  (flushed to disk) and updates the in-memory store. Keys and values may contain
  arbitrary UTF-8 text including newlines, tabs, quotes, and empty strings.
- delete(key: str) -> bool: if key exists, durably appends a delete record to wal_path,
  removes key from memory, and returns True. If key does not exist, returns False
  without appending a redundant record.
- compact() -> None: rewrites wal_path so it contains only the minimal set of live
  key-value entries (dropping superseded writes and tombstones), replacing wal_path
  atomically so a crash during compaction never destroys the old log. Subsequent
  set/delete calls must continue appending cleanly to the compacted WAL.
- close() -> None: closes open file handles (idempotent).
- Supports the context manager protocol (__enter__ / __exit__ calling close()).
- __len__() -> int: returns the number of live keys.

Follow-up Extensions:

1. Attach a CRC32 checksum to each WAL frame to detect mid-file bit-rot separately
   from an incomplete tail write.
2. Add group-commit batching to amortize fsync cost across concurrent writers.
3. Combine periodic binary snapshot checkpoints with WAL segment rotation.
"""

from __future__ import annotations

from pathlib import Path
from types import TracebackType


class WALKeyValueStore:
    def __init__(self, wal_path: Path) -> None:
        raise NotImplementedError

    def get(self, key: str) -> str | None:
        raise NotImplementedError

    def set(self, key: str, value: str) -> None:
        raise NotImplementedError

    def delete(self, key: str) -> bool:
        raise NotImplementedError

    def compact(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError

    def __enter__(self) -> WALKeyValueStore:
        raise NotImplementedError

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError
