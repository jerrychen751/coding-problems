# MVCC In-Memory Store (Snapshot Isolation) - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** In-memory multi-version key-value store providing Snapshot Isolation with `begin()`, `get(tx_id, key)`, `put(tx_id, key, value)`, `delete(tx_id, key)`, `commit(tx_id)`, and `abort(tx_id)`; monotonic logical version numbers; non-blocking snapshot reads as of each transaction's start version; read-your-own-writes inside an open transaction; first-committer-wins write-write conflict detection on commit; and garbage collection (`gc()`) of unreachable historical versions.
- **Out of scope:** Serializable Snapshot Isolation (SSI) write-skew detection (held as a wrench), snapshot range scans (held as a wrench), disk persistence/WAL, distributed multi-node transactions, and lock-based two-phase locking.

## Opening Prompt (Given Upfront)

Design an in-memory multi-version key-value store that supports concurrent transactions under Snapshot Isolation. Each transaction should read a consistent snapshot of committed data as of the moment it started, see its own uncommitted writes and deletes, and abort on commit if another transaction already committed a write to any of the same keys since it began. Include a way to garbage-collect old versions that no active transaction can ever read again.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Keys are hashable strings (or arbitrary hashable objects) and values are arbitrary non-`None` values (`None` indicates key absent/deleted).
  - Each transaction is identified by a unique `tx_id` (or returned as a `Transaction` handle) and assigned a monotonic `start_version` when `begin()` is called.
  - Committed versions are numbered by a global strictly increasing integer `commit_version` starting at 1 (version 0 represents the initial empty store).
- **Core Business Rules & Limits**
  - Snapshot visibility: `get(tx_id, key)` checks the transaction's own uncommitted write buffer first (read-your-own-writes, including uncommitted deletes returning `None`). Otherwise, it returns the latest committed version of `key` whose `commit_version <= tx.start_version`. Uncommitted writes from other transactions are never visible (no dirty reads).
  - Non-blocking reads and writers: readers never block writers, and writers never block readers.
  - First-committer-wins conflict rule: when `tx` calls `commit()`, check every key in `tx`'s write set (both `put` and `delete`). If any key in the write set has a committed version with `commit_version > tx.start_version`, `tx` must abort and raise a conflict error (all-or-nothing; no partial writes applied).
  - Atomic commit: if no conflict exists, assign the next `commit_version` atomically, publish all entries in `tx`'s write set at that single `commit_version`, and mark `tx` committed.
  - Garbage collection (`gc()`): determine the oldest active transaction's `start_version` (or the latest global version if no transactions are active). For each key, any committed version strictly older than the latest version visible to that oldest active transaction can never be read again and may be reclaimed (while preserving the newest version at or below that watermark unless it is a deletion tombstone with no older active readers needing it).
- **Exact Boundaries & Edge Cases**
  - Read-only transactions (empty write set) always commit cleanly without advancing or conflicting on commit versions (or advancing cleanly with zero writes; never conflicting).
  - Calling `get`, `put`, `delete`, `commit`, or `abort` on an unknown, already-committed, or already-aborted `tx_id` raises `InvalidTransactionError`; passing `None` as a key or `None` as a `put` value raises `ValueError`.
  - Writing to a key and then deleting it (or vice versa) inside the same transaction still counts that key in the transaction's write set for conflict detection, and commits only the final state of that key at `commit_version`.
  - Deleting a key that does not exist in the snapshot: still records a delete in the write set so if a concurrent transaction concurrently creates that same key and commits first, conflict detection catches the write-write conflict cleanly.
  - Conflict boundary: a concurrent transaction that committed at `commit_version == tx.start_version` was already visible when `tx` started and is NOT a conflict; only `commit_version > tx.start_version` conflicts.
  - GC boundary with active transactions: if active `tx1` has `start_version = 5`, and key `"k"` has committed versions at `2`, `4`, `7`, `9`, version `4` MUST be kept (it is what `tx1` reads), version `2` can be dropped, and `7` and `9` must be kept for newer readers (`7` can be dropped once no active transaction has `start_version` in `[7, 8]`, or simplified safely using the global minimum active `start_version` watermark).
