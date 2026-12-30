# Transactional In-Memory Key-Value Store - Interviewer Spec

- **Source:** lld/components/todo_transactional_kv_store.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory key-value store supporting arbitrarily nested transactions (`begin`, `commit`, `rollback`) where uncommitted writes and deletions remain local until committed.
  - Operations: `get`, `set`, `delete`, `begin`, `commit`, `rollback`, and `get_transaction_depth`.
  - O(d) `get`, O(1) `set`/`delete`/`begin`/`rollback`, and O(k) `commit` (no full-store copies on `begin`).
- **Out of scope:**
  - Named savepoints (`savepoint`/`rollback_to`), sorted prefix scans (`scan_prefix`), and multi-client optimistic concurrency control (save for follow-up wrenches).
  - Disk durability, WAL logging, or TTL expiration.

## Opening Prompt (Given Upfront)

Design and implement an in-memory key-value store that supports arbitrarily nested transactions with `begin`, `commit`, and `rollback`. Writes and deletions inside an open transaction should be visible within that transaction and its nested children, stay isolated from outer scopes until committed, and revert cleanly on rollback. Clarify error cases, nested commit/rollback semantics, and complexity expectations before sketching your design.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys are strings (`key: str`) and values are generic (`Generic[V]`).
  - The store starts empty at transaction depth `0` (base store only).
  - Each `begin()` opens a new nested transaction scope on top of the current scope.
- **Core Business Rules & Limits**
  - `get(key)` resolves visibility from the innermost active transaction outward to the base store; returns the first value found, or `None` if the key is absent or deleted in an enclosing active scope.
  - `set(key, value)` writes `key -> value` into the innermost active transaction (or directly into the base store when `depth == 0`).
  - `delete(key)` deletes `key` in the current scope. Returns `True` if `key` was visible before this deletion; returns `False` if `key` was already absent or already deleted in the current scope.
  - `begin()` opens a new nested transaction layer, increasing depth by 1.
  - `commit()` merges all writes and deletions from the innermost transaction into its immediate parent transaction (or into the base store if `depth == 1`) and closes that innermost transaction, decreasing depth by 1.
  - An inner `commit()` when `depth >= 2` does NOT immediately finalize changes to the base store: if the outer transaction later calls `rollback()`, the inner committed writes and deletions must also be undone.
  - `rollback()` discards all writes and deletions from the innermost transaction and closes it, decreasing depth by 1 without modifying any outer transaction or the base store.
  - `get_transaction_depth()` returns the current number of open transactions (`0` when no transaction is open).
- **Exact Boundaries & Edge Cases**
  - Calling `commit()` or `rollback()` when `depth == 0` must raise `NoActiveTransactionError`.
  - Deleting a key that exists in an outer scope or base store must hide that key inside the current transaction (so `get(key)` returns `None`), and committing must propagate the deletion to the parent scope (or actually remove the key from the base store at `depth == 1`).
  - Calling `delete(key)` twice in a row inside a transaction returns `True` the first time and `False` the second time (because the key is no longer visible).
  - Deleting a key inside a nested transaction and then calling `set(key, new_val)` in the same transaction makes `new_val` visible again.
  - Rolling back an inner transaction that deleted a key written by the outer transaction must restore the outer transaction's value, NOT the base store's value.
  - Calling `delete(key)` on a key that does not exist anywhere returns `False` and must not corrupt outer scopes.
- **API, Return Values & Error Contracts**
  - `NoActiveTransactionError(Exception)`: raised on `commit()` or `rollback()` when depth is `0`.
  - `TransactionalKVStore(Generic[V])`: starts empty with depth `0`.
  - `get(key: str) -> V | None`: returns visible value or `None`.
  - `set(key: str, value: V) -> None`.
  - `delete(key: str) -> bool`: returns `True` if key was visible prior to deletion, else `False`.
  - `begin() -> None`.
  - `commit() -> None`: raises `NoActiveTransactionError` if depth == `0`.
  - `rollback() -> None`: raises `NoActiveTransactionError` if depth == `0`.
  - `get_transaction_depth() -> int`.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no persistence or clock.
  - Single-threaded, single-session nested transactions; multi-client concurrency is a follow-up.
