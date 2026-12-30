# In-Memory Pub/Sub Message Broker - Interviewer Spec

- **Source:** lld/components/todo_pub_sub_broker.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Topic-based in-memory Pub/Sub broker supporting dot-separated hierarchical topics, single-segment (`*`) and trailing multi-segment (`#`) wildcards.
  - Deterministic delivery in subscription registration order, callback fault isolation, and safe unsubscription during delivery.
  - Operations: `subscribe`, `unsubscribe`, `publish`, and `get_subscriber_count`.
- **Out of scope:**
  - Consumer groups (competing consumers), async per-subscriber bounded queues with overflow policies, and thread safety (save for follow-up wrenches).
  - Message persistence, replay/offsets, or network transport.

## Opening Prompt (Given Upfront)

Design and implement an in-memory topic-based Pub/Sub message broker. Subscribers register callbacks against dot-separated topic patterns that can include wildcards, and publishers publish payloads to concrete topics. Delivery should be ordered, resilient to a failing subscriber callback, and safe if a callback unsubscribes while handling a message. Clarify wildcard semantics, validation rules, and delivery guarantees before designing your broker.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Topics and subscription patterns are dot-separated sequences of non-empty segments (e.g., `"orders.us.created"`).
  - Published messages are wrapped in a frozen dataclass `Message(topic: str, payload: object)` passed to each matching callback.
  - `subscribe` returns a unique string `subscription_id` that callers pass to `unsubscribe`.
  - `publish` returns a frozen dataclass `PublishResult(delivered: int, failed: int)`.
- **Core Business Rules & Limits**
  - Wildcard syntax in subscription patterns:
    - `"*"`: matches any single segment (e.g., `"orders.*.created"` matches `"orders.us.created"`, NOT `"orders.created"` and NOT `"orders.us.west.created"`).
    - `"#"`: allowed ONLY as the final segment; matches zero or more remaining segments (e.g., `"orders.#"` matches `"orders"`, `"orders.created"`, and `"orders.us.created"`; `"#"` matches every valid topic).
  - Published topics must be concrete: they must NOT contain `"*"` or `"#"`.
  - `publish(topic, payload)` invokes every matching active subscriber's callback synchronously in subscription registration order (even across different matching patterns).
  - Fault isolation: if a subscriber callback raises any exception, catch and isolate it so remaining matching subscribers still run; increment `failed` for each raised callback and `delivered` for each callback that returns normally.
  - Re-entrancy safety: if a callback calls `unsubscribe()` during `publish()`, delivery must remain safe (no runtime iteration error) and the unsubscribed callback will not receive future publishes.
  - Multiple subscriptions may register for the exact same pattern; each receives its own unique `subscription_id` and its own delivery.
  - `get_subscriber_count(pattern=None)` returns total active subscriptions when `pattern is None`, or the count of active subscriptions registered under that exact `pattern` string (without wildcard expansion).
- **Exact Boundaries & Edge Cases**
  - Invalid patterns raising `ValueError` in `subscribe`: empty string `""`, `"."`, leading dot `".orders"`, trailing dot `"orders."`, consecutive dots `"orders..created"`, or `"#"` anywhere before the final segment (`"#.orders"`, `"a.#.b"`).
  - Invalid topics raising `ValueError` in `publish`: empty string, leading/trailing/consecutive dots, or any segment equal to `"*"` or `"#"` (e.g., `"orders.*"`, `"orders.#"`, `"*"`).
  - `unsubscribe(subscription_id)` returns `True` if the subscription was active and removed, `False` if unknown or already unsubscribed.
  - `"orders.#"` MUST match `"orders"` (zero trailing segments) as well as `"orders.a"` and `"orders.a.b"`.
  - Publishing to a topic with zero matching subscribers is valid and returns `PublishResult(delivered=0, failed=0)`.
