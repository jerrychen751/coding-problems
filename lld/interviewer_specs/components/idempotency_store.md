# API Idempotency Key Store - Interviewer Spec

- **Source:** lld/components/todo_idempotency_store.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory Stripe-style API idempotency key store ensuring retried requests execute at most once, rejecting payload mismatches under the same key, replaying cached completed responses, and expiring stale records after `ttl_ms`.
  - Deterministic injected clock in integer milliseconds (`clock: Callable[[], int]`).
  - Operations: `start_request(key, payload_hash)`, `complete_request(key, response)`, `fail_request(key)`, and `purge_expired()`.
- **Out of scope:**
  - Multi-threaded wait-for-completion coalescing, shorter separate `in_progress_lease_ms` for crashed workers, and WAL/database persistence (save for follow-up wrenches).
  - HTTP header parsing or computing payload hashes inside the store.

## Opening Prompt (Given Upfront)

Design and implement an in-memory API idempotency key store, similar to how payment APIs prevent duplicate charges on network retries. Clients pass an idempotency key and a hash of their request payload; the store should ensure a request executes at most once while active, reject mismatched payloads reused with the same key, replay stored responses once completed, allow clean retries if execution fails, and expire old records after a TTL. Clarify exact lifecycle states, TTL reset rules, and error semantics before sketching your design.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Records are keyed by non-empty string idempotency keys (`key: str`).
  - Each record stores its `payload_hash: str`, `status: IdempotencyStatus` (`IN_PROGRESS` or `COMPLETED`), optional stored `response: T | None`, and `expires_at_ms: int`.
  - `IdempotencyStore` is generic over the stored response type (`Generic[T]`).
  - `start_request` returns a frozen dataclass `StartOutcome(is_new: bool, status: IdempotencyStatus, response: T | None)`.
- **Core Business Rules & Limits**
  - `start_request(key, payload_hash)`:
    - If `key` is absent or expired: claims `key` as `IN_PROGRESS` with `payload_hash` and `expires_at_ms = clock() + ttl_ms`, returning `StartOutcome(is_new=True, status=IdempotencyStatus.IN_PROGRESS, response=None)`.
    - If `key` is active with a DIFFERENT `payload_hash` (whether `IN_PROGRESS` or `COMPLETED`): raises `IdempotencyConflictError`.
    - If `key` is active with the SAME `payload_hash` and `IN_PROGRESS`: returns `StartOutcome(is_new=False, status=IdempotencyStatus.IN_PROGRESS, response=None)`.
    - If `key` is active with the SAME `payload_hash` and `COMPLETED`: returns `StartOutcome(is_new=False, status=IdempotencyStatus.COMPLETED, response=stored_response)`.
  - `complete_request(key, response)`: transitions an active `IN_PROGRESS` record to `COMPLETED`, stores `response`, and resets its expiration to `clock() + ttl_ms` (from completion time, not start time).
  - `fail_request(key)`: deletes an active `IN_PROGRESS` record immediately so the client may retry cleanly (even with a new payload hash).
  - `purge_expired()`: deletes all currently expired records and returns the integer count of records purged.
- **Exact Boundaries & Edge Cases**
  - Expiration is half-open: a record created or completed at time `t` expires at `expires_at_ms = t + ttl_ms`, and is expired whenever `clock() >= expires_at_ms` (live at `t + ttl_ms - 1`, expired at `t + ttl_ms`).
  - Once a record expires, the same `key` may be freshly claimed by `start_request` with any `payload_hash` (including a different one) as `is_new=True`.
  - `ttl_ms <= 0` in the constructor raises `ValueError`.
  - Empty `key` (`""`) in `start_request` raises `ValueError`.
  - `complete_request` or `fail_request` on an absent or expired key raises `KeyError` (and should clean up any expired entry).
  - `complete_request` or `fail_request` on an already-`COMPLETED` active key raises `ValueError` (completed outcomes are immutable until expiration).
  - Storing `None` as a valid completed response is possible conceptually; status (`COMPLETED` vs. `IN_PROGRESS`) distinguishes completion, not `response is not None`.
  - Calling `purge_expired()` twice in a row with no time change returns `0` on the second call.
- **API, Return Values & Error Contracts**
  - `IdempotencyStatus(Enum)`: `IN_PROGRESS = "in_progress"`, `COMPLETED = "completed"`.
  - `IdempotencyConflictError(Exception)`: raised on payload hash mismatch for an active key.
  - `StartOutcome(is_new: bool, status: IdempotencyStatus, response: T | None)` (frozen generic dataclass).
  - `IdempotencyStore(ttl_ms: int, clock: Callable[[], int] | None = None)`: raises `ValueError` if `ttl_ms <= 0`.
  - `start_request(key: str, payload_hash: str) -> StartOutcome[T]`: raises `ValueError` on empty key, `IdempotencyConflictError` on mismatch.
  - `complete_request(key: str, response: T) -> None`: raises `KeyError` if absent/expired, `ValueError` if already `COMPLETED`.
  - `fail_request(key: str) -> None`: raises `KeyError` if absent/expired, `ValueError` if already `COMPLETED`.
  - `purge_expired() -> int`: returns count of deleted expired records.
