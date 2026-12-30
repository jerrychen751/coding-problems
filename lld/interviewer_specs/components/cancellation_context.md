# Hierarchical Cancellation and Deadline Context - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Thread-safe composable cancellation tree (Go `context.Context` style) supporting root context creation, child derivation (`with_cancel`, `with_deadline`, `with_timeout`), manual cancellation with top-down propagation to all descendants, inherited earliest deadline using an injectable monotonic integer-ms clock, `is_cancelled()`, `get_error()`, `get_deadline_ms()`, thread-safe cancel callback registration/unregistration, and detaching finished children from long-lived parents to prevent memory leaks.
- **Out of scope:** Context key-value bags (`WithValue`), cross-process RPC deadline header propagation, async/await task cancellation, and deep integration with custom blocking queues/worker pools (held as a wrench).

## Opening Prompt (Given Upfront)

Design a hierarchical cancellation and deadline context library similar to Go's `context.Context`. Callers should be able to derive child contexts from a parent with manual cancellation or tighter deadlines, check whether a context has been cancelled and why, and register callbacks to react when cancellation occurs. Cancelling a parent must cancel all of its descendants without leaking memory when short-lived child contexts finish under a long-lived parent.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A `Context` represents a node in a cancellation tree; a root context (`Context.background()`) is never cancelled and has no deadline.
  - Derived child contexts can be created via `with_cancel(parent)` -> `(child_ctx, cancel_fn)`, `with_deadline(parent, deadline_ms)` -> `(child_ctx, cancel_fn)`, or `with_timeout(parent, timeout_ms)` -> `(child_ctx, cancel_fn)` (equivalent to `now + timeout_ms`).
  - Standard cancellation error types distinguish manual cancellation (`CancelledError`) from deadline expiry (`DeadlineExceededError`), or custom cause errors if supported.
- **Core Business Rules & Limits**
  - Top-down propagation only: cancelling a parent immediately cancels all active children and transitive descendants; cancelling a child never cancels its parent or siblings.
  - Inherited earliest deadline: if a parent has deadline `T1` and a child requests deadline `T2 >= T1`, the child's effective deadline stays `T1` (a child can only tighten a deadline, never extend it).
  - First-error wins and idempotency: once a context is cancelled (manually or via deadline), its error is immutable; subsequent `cancel()` calls are safe no-ops and do not overwrite the original reason.
  - Memory-leak prevention: calling a child's `cancel_fn()` detaches that child from its parent so a long-lived root context does not accumulate millions of completed short-lived child references.
  - Callbacks (`on_cancel(fn)`): if the context is already cancelled when `on_cancel(fn)` is called, `fn` is invoked immediately (or clearly documented synchronous behavior); if cancelled later, each registered callback fires at most once. Callers can unregister a callback via the returned handle to avoid leaks.
- **Exact Boundaries & Edge Cases**
  - Deadline boundary is half-open: a context with `deadline_ms` is expired whenever `clock() >= deadline_ms`.
  - Creating a child with an already-expired deadline (`deadline_ms <= now`) or from an already-cancelled parent immediately marks the child cancelled with the appropriate error and does not attach it to the parent.
  - `with_timeout(parent, timeout_ms)` raises `ValueError` if `timeout_ms < 0`; `timeout_ms == 0` expires immediately at `now` (`DeadlineExceededError`).
  - `on_cancel(fn)` returns an idempotent unsubscribe callable `() -> None`; calling it after cancellation or multiple times is a safe no-op.
  - Callback exception isolation: an exception raised by one registered cancel callback must not prevent remaining callbacks or child cancellations from running.
  - Re-entrancy: a callback invoked during cancellation may call `ctx.is_cancelled()`, `ctx.get_error()`, or unregister another callback without deadlocking.
