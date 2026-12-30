"""
Transactional In-Memory Key-Value Store

Design an in-memory key-value store supporting arbitrarily nested transactions with
begin(), commit(), and rollback(), where uncommitted writes and deletions remain local
to the active transaction until committed.

Public API:

- NoActiveTransactionError(Exception): raised when commit() or rollback() is called
  with no open transaction.
- TransactionalKVStore(): creates an empty store at transaction depth 0.
- get(key: str) -> V | None: returns the value visible for key in the current scope
  (checking active transactions from innermost to outermost, then the base store), or
  None if key is absent or deleted in an active scope.
- set(key: str, value: V) -> None: writes key -> value into the current transaction
  (or directly into the base store if depth == 0).
- delete(key: str) -> bool: deletes key in the current scope. Returns True if key was
  visible before deletion; otherwise returns False.
- begin() -> None: starts a new nested transaction layer.
- commit() -> None: raises NoActiveTransactionError if depth == 0. Applies all writes
  and deletions from the innermost transaction into its parent transaction (or into
  the base store if depth == 1) and closes the innermost transaction.
- rollback() -> None: raises NoActiveTransactionError if depth == 0. Discards all
  writes and deletions from the innermost transaction and closes it.
- get_transaction_depth() -> int: returns the number of currently open transactions.

Complexity Targets:

- get: O(d) where d is transaction depth.
- set, delete, begin, rollback: O(1).
- commit: O(k) where k is the number of keys touched in the committing transaction.

Follow-up Extensions:

1. Support named savepoints (savepoint(name) / rollback_to(name)).
2. Add range/prefix scans (scan_prefix(prefix)) that merge active overlays and
   tombstones in sorted key order.
3. Add optimistic concurrency control (OCC) for multiple concurrent clients.
"""

from __future__ import annotations

from typing import Generic, TypeVar

V = TypeVar("V")


class NoActiveTransactionError(Exception):
    pass


class TransactionalKVStore(Generic[V]):
    def __init__(self) -> None:
        raise NotImplementedError

    def get(self, key: str) -> V | None:
        raise NotImplementedError

    def set(self, key: str, value: V) -> None:
        raise NotImplementedError

    def delete(self, key: str) -> bool:
        raise NotImplementedError

    def begin(self) -> None:
        raise NotImplementedError

    def commit(self) -> None:
        raise NotImplementedError

    def rollback(self) -> None:
        raise NotImplementedError

    def get_transaction_depth(self) -> int:
        raise NotImplementedError