- **Scale & Non-Functional Targets**
  - `get`: O(d) time where d is current transaction depth.
  - `set`, `delete`, `begin`, `rollback`, `get_transaction_depth`: O(1) time (note: `delete` may check visibility across depth d, or O(d) worst case if checking presence; avoid copying the entire store on `begin`).
  - `commit`: O(k) time where k is the number of keys touched in the committing transaction (NOT O(total keys in base store)).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Write-overlay stack vs. undo log:** If asked whether to store per-transaction delta overlays (writes + deletion markers) vs. mutating the base map in place while recording undo entries per transaction, bounce back: ask what tradeoffs each has for `get` (O(d) vs. O(1)), `commit` (O(k) vs. O(1)), `rollback` (O(1) vs. O(k)), and nested-transaction clarity.
- **Representing deletions (tombstones):** Ask how they distinguish "this transaction deleted `key`" from "this transaction never touched `key`" (and from a valid stored value if `None` were ever stored).
- **Empty key deletion in `delete()`:** Ask whether recording a tombstone when `delete()` is called on an already-absent key causes any harm or bloats commit work.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Savepoints & prefix scans):** "Add named savepoints (`savepoint(name)` / `rollback_to(name)`) and a `scan_prefix(prefix)` method that returns matching live `(key, value)` pairs in sorted key order across all active nested overlays and tombstones. How do you avoid returning deleted keys or stale outer values?"
- **Wrench 2 (Multi-client Optimistic Concurrency Control):** "Two concurrent clients now start separate transactions against the same base store instead of one nested stack. How do you provide snapshot isolation and detect write-write conflicts at `commit()` time using version numbers (OCC)?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if base has `x=1`, outer tx sets `x=10`, inner tx deletes `x` and commits, and then outer tx rolls back. What should `get('x')` return after the inner commit, and after the outer rollback?"
- **Level 2 (Constraint/Property):** "Copying the entire base store on `begin()` fails the O(1) `begin()` and O(k) `commit()` targets; each transaction layer should only store changes to keys touched in that layer, including a distinct marker for deletions."
- **Level 3 (Conceptual Pivot):** "Maintain a stack of per-transaction delta dictionaries above the base dictionary, using a unique sentinel `_DELETED = object()` to represent tombstones so an inner deletion shadows outer values without mutating outer layers until `commit()`."
- **Level 4 (Direct Rescue):** "Store `_base: dict[str, V]` and `_tx_stack: list[dict[str, V | object]]` with `_TOMBSTONE = object()`. `get(key)` walks `_tx_stack` top-down returning `None` on `_TOMBSTONE`, falling back to `_base`. `delete(key)` checks visibility first; if visible, sets `_TOMBSTONE` in top layer (or pops from `_base` at depth 0). `commit()` pops top layer and merges into `_tx_stack[-1]` (keeping tombstones) or into `_base` (popping keys with `_TOMBSTONE`). `rollback()` simply pops `_tx_stack`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Nested `commit()` visibility:** "When committing a depth-2 inner transaction, should its changes merge only into depth 1 so a later outer `rollback()` still reverts them?" (Default: yes, inner commits merge into immediate parent only.)
- **`delete()` return contract and tombstones:** "Should `delete(key)` return `True` only when the key was visible in the current scope (so deleting an outer-scope key hides it locally, and deleting twice returns `True` then `False`)?" (Default: yes.)
- **Error contract at depth 0:** "Should `commit()` and `rollback()` raise `NoActiveTransactionError` when no transaction is open?" (Default: yes.)
- **Complexity vs. full copies:** "Must `begin()` and `rollback()` be O(1) and `commit()` be O(k) in keys touched in that transaction, rather than snapshotting the entire store?" (Default: yes.)
- **Concurrency and persistence scope:** "Is this a single-threaded, single-session in-memory nested transaction stack without disk durability?" (Default: yes; OCC and savepoints are follow-ups.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
NoActiveTransactionError (Exception)

TransactionalKVStore[V]
  - _base: dict[str, V]
  - _tx_stack: list[dict[str, V | object]]   (delta overlays with _TOMBSTONE sentinel)
  --------------------------------
  + get(key) -> V | None
  + set(key, value) -> None
  + delete(key) -> bool
  + begin() -> None
  + commit() -> None
  + rollback() -> None
  + get_transaction_depth() -> int
  - _is_visible(key) -> bool
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A stack of delta dicts over `_base` using a private `_TOMBSTONE = object()` sentinel makes `begin()` O(1), `rollback()` O(1) (`pop()`), and `commit()` O(k) in under 55 lines, with zero risk of confusing deleted keys with missing keys or stored `None`.
- Skip Command-pattern undo-log hierarchies, MVCC version tables, and lock managers for the 45-minute single-session baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_base: dict[str, V]` holds committed depth-0 state; `_tx_stack: list[dict[str, V | object]]` holds one delta overlay per open transaction; `_TOMBSTONE = object()` marks local deletions.
- **Invariants:** `_base` never contains `_TOMBSTONE`; `get_transaction_depth() == len(_tx_stack)`; reading walks `reversed(_tx_stack)` then `_base`, stopping at the first layer containing `key`; committing into a parent transaction preserves `_TOMBSTONE` entries, while committing into `_base` deletes keys whose overlay value is `_TOMBSTONE`.
- **Thread safety:** Single-threaded single-session baseline; multi-client concurrency requires independent per-client transaction contexts plus OCC version checks at commit time.
- **Complexity:** `set`, `begin`, `rollback`, `get_transaction_depth` are O(1); `get` and `delete` (visibility check) are O(d) in transaction depth `d`; `commit` is O(k) in keys touched in the committing layer; space is O(base keys + active overlay touches).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from typing import Generic, TypeVar

V = TypeVar("V")
_TOMBSTONE = object()


class NoActiveTransactionError(Exception):
    pass


class TransactionalKVStore(Generic[V]):
    def __init__(self) -> None:
        self._base: dict[str, V] = {}
        self._tx_stack: list[dict[str, V | object]] = []

    def _is_visible(self, key: str) -> bool:
        for layer in reversed(self._tx_stack):
            if key in layer:
                return layer[key] is not _TOMBSTONE
        return key in self._base

    def get(self, key: str) -> V | None:
        for layer in reversed(self._tx_stack):
            if key in layer:
                val = layer[key]
                return None if val is _TOMBSTONE else val  # type: ignore[return-value]
        return self._base.get(key)

    def set(self, key: str, value: V) -> None:
        if self._tx_stack:
            self._tx_stack[-1][key] = value
        else:
            self._base[key] = value

    def delete(self, key: str) -> bool:
        if not self._is_visible(key):
            return False
        if self._tx_stack:
            self._tx_stack[-1][key] = _TOMBSTONE
        else:
            del self._base[key]
        return True

    def begin(self) -> None:
        self._tx_stack.append({})

    def commit(self) -> None:
        if not self._tx_stack:
            raise NoActiveTransactionError("no active transaction to commit")
        top = self._tx_stack.pop()
        if self._tx_stack:
            self._tx_stack[-1].update(top)
        else:
            for key, val in top.items():
                if val is _TOMBSTONE:
                    self._base.pop(key, None)
                else:
                    self._base[key] = val  # type: ignore[assignment]

    def rollback(self) -> None:
        if not self._tx_stack:
            raise NoActiveTransactionError("no active transaction to rollback")
        self._tx_stack.pop()

    def get_transaction_depth(self) -> int:
        return len(self._tx_stack)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_transactional_kv_store`.
- **Depth-0 errors and base CRUD:** `commit()` and `rollback()` at depth 0 raise `NoActiveTransactionError`; base `set`/`get`/`delete` work with `delete` returning `True` then `False`.
- **Single-level rollback vs. commit:** Uncommitted writes and deletions are visible inside the transaction, vanish completely on `rollback()`, and persist to `_base` on `commit()`.
- **Nested inner commit + outer rollback:** Inner deletions and writes merged via depth-2 `commit()` are still completely reverted when depth-1 calls `rollback()`.
- **Nested inner rollback preserves outer state:** Rolling back an inner deletion restores the depth-1 outer transaction's value, not the stale depth-0 base value.
- **Shadowing and re-setting:** Deleting an outer key and re-setting it in the same transaction makes the new value visible and overrides the tombstone.