- **API, Return Values & Error Contracts**
  - `Context.background(clock=None) -> Context`
  - `with_cancel(parent) -> tuple[Context, Callable[[], None]]`
  - `with_deadline(parent, deadline_ms: int) -> tuple[Context, Callable[[], None]]`
  - `with_timeout(parent, timeout_ms: int) -> tuple[Context, Callable[[], None]]`
  - `ctx.is_cancelled() -> bool`, `ctx.get_error() -> Exception | None`, `ctx.get_deadline_ms() -> int | None`
  - `ctx.on_cancel(callback: Callable[[], None]) -> Callable[[], None]` (returns an unsubscribe/unregister function)
- **Time, Persistence & Concurrency Scope**
  - Deterministic injectable monotonic integer-ms clock (`clock: Callable[[], int] | None = None`, inherited by child contexts from their parent).
  - Real multi-threaded concurrency is in scope: one thread cancelling a parent while another thread derives a child or registers an `on_cancel` callback must never miss propagation or deadlock.
  - Purely in-memory; no persistence.
- **Scale & Non-Functional Targets**
  - Creating a child, checking `is_cancelled()`, registering/unregistering a callback, and detaching a child on `cancel()` should all be O(1) time.
  - Cancelling a subtree with K active descendants should run in O(K) time and release all child and callback references afterward.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Deadline enforcement mechanism: lazy deadline checking on `is_cancelled()`/`get_error()` (deterministic, zero background threads) vs. background timer threads firing `on_cancel` callbacks asynchronously when `deadline_ms` arrives, and the tradeoffs for testing and scalability.