- **API, Return Values & Error Contracts**
  - `Message(topic: str, payload: object)` (frozen dataclass).
  - `PublishResult(delivered: int, failed: int)` (frozen dataclass).
  - `PubSubBroker()`: creates an empty broker.
  - `subscribe(pattern: str, callback: Callable[[Message], None]) -> str`: raises `ValueError` on invalid pattern; returns unique `subscription_id`.
  - `unsubscribe(subscription_id: str) -> bool`: returns `True` if removed, `False` otherwise.
  - `publish(topic: str, payload: object) -> PublishResult`: raises `ValueError` on invalid topic; returns `PublishResult(delivered, failed)`.
  - `get_subscriber_count(pattern: str | None = None) -> int`: returns active subscriber count.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory, synchronous delivery, no clock or persistence.
  - Single-threaded baseline; concurrency and async queues are follow-ups.
- **Scale & Non-Functional Targets**
  - Matching should scale efficiently with topic depth rather than scanning every unrelated subscription linearly when topic hierarchies grow large.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Subscription matching index:** If asked whether to store subscriptions in a flat list vs. a segment trie (`literal`, `*`, `#` branches), bounce back: ask how each handles matching latency as subscriptions grow and how registration order is preserved across different matching branches.
- **Re-entrant `unsubscribe` semantics when subscriber A unsubscribes subscriber B mid-publish:** Ask whether taking a snapshot of matched subscribers before invoking callbacks vs. checking liveness before each callback is preferable, and what tradeoffs each has.
- **Subscription ID generation:** Ask whether sequential monotonic IDs (which also double as registration order) vs. UUIDs are cleaner for preserving global registration order across wildcard matches.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Consumer groups):** "Multiple worker instances subscribe to `orders.#` under the same `group_id='billing'`. Each published message must still fan out to every distinct group and ungrouped subscriber, but within a group it must go to at most one subscriber (round-robin). How do you extend your model and handle a subscriber unsubscribing mid-rotation?"
- **Wrench 2 (Slow subscribers & async backpressure):** "One slow subscriber callback blocks for 5 seconds and stalls fast subscribers on the same `publish()`. How would you switch to asynchronous per-subscriber bounded queues with configurable drop-oldest or block overflow policies, and make mutations thread-safe?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace `publish('events.click', 'x')` when three subscribers registered in order on `events.*`, `events.click`, and `events.#`, where the first unsubscribes itself and the second raises `RuntimeError`. What order should they run in, and what should `PublishResult` be?"
- **Level 2 (Constraint/Property):** "Remember two tricky rules: `orders.#` must match `orders` (zero extra segments), and matching callbacks across different patterns must execute in global subscription registration order."
- **Level 3 (Conceptual Pivot):** "Assign each subscription a monotonically increasing registration sequence number. Collect all matching subscriptions via recursive pattern traversal (checking literal, `*`, and `#` children), sort matches by registration sequence, and iterate over that snapshot catching exceptions per callback."
- **Level 4 (Direct Rescue):** "Store a segment trie where each node has `children: dict[str, _Node]` (holding literals and `'*'`), `hash_subs: list[_Sub]` (for `'#'` ending here), and `exact_subs: list[_Sub]`. On `publish`, traverse segments collecting `node.hash_subs` at every prefix (including before the final segment so `orders.#` matches `orders`), sort collected matches by `sub.seq`, and invoke each callback in a `try/except Exception` block."

## Optimal Clarifying Questions (Candidate Checklist)

- **Wildcard syntax and zero-segment `#` rule:** "Does `*` match exactly one segment, and is `#` allowed only as the final segment matching zero or more segments (so `orders.#` also matches `orders`)?" (Default: yes; `#` before the final segment raises `ValueError`.)
- **Topic validation vs. pattern validation:** "Must published topics be concrete with no `*` or `#`, and should empty, leading/trailing-dot, or double-dot strings raise `ValueError`?" (Default: yes.)
- **Delivery ordering across different patterns:** "When a topic matches multiple patterns (e.g., `events.*`, `events.click`, `events.#`), should callbacks fire in global subscription registration order?" (Default: yes.)
- **Fault isolation and re-entrant `unsubscribe`:** "If one callback raises an exception or calls `unsubscribe()` during `publish()`, should remaining subscribers still run and report `PublishResult(delivered, failed)`?" (Default: yes.)
- **Exact-pattern counting and concurrency scope:** "Does `get_subscriber_count(pattern)` count exact pattern registrations without wildcard expansion, and is synchronous single-threaded delivery expected for baseline?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
Message (frozen dataclass)
  - topic: str
  - payload: object