- **API, Return Values & Error Contracts**
  - `begin() -> int` (or `Transaction`)
  - `get(tx_id, key) -> V | None`
  - `put(tx_id, key, value) -> None`
  - `delete(tx_id, key) -> None`
  - `commit(tx_id) -> int` (returns `commit_version`, raises `WriteConflictError` on conflict and aborts the transaction)
  - `abort(tx_id) -> None`
  - `gc() -> int` (returns number of reclaimed old versions)
- **Time, Persistence & Concurrency Scope**
  - Uses logical monotonic version integers rather than wall-clock time; no clock dependency needed.
  - Purely in-memory. Single-threaded interleaved transaction tests (`tx1 = begin()`, `tx2 = begin()`, interleaved ops) are the core baseline; multi-threaded safety around `begin`/`commit`/`gc` is an easy probe once the baseline works.
- **Scale & Non-Functional Targets**
  - `begin` and `abort` should be O(1) time.
  - `commit` should be O(W) where W is the number of keys modified by the transaction (checking only each key's latest committed version).
  - `get` should avoid scanning unrelated keys and keep per-key version lookup fast as version history grows.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Per-key version history representation (chronological list searched by binary search vs. newest-first linked list) and the read vs. GC performance tradeoff.
- Whether `gc()` uses a simple low-watermark (`min_active_start_version`, keeping the single latest version `<= watermark` plus all versions `> watermark`) vs. exact per-active-snapshot liveness tracking that also reclaims intermediate versions between two active snapshots.
- When `commit()` fails with `WriteConflictError`, automatically marking the transaction aborted and freeing its active slot so it cannot pin GC forever.
- Thread-safety locking strategy for real multi-threaded concurrency: single coarse lock around commit validation + publish vs. per-key locks with canonical ordering.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Write Skew and Serializable Snapshot Isolation):** Show a classic write-skew anomaly: two doctors are on call (`docA=on`, `docB=on`); `tx1` reads both, sees 2 on call, sets `docA=off`; concurrently `tx2` reads both, sees 2 on call, sets `docB=off`. Both commit under Snapshot Isolation, leaving 0 doctors on call. Ask how to extend the store (for example, tracking read sets for optimistic serializable validation on commit) to reject one of the two transactions.
- **Wrench 2 (Snapshot Range Scans):** Add `scan(tx_id, start_key, end_key) -> list[tuple[str, V]]` returning all live keys in `[start_key, end_key)` as of `tx.start_version` merged with `tx`'s uncommitted writes and deletes. Ask how range scans affect key storage and how phantom reads interact with Wrench 1.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose `tx1` starts at version 5, and key `"a"` has committed versions at versions 2, 5, and 8. Which version should `tx1` read, and which of those versions can `gc()` safely delete while `tx1` is still open?
- **Level 2 (Constraint/Property):** Because `commit()` checks only whether any key in the write set has a committed version newer than `tx.start_version`, conflict detection only needs the latest committed version of each written key, and a transaction's local write buffer isolates uncommitted changes completely.
- **Level 3 (Conceptual Pivot):** Keep a global monotonic version counter, an active-transactions table mapping `tx_id -> (start_version, local_writes)`, and a per-key sorted history of `(commit_version, value_or_tombstone)`; validate all keys in `local_writes` before publishing any of them at `global_version + 1`.
- **Level 4 (Direct Rescue):** On `begin()`, create `TxState(start_version=current_version, writes={})`. On `get(tx, key)`, check `tx.writes` first (returning `None` for tombstone); otherwise find the largest `ver <= tx.start_version` in `versions[key]`. On `commit(tx)`, if `tx.writes` is empty just remove `tx` from active; otherwise verify for every `k` in `tx.writes` that `versions[k]` is empty or `versions[k][-1].version <= tx.start_version` (else remove `tx` and raise `WriteConflictError`), increment `current_version`, append `(current_version, val)` to `versions[k]` for each `k`, and remove `tx` from active. On `gc()`, compute `watermark = min(active start_versions, default=current_version)` and for each key drop all versions strictly older than the newest version `<= watermark` (and drop the tombstone itself if it is the only remaining version and `<= watermark`).

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Conflict detection rule:** "Should we enforce Snapshot Isolation's first-committer-wins rule on write-write conflicts (`latest_committed_version > tx.start_version`), leaving write-skew / SSI for a follow-up?" (Default assumption: yes.)
- **2. Read-only transactions and empty commits:** "Do read-only transactions always commit without advancing `commit_version` or raising conflicts?" (Default assumption: yes.)
- **3. State after `WriteConflictError`:** "When `commit()` aborts due to a conflict, should the transaction be removed from active transactions immediately so it cannot pin GC?" (Default assumption: yes.)
- **4. Delete-on-missing-key conflict tracking:** "If `tx1` calls `delete("k")` when `"k"` does not exist yet, should `"k"` still enter `tx1`'s write set so a concurrent `put("k", v)` committing first triggers a conflict?" (Default assumption: yes.)
- **5. GC watermark rule:** "Is a global low-watermark (`min` of active `start_version`s, or `current_version` if none active) acceptable for `gc()`?" (Default assumption: yes, retain the single latest version `<= watermark` plus all versions `> watermark`, and remove keys whose sole surviving version `<= watermark` is a deletion tombstone.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
InvalidTransactionError / WriteConflictError (Exceptions)
_TOMBSTONE (unique sentinel object)

_TxState
  +-- start_version: int
  +-- writes: dict[str, object]      (value or _TOMBSTONE)

MVCCStore
  +-- _version: int                  (monotonic global commit version)
  +-- _next_tx_id: int
  +-- _active: dict[int, _TxState]
  +-- _versions: dict[str, list[tuple[int, object]]]   (sorted by version)
  +-- begin() -> int
  +-- get(tx_id, key) -> Any | None
  +-- put(tx_id, key, value) -> None
  +-- delete(tx_id, key) -> None
  +-- commit(tx_id) -> int
  +-- abort(tx_id) -> None
  +-- gc() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses a single low-watermark GC sweep over chronological `list[tuple[int, object]]` chains with `bisect_right` instead of maintaining a multi-snapshot interval tree or lock-free epoch reclamation.
- Runs conflict validation and version publication atomically in one method rather than implementing two-phase locking or per-key latch protocols (easily wrapped in a single lock if multi-threaded concurrency is added).
- Omits WAL persistence, range scans, and Serializable Snapshot Isolation read-set tracking until requested as wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `dict[str, list[tuple[int, object]]]` storing strictly ascending `(commit_version, value_or_tombstone)` per key; `dict[int, _TxState]` for open transactions.
- **Key invariants:**
  - Every key's version list is strictly sorted by `commit_version`, so the latest committed version is always `versions[k][-1][0]` in O(1).
  - Uncommitted writes live exclusively inside `tx.writes` (zero dirty reads).
  - Commit validates ALL keys in `tx.writes` before publishing ANY key (atomic all-or-nothing commit).
  - `gc()` never removes the newest version `<= watermark` while an active transaction could still read it (unless that version is the sole remaining entry and is `_TOMBSTONE` with no older versions).
- **Complexity:** O(1) `begin`, `put`, `delete`, `abort`; O(log V) `get` where V is retained versions of `key`; O(W) `commit` where W is write-set size; O(total retained versions) for `gc()`.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import bisect
from typing import Any

_TOMBSTONE = object()


class InvalidTransactionError(Exception):
    pass


class WriteConflictError(Exception):
    pass


class _TxState:
    def __init__(self, start_version: int) -> None:
        self.start_version = start_version
        self.writes: dict[str, object] = {}


class MVCCStore:
    def __init__(self) -> None:
        self._version = 0
        self._next_tx = 1
        self._active: dict[int, _TxState] = {}
        self._versions: dict[str, list[tuple[int, object]]] = {}

    def _get_tx(self, tx_id: int) -> _TxState:
        tx = self._active.get(tx_id)
        if tx is None:
            raise InvalidTransactionError(f"inactive transaction: {tx_id}")
        return tx

    def begin(self) -> int:
        tx_id = self._next_tx
        self._next_tx += 1
        self._active[tx_id] = _TxState(self._version)
        return tx_id

    def get(self, tx_id: int, key: str) -> Any | None:
        tx = self._get_tx(tx_id)
        if key in tx.writes:
            val = tx.writes[key]
            return None if val is _TOMBSTONE else val
        chain = self._versions.get(key)
        if not chain:
            return None
        idx = bisect.bisect_right(chain, tx.start_version, key=lambda pair: pair[0])
        if idx == 0:
            return None
        val = chain[idx - 1][1]
        return None if val is _TOMBSTONE else val

    def put(self, tx_id: int, key: str, value: Any) -> None:
        if key is None or value is None:
            raise ValueError("key and value must be non-None")
        self._get_tx(tx_id).writes[key] = value

    def delete(self, tx_id: int, key: str) -> None:
        if key is None:
            raise ValueError("key must be non-None")
        self._get_tx(tx_id).writes[key] = _TOMBSTONE

    def commit(self, tx_id: int) -> int:
        tx = self._get_tx(tx_id)
        if not tx.writes:
            del self._active[tx_id]
            return self._version
        for k in tx.writes:
            chain = self._versions.get(k)
            if chain and chain[-1][0] > tx.start_version:
                del self._active[tx_id]
                raise WriteConflictError(f"write conflict on key: {k}")
        self._version += 1
        for k, val in tx.writes.items():
            self._versions.setdefault(k, []).append((self._version, val))
        del self._active[tx_id]
        return self._version

    def abort(self, tx_id: int) -> None:
        self._get_tx(tx_id)
        del self._active[tx_id]

    def gc(self) -> int:
        watermark = min((t.start_version for t in self._active.values()), default=self._version)
        reclaimed = 0
        for k in list(self._versions):
            chain = self._versions[k]
            keep_from = 0
            for i, (ver, _) in enumerate(chain):
                if ver <= watermark:
                    keep_from = i
                else:
                    break
            if keep_from > 0:
                reclaimed += keep_from
                chain = chain[keep_from:]
            if len(chain) == 1 and chain[0][0] <= watermark and chain[0][1] is _TOMBSTONE:
                del self._versions[k]
                reclaimed += 1
            else:
                self._versions[k] = chain
        return reclaimed
```

### Must-Pass Verification & Edge-Case Tests

- **1. Snapshot isolation and read-your-own-writes:** Commit `x=1`; start `tx1` and `tx2`; `tx1` writes `x=2` and reads `2`, while `tx2` still reads `1`; after `tx1` commits, `tx2` STILL reads `1` (repeatable snapshot).
- **2. First-committer-wins atomicity:** Start `tx1` and `tx2` at version 1; `tx1` writes `a=10, b=10` and commits (version 2); `tx2` writes `c=20, b=20` and calls `commit()`; assert `WriteConflictError`, `c` is NOT published, and `tx2` is no longer active.
- **3. Concurrent delete-vs-put conflict:** Start `tx1` and `tx2` on empty store; `tx1` puts `k=1` and commits; `tx2` calls `delete("k")` and tries to commit; assert `WriteConflictError`.
- **4. GC watermark safety with active reader:** Commit `k` at versions 1, 2, 3; open `tx_old` at version 2; commit `k` at version 4; run `gc()`; assert version 1 is reclaimed, version 2 stays readable by `tx_old`, and version 4 stays readable by new transactions; after `tx_old` commits, a second `gc()` reclaims versions 2 and 3.
- **5. Invalid state transitions:** Calling `get`, `put`, `commit`, or `abort` on an already-committed or aborted `tx_id` raises `InvalidTransactionError`.