- **Time, Persistence & Concurrency Scope**
  - Optional `clock: Callable[[], int] | None = None` returning monotonic integer milliseconds; default `time.monotonic_ns() // 1_000_000`.
  - Purely in-memory; no persistence.
  - Single-threaded baseline; concurrent retries and lease timeouts are follow-ups.
- **Scale & Non-Functional Targets**
  - `start_request`, `complete_request`, and `fail_request` should run in O(1) time.
  - `purge_expired` may run in O(n) worst case or O(k log n) if tracking expiration order.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Expiry cleanup strategy:** Ask whether they want lazy expiration checks on access plus linear scan in `purge_expired`, or an expiration-ordered index, and what happens if `purge_expired` is called rarely vs. frequently.
- **Handling `fail_request` vs. storing failure records:** Confirm `fail_request` deletes the key so retries succeed, and ask why payment APIs differentiate transient 5xx failures (release key) from deterministic 4xx business rejections (sometimes cached as completed responses).
- **Mutating stored responses:** Ask how they avoid callers accidentally mutating cached responses or internal record state if `response` is a mutable dict.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Crashed workers & stuck IN_PROGRESS keys):** "A worker claims `start_request('req-1', hash)` and crashes before calling `complete_request` or `fail_request`. With a 24-hour completed-response TTL, the client is now locked out for 24 hours. How do you add a shorter `in_progress_lease_ms` and protect against a slow zombie worker calling `complete_request` after another worker took over?"
- **Wrench 2 (Concurrent retries & wait-for-completion):** "Two identical client retries arrive 5ms apart on different threads. Instead of returning `IN_PROGRESS` immediately to the second thread (forcing client polling), how do you add a thread-safe wait-for-completion mode with a timeout so the duplicate blocks until the first finishes or fails?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace a key started at t=100 with `ttl_ms=1000`, completed at t=500, and then requested again at t=1499 and t=1500 with a different payload hash. What should happen at each timestamp?"
- **Level 2 (Constraint/Property):** "Every mutating and read method must check expiration (`clock() >= expires_at_ms`) before deciding whether a key exists, and `complete_request` refreshes the expiration window from completion time rather than keeping the initial start-time expiry."
- **Level 3 (Conceptual Pivot):** "Model each entry with `(payload_hash, status, response, expires_at_ms)` and centralize active-record lookup in a helper that evicts and treats expired records as absent before applying the state transition rules."
- **Level 4 (Direct Rescue):** "Store `dict[str, _Record]` keyed by `key`. Helper `_get_live(key, now)` deletes and returns `None` if `now >= rec.expires_at_ms`. In `start_request`, create a new `IN_PROGRESS` record if absent/expired, raise `IdempotencyConflictError` if `rec.payload_hash != payload_hash`, else return `StartOutcome(False, rec.status, rec.response)`. In `complete_request`/`fail_request`, raise `KeyError` if `_get_live` is `None`, raise `ValueError` if already `COMPLETED`, else update (with `expires_at_ms = now + ttl_ms`) or delete."

## Optimal Clarifying Questions (Candidate Checklist)

- **Payload conflict detection:** "If an active key (either `IN_PROGRESS` or `COMPLETED`) is reused with a different `payload_hash`, should we raise a dedicated conflict error?" (Default: yes, raise `IdempotencyConflictError`.)
- **TTL reset on completion:** "Does `complete_request` keep the original `start_request` expiration, or reset expiration to `clock() + ttl_ms` from completion time?" (Default: reset to `clock() + ttl_ms` at completion.)
- **Failure vs. completion immutability:** "Does `fail_request` delete the `IN_PROGRESS` record so the key can be retried cleanly, and should `complete_request`/`fail_request` reject already-`COMPLETED` keys?" (Default: yes, `fail_request` deletes `IN_PROGRESS`; mutating a `COMPLETED` key raises `ValueError`.)
- **Exact expiry boundary and reuse:** "Is a record expired when `clock() >= expires_at_ms`, and can an expired key be freshly claimed with a brand-new `payload_hash`?" (Default: yes, half-open live window `[t, t + ttl_ms)`.)
- **Concurrency and persistence scope:** "Is a single-threaded in-memory baseline with an injectable millisecond clock expected, leaving wait-for-completion coalescing and crashed-worker leases for follow-up?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
IdempotencyStatus (Enum)
  - IN_PROGRESS = "in_progress"
  - COMPLETED = "completed"

IdempotencyConflictError (Exception)

StartOutcome[T] (frozen dataclass)
  - is_new: bool
  - status: IdempotencyStatus
  - response: T | None

_Record[T] (internal mutable record)
  - payload_hash: str
  - status: IdempotencyStatus
  - response: T | None
  - expires_at_ms: int