PublishResult (frozen dataclass)
  - delivered: int
  - failed: int

_Sub (internal record)
  - sub_id: str
  - seq: int
  - pattern: str
  - callback: Callable[[Message], None]

_TrieNode (internal node)
  - children: dict[str, _TrieNode]      (literal segments and "*")
  - exact_subs: dict[str, _Sub]
  - hash_subs: dict[str, _Sub]

PubSubBroker
  - _root: _TrieNode
  - _subs: dict[str, tuple[_Sub, dict[str, _Sub]]]
  - _pattern_counts: dict[str, int]
  - _next_seq: int
  --------------------------------
  + subscribe(pattern, callback) -> str
  + unsubscribe(subscription_id) -> bool
  + publish(topic, payload) -> PublishResult
  + get_subscriber_count(pattern=None) -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A single `PubSubBroker` class with a compact segment trie and a flat `_subs` lookup index supports wildcards, O(1) `unsubscribe`, O(1) `get_subscriber_count`, fault isolation, and global registration ordering in ~65 lines.
- Unlike bloated reference implementations that add separate `Topic`, `Publisher`, `Subscriber` ABCs, `PrintSubscriber`, `ExecutorService`, and `PubSubDemo` classes while omitting wildcard routing altogether, Python callables (`Callable[[Message], None]`) keep the API idiomatic and lean.
- Defer consumer groups, per-subscriber async bounded queues, and locking to follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** Segment trie (`_TrieNode`) branching on literal segments and `"*"`, with `hash_subs` at the parent node of a trailing `"#"` and `exact_subs` at terminal nodes; `_subs` maps `subscription_id -> (_Sub, owning_bucket_dict)` for O(1) removal; `_pattern_counts` tracks exact-pattern counts.
- **Invariants:** Every `_Sub` has a strictly increasing `seq`; `publish()` snapshots and sorts matched subscriptions by `seq` before invoking callbacks so re-entrant `unsubscribe()` never mutates a dict during iteration; checking `sub.sub_id in self._subs` before each callback skips subscriptions cancelled mid-publish.
- **Thread safety:** Single-threaded baseline; concurrent callers would guard trie mutations and snapshot collection with a lock, then invoke callbacks outside the lock to prevent deadlocks on re-entrant `unsubscribe`.
- **Complexity:** `subscribe` is O(S) in pattern segments; `unsubscribe` and `get_subscriber_count` are O(1); `publish` is O(visited trie nodes + M log M) for M matched subscribers; space is O(total pattern segments + active subscriptions).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Message:
    topic: str
    payload: object


@dataclass(frozen=True)
class PublishResult:
    delivered: int
    failed: int


@dataclass(frozen=True)
class _Sub:
    sub_id: str
    seq: int
    pattern: str
    callback: Callable[[Message], None]


@dataclass
class _TrieNode:
    children: dict[str, _TrieNode] = field(default_factory=dict)
    exact_subs: dict[str, _Sub] = field(default_factory=dict)
    hash_subs: dict[str, _Sub] = field(default_factory=dict)