- Locking strategy across parent-child trees: per-context locks with strict parent-to-child (or child-to-parent) lock ordering vs. a single shared tree lock, and how to guarantee deadlock freedom when a parent cancels downward while a child detaches upward.
- Executing `on_cancel` callbacks synchronously inside `cancel()` (outside locks) vs. dispatching them asynchronously, and how synchronous callbacks affect re-entrancy and slow handlers.
- Supporting custom cancellation causes (`cancel(cause=...)`) vs. fixed `CancelledError` / `DeadlineExceededError` types.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Waitable Blocking Integration):** Add `ctx.wait(timeout_ms=None) -> bool` (blocking until cancelled or timeout) and show how a blocking queue's `get(ctx)` or worker pool's `submit(ctx, fn)` integrates with `ctx` so a cancelled parent wakes blocked worker threads promptly without busy-polling.
- **Wrench 2 (Active Deadline Timers + Clock Injection):** If the baseline used lazy deadline checking, require that registered `on_cancel` callbacks fire automatically when a deadline expires even if no thread polls `is_cancelled()`, while still preventing leaked timers when `cancel_fn()` is called early.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens if Thread A calls `parent_cancel()` at the exact same instant Thread B calls `child_cancel()` (which detaches `child` from `parent`). Can your lock acquisition order deadlock?
- **Level 2 (Constraint/Property):** Always invoking user callbacks outside locks and enforcing a single consistent lock acquisition direction (or sharing one lock per tree) prevents both re-entrant callback deadlocks and parent-vs-child AB-BA deadlocks.
- **Level 3 (Conceptual Pivot):** On cancellation, transition state under the lock, snapshot and clear both the children set and callbacks list so cancellation happens once, release the lock, detach from parent, then propagate cancellation to snapshotted children and invoke snapshotted callbacks.
- **Level 4 (Direct Rescue):** Give each `Context` state (`_cancelled`, `_error`, `_deadline_ms`, `_parent`, `_children`, `_callbacks`) protected by a lock (either shared per tree root to eliminate AB-BA deadlock completely, or ordered parent-before-child). When deriving a child, check if parent is already cancelled or `deadline_ms <= now` under the lock before adding `child` to `parent._children`; on `cancel(err)`, set `_cancelled = True`, `_error = err`, pop `_children` and `_callbacks`, remove `self` from `_parent._children`, release lock, then recursively cancel children and run callbacks in `try/except`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Deadline check model:** "Should deadlines be checked lazily on `is_cancelled()`/`get_error()` using an injectable integer-ms clock, or do we also need background timer threads to push deadline callbacks?" (Default assumption: lazy deadline check with injectable clock in baseline; active timers as follow-up.)
- **2. Deadline inheritance rule:** "If a parent has deadline `T1` and a child asks for a later `T2 > T1`, does the child inherit `T1`?" (Default assumption: yes, `effective_deadline = min(parent.deadline, requested)`.)
- **3. Memory-leak detachment:** "When a child's `cancel_fn()` is called, must it detach itself from its parent immediately so long-lived root contexts never retain finished children?" (Default assumption: yes, and never attach children that are already cancelled/expired on creation.)
- **4. First-error-wins and idempotency:** "Once cancelled (manually or via deadline), should subsequent `cancel()` calls be no-ops preserving the first error?" (Default assumption: yes.)
- **5. Callback safety and re-entrancy:** "If an `on_cancel` callback throws an exception or calls back into `ctx.is_cancelled()`/`unsubscribe()`, must it avoid deadlocking and avoid skipping other callbacks?" (Default assumption: yes, run callbacks outside the lock and isolate exceptions.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
CancelledError / DeadlineExceededError (Exceptions)

Context
  +-- _lock: threading.Lock         (shared across one context tree)
  +-- _clock: Callable[[], int]
  +-- _parent: Context | None
  +-- _deadline_ms: int | None
  +-- _error: Exception | None
  +-- _children: set[Context]
  +-- _callbacks: dict[int, Callable[[], None]]
  +-- background(clock=None) -> Context
  +-- is_cancelled() -> bool
  +-- get_error() -> Exception | None
  +-- get_deadline_ms() -> int | None
  +-- on_cancel(cb) -> Callable[[], None]

Module helpers:
  with_cancel(parent) -> tuple[Context, Callable[[], None]]
  with_deadline(parent, deadline_ms) -> tuple[Context, Callable[[], None]]
  with_timeout(parent, timeout_ms) -> tuple[Context, Callable[[], None]]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Shares one `threading.Lock` per context tree (rooted at `Context.background()`) instead of per-node locks, completely eliminating parent-cancel vs. child-detach AB-BA deadlocks in ~50 lines.
- Uses lazy deadline checks driven by an injectable monotonic integer-ms clock instead of spawning one `threading.Timer` thread per derived context.
- Omits `WithValue` key-value bags and RPC wire-header serialization.

### Data Structures, Invariants & Complexity

- **Backing structures:** Tree nodes with `_children: set[Context]` and `_callbacks: dict[int, Callable[[], None]]`, guarded by a single tree-wide `threading.Lock`.
- **Key invariants:**
  - Every node's `_deadline_ms <= _parent._deadline_ms` whenever both are set.
  - Once `_error` is non-`None`, it never changes, `_children` and `_callbacks` are empty, and `self` is detached from `_parent._children`.
  - User callbacks ALWAYS execute outside `self._lock` so re-entrant calls to `is_cancelled()`, `get_error()`, or `unsubscribe()` never deadlock.
  - `on_cancel(cb)` on an already-cancelled context invokes `cb()` immediately outside the lock and returns a no-op unsubscribe handle.
- **Complexity:** O(1) for `with_cancel`, `with_deadline`, `is_cancelled`, `on_cancel`, and unsubscribe; O(K + C) for cancelling a subtree with K active descendants and C callbacks.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import threading
import time
from collections.abc import Callable


class CancelledError(Exception):
    pass


class DeadlineExceededError(CancelledError):
    pass


class Context:
    def __init__(self, lock: threading.Lock, clock: Callable[[], int], parent: Context | None = None, deadline_ms: int | None = None) -> None:
        self._lock = lock
        self._clock = clock
        self._parent = parent
        self._deadline_ms = deadline_ms
        self._error: Exception | None = None
        self._children: set[Context] = set()
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._next_cb_id = 1

    @classmethod
    def background(cls, clock: Callable[[], int] | None = None) -> Context:
        return cls(threading.Lock(), clock or (lambda: time.monotonic_ns() // 1_000_000))

    def _collect_cancel_locked(self, err: Exception, cbs: list[Callable[[], None]], detach: bool) -> None:
        if self._error is not None:
            return
        self._error = err
        if detach and self._parent is not None:
            self._parent._children.discard(self)
            self._parent = None
        cbs.extend(self._callbacks.values())
        self._callbacks.clear()
        children = list(self._children)
        self._children.clear()
        for child in children:
            child._parent = None
            child._collect_cancel_locked(err, cbs, detach=False)

    def _cancel(self, err: Exception) -> None:
        cbs: list[Callable[[], None]] = []
        with self._lock:
            self._collect_cancel_locked(err, cbs, detach=True)
        for cb in cbs:
            try:
                cb()
            except Exception:
                continue

    def _check_deadline(self) -> None:
        if self._deadline_ms is not None and self._clock() >= self._deadline_ms:
            self._cancel(DeadlineExceededError("deadline exceeded"))

    def is_cancelled(self) -> bool:
        self._check_deadline()
        with self._lock:
            return self._error is not None

    def get_error(self) -> Exception | None:
        self._check_deadline()
        with self._lock:
            return self._error

    def get_deadline_ms(self) -> int | None:
        return self._deadline_ms

    def on_cancel(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._check_deadline()
        run_now = False
        with self._lock:
            if self._error is not None:
                run_now = True
            else:
                cb_id = self._next_cb_id
                self._next_cb_id += 1
                self._callbacks[cb_id] = callback
        if run_now:
            try:
                callback()
            except Exception:
                pass
            return lambda: None

        def unsubscribe() -> None:
            with self._lock:
                self._callbacks.pop(cb_id, None)

        return unsubscribe


def with_deadline(parent: Context, deadline_ms: int | None) -> tuple[Context, Callable[[], None]]:
    eff = parent._deadline_ms if deadline_ms is None else (deadline_ms if parent._deadline_ms is None else min(parent._deadline_ms, deadline_ms))
    child = Context(parent._lock, parent._clock, parent=parent, deadline_ms=eff)
    with parent._lock:
        if parent._error is not None:
            child._error = parent._error
            child._parent = None
        elif eff is not None and parent._clock() >= eff:
            child._error = DeadlineExceededError("deadline exceeded")
            child._parent = None
        else:
            parent._children.add(child)
    return child, lambda: child._cancel(CancelledError("context cancelled"))


def with_cancel(parent: Context) -> tuple[Context, Callable[[], None]]:
    return with_deadline(parent, None)


def with_timeout(parent: Context, timeout_ms: int) -> tuple[Context, Callable[[], None]]:
    if timeout_ms < 0:
        raise ValueError("timeout_ms must be non-negative")
    return with_deadline(parent, parent._clock() + timeout_ms)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Top-down propagation without sibling/parent bleed:** Derive `child_a` and `child_b` from `parent`, and `grandchild` from `child_a`; cancel `child_a` and assert `grandchild` is cancelled while `parent` and `child_b` remain active.
- **2. Earliest deadline inheritance and boundary:** Create `parent` with deadline `t=100`, derive `child` requesting deadline `t=500`; assert `child.get_deadline_ms() == 100`, active at `t=99`, and `DeadlineExceededError` at `t=100`.
- **3. Child detachment prevents parent memory leak:** Derive and immediately cancel 1,000 short-lived children under a root context; assert `len(root._children) == 0`.
- **4. Callback isolation, unsubscribe, and immediate fire on already-cancelled context:** Register a throwing callback, an unsubscribed callback, and a healthy callback; cancel and assert the healthy callback ran once, the unsubscribed callback never ran, and registering a new callback post-cancel runs immediately.
- **5. Concurrent parent cancel vs. child cancel:** Run 50 threads racing `parent_cancel()` against `child_cancel()` and `on_cancel()` across nested subtrees; assert zero deadlocks and every callback executes at most once.