IdempotencyStore[T]
  - _ttl_ms: int
  - _clock: Callable[[], int]
  - _records: dict[str, _Record[T]]
  --------------------------------
  + start_request(key, payload_hash) -> StartOutcome[T]
  + complete_request(key, response) -> None
  + fail_request(key) -> None
  + purge_expired() -> int
  - _get_live(key, now) -> _Record[T] | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A single `dict[str, _Record[T]]` with a shared `_get_live(key, now)` lazy-expiry helper handles every state transition cleanly in ~55 lines without over-engineering a separate expiration heap or database DAO layer.
- Distinguishing completion via `rec.status is IdempotencyStatus.COMPLETED` (never via `response is not None`) guarantees `None` is safely storable as a legitimate completed response.
- Skip distributed locks, HTTP middleware adapters, and condition-variable wait queues until the concurrency follow-up wrench.

### Data Structures, Invariants & Complexity

- **Backing structure:** `_records: dict[str, _Record[T]]` keyed by non-empty idempotency `key`.
- **Invariants:** Every operation reads `now = _clock()` and treats `now >= rec.expires_at_ms` as absent (cleaning up the expired record first); `COMPLETED` records are immutable until expiry; `fail_request` removes only `IN_PROGRESS` records; `complete_request` refreshes `expires_at_ms = now + _ttl_ms`.
- **Thread safety:** Single-threaded baseline; multi-threaded use adds a lock around `_records` plus per-key `threading.Event` or `Condition` for optional wait-for-completion coalescing.
- **Complexity:** `start_request`, `complete_request`, and `fail_request` are O(1) time; `purge_expired` is O(n) time in stored keys; space is O(active + unpurged keys).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
import time
from typing import Generic, TypeVar

T = TypeVar("T")


class IdempotencyStatus(Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class IdempotencyConflictError(Exception):
    pass


@dataclass(frozen=True)
class StartOutcome(Generic[T]):
    is_new: bool
    status: IdempotencyStatus
    response: T | None


@dataclass
class _Record(Generic[T]):
    payload_hash: str
    status: IdempotencyStatus
    response: T | None
    expires_at_ms: int


class IdempotencyStore(Generic[T]):
    def __init__(
        self,
        ttl_ms: int,
        clock: Callable[[], int] | None = None,
    ) -> None:
        if ttl_ms <= 0:
            raise ValueError("ttl_ms must be positive")
        self._ttl_ms = ttl_ms
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._records: dict[str, _Record[T]] = {}

    def _get_live(self, key: str, now: int) -> _Record[T] | None:
        rec = self._records.get(key)
        if rec is None:
            return None
        if now >= rec.expires_at_ms:
            del self._records[key]
            return None
        return rec

    def start_request(self, key: str, payload_hash: str) -> StartOutcome[T]:
        if not key:
            raise ValueError("key must be non-empty")
        now = self._clock()
        rec = self._get_live(key, now)
        if rec is None:
            self._records[key] = _Record(
                payload_hash, IdempotencyStatus.IN_PROGRESS, None, now + self._ttl_ms
            )
            return StartOutcome(True, IdempotencyStatus.IN_PROGRESS, None)
        if rec.payload_hash != payload_hash:
            raise IdempotencyConflictError("payload hash mismatch for active key")
        return StartOutcome(False, rec.status, rec.response)

    def complete_request(self, key: str, response: T) -> None:
        now = self._clock()
        rec = self._get_live(key, now)
        if rec is None:
            raise KeyError(key)
        if rec.status is IdempotencyStatus.COMPLETED:
            raise ValueError("request already completed")
        rec.status = IdempotencyStatus.COMPLETED
        rec.response = response
        rec.expires_at_ms = now + self._ttl_ms

    def fail_request(self, key: str) -> None:
        rec = self._get_live(key, self._clock())
        if rec is None:
            raise KeyError(key)
        if rec.status is IdempotencyStatus.COMPLETED:
            raise ValueError("cannot fail a completed request")
        del self._records[key]

    def purge_expired(self) -> int:
        now = self._clock()
        expired = [k for k, rec in self._records.items() if now >= rec.expires_at_ms]
        for k in expired:
            del self._records[k]
        return len(expired)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_idempotency_store`.
- **Validation and missing keys:** `ttl_ms <= 0` and empty `key` raise `ValueError`; `complete_request`/`fail_request` on absent or expired keys raise `KeyError`.
- **In-progress deduplication and conflict:** Same `payload_hash` returns `StartOutcome(False, IN_PROGRESS, None)`; different `payload_hash` raises `IdempotencyConflictError`.
- **Completion replay and immutability:** `complete_request` stores response for replays; re-completing or failing a `COMPLETED` key raises `ValueError`; mismatched hash while `COMPLETED` raises `IdempotencyConflictError`.
- **TTL extension from completion time:** Starting at `t=100` (`ttl_ms=1000`) and completing at `t=500` keeps the key live at `t=1499` and expires it at `t=1500` for fresh reuse with any hash.
- **Failure cleanup and `purge_expired`:** `fail_request` releases an `IN_PROGRESS` key for immediate retry; `purge_expired` returns exact deleted count and `0` on a repeat call.