class PubSubBroker:
    def __init__(self) -> None:
        self._root = _TrieNode()
        self._subs: dict[str, tuple[_Sub, dict[str, _Sub]]] = {}
        self._pattern_counts: dict[str, int] = {}
        self._next_seq = 0

    @staticmethod
    def _parse_segments(raw: str, *, allow_wildcards: bool) -> list[str]:
        if not raw or raw.startswith(".") or raw.endswith("."):
            raise ValueError("invalid topic or pattern")
        segments = raw.split(".")
        for i, seg in enumerate(segments):
            if not seg:
                raise ValueError("empty segment not allowed")
            if seg == "#":
                if not allow_wildcards or i != len(segments) - 1:
                    raise ValueError("'#' is only allowed as final pattern segment")
            elif seg == "*" and not allow_wildcards:
                raise ValueError("'*' is not allowed in published topics")
        return segments

    def subscribe(self, pattern: str, callback: Callable[[Message], None]) -> str:
        segments = self._parse_segments(pattern, allow_wildcards=True)
        node = self._root
        is_hash = segments[-1] == "#"
        walk = segments[:-1] if is_hash else segments
        for seg in walk:
            node = node.children.setdefault(seg, _TrieNode())
        self._next_seq += 1
        sub_id = f"sub-{self._next_seq}"
        sub = _Sub(sub_id, self._next_seq, pattern, callback)
        bucket = node.hash_subs if is_hash else node.exact_subs
        bucket[sub_id] = sub
        self._subs[sub_id] = (sub, bucket)
        self._pattern_counts[pattern] = self._pattern_counts.get(pattern, 0) + 1
        return sub_id

    def unsubscribe(self, subscription_id: str) -> bool:
        entry = self._subs.pop(subscription_id, None)
        if entry is None:
            return False
        sub, bucket = entry
        bucket.pop(subscription_id, None)
        self._pattern_counts[sub.pattern] -= 1
        if self._pattern_counts[sub.pattern] == 0:
            del self._pattern_counts[sub.pattern]
        return True

    def publish(self, topic: str, payload: object) -> PublishResult:
        segments = self._parse_segments(topic, allow_wildcards=False)
        matched: list[_Sub] = []
        self._collect(self._root, segments, 0, matched)
        matched.sort(key=lambda s: s.seq)
        msg = Message(topic=topic, payload=payload)
        delivered = failed = 0
        for sub in matched:
            if sub.sub_id not in self._subs:
                continue
            try:
                sub.callback(msg)
                delivered += 1
            except Exception:
                failed += 1
        return PublishResult(delivered=delivered, failed=failed)

    def _collect(
        self, node: _TrieNode, segments: list[str], idx: int, out: list[_Sub]
    ) -> None:
        out.extend(node.hash_subs.values())
        if idx == len(segments):
            out.extend(node.exact_subs.values())
            return
        seg = segments[idx]
        if seg in node.children:
            self._collect(node.children[seg], segments, idx + 1, out)
        if "*" in node.children:
            self._collect(node.children["*"], segments, idx + 1, out)

    def get_subscriber_count(self, pattern: str | None = None) -> int:
        if pattern is None:
            return len(self._subs)
        return self._pattern_counts.get(pattern, 0)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_pub_sub_broker`.
- **Pattern and topic validation:** Empty strings, leading/trailing/double dots, mid-pattern `#` (`"#.orders"`, `"a.#.b"`), and wildcards in `publish()` all raise `ValueError`.
- **Exact, `*`, and `#` wildcard matching:** `"orders.*.created"` matches single middle segment only; `"orders.#"` matches `"orders"` (zero trailing segments), `"orders.us.created"`, and `"orders.us.west.created"`; `"#"` matches everything.
- **Registration order across patterns:** Subscribers registered on `"events.*"`, `"events.click"`, and `"events.#"` run in registration order on `"events.click"`.
- **Fault isolation and re-entrant `unsubscribe`:** A callback that unsubscribes itself and a second callback that raises `RuntimeError` still allow the third callback to run, returning `PublishResult(delivered=2, failed=1)` and excluding the unsubscribed callback on the next publish.
- **Subscriber counts:** `get_subscriber_count()` returns total active subscriptions; `get_subscriber_count("orders.#")` counts exact pattern registrations only.
