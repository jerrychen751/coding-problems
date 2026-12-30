# Consistent Hash Ring - Interviewer Spec

- **Source:** lld/components/todo_consistent_hash_ring.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Deterministic consistent hashing ring mapping arbitrary string keys onto a dynamic set of weighted physical nodes using virtual nodes.
  - Operations: `add_node`, `remove_node`, `get_node`, `get_nodes` (distinct physical replicas), and `get_node_count`.
  - Minimal key movement invariants on node add/remove and O(log V) key lookup.
- **Out of scope:**
  - Bounded-load consistent hashing (`ceil(1.25 * avg_load)`), rack/zone failure-domain awareness, and Jump Consistent Hash comparison (save for follow-up wrenches).
  - Network rebalancing, data migration, persistence, or concurrency locking.

## Opening Prompt (Given Upfront)

Design and implement a deterministic consistent hashing ring that maps arbitrary string keys onto a dynamic set of weighted physical nodes using virtual nodes. Callers need to add and remove physical nodes, look up the primary node for a key, and look up multiple distinct physical nodes for replication. Clarify any hashing, replication, or error requirements before designing the ring.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Physical nodes are identified by non-empty string IDs (`node_id: str`), each with a positive integer `weight` (default 1).
  - The ring is configured with `vnodes_per_node: int = 100`. A physical node with weight `w` owns `vnodes_per_node * w` virtual positions on the ring.
  - Keys are arbitrary strings (`key: str`).
- **Core Business Rules & Limits**
  - Hashing must be deterministic across runs and processes (do NOT use Python's salted built-in `hash()`).
  - `get_node(key)` returns the `node_id` of the first virtual node clockwise from `hash(key)` on the ring (wrapping around to the smallest ring position if `hash(key)` is greater than all virtual node positions). Returns `None` if the ring is empty.
  - `get_nodes(key, count)` walks clockwise starting from `hash(key)` (wrapping around) and returns up to `min(count, number_of_physical_nodes)` DISTINCT physical `node_id`s in clockwise discovery order. The first element matches `get_node(key)` whenever `count >= 1` and the ring is non-empty.
  - Minimal key movement invariant: adding a node must ONLY move keys from existing nodes onto the newly added node (never between two unchanged nodes); removing a node must ONLY move keys that previously belonged to the removed node.
  - Weighted balance: a node with weight 3 should receive roughly 3x the keys of a node with weight 1 (with sufficient virtual nodes).
- **Exact Boundaries & Edge Cases**
  - `vnodes_per_node <= 0` in the constructor raises `ValueError`.
  - Empty `node_id`, duplicate `node_id`, or `weight <= 0` in `add_node` raises `ValueError`.
  - Removing a `node_id` that is not present raises `KeyError`.
  - `get_nodes(key, count)` raises `ValueError` if `count < 0`.
  - `get_nodes(key, 0)` returns `[]`.
  - `get_nodes(key, count)` when `count` exceeds the number of physical nodes caps cleanly at all physical nodes without duplicates or infinite loops.
  - Empty ring: `get_node_count()` returns `0`, `get_node(key)` returns `None`, and `get_nodes(key, count)` (for `count >= 0`) returns `[]`.
  - Hash collisions between virtual node positions (if any occur) must not break deterministic ownership or duplicate physical nodes in `get_nodes`, and removing a node must cleanly remove all of its virtual positions without accidentally deleting another node's position.
- **API, Return Values & Error Contracts**
  - `ConsistentHashRing(vnodes_per_node: int = 100)`: raises `ValueError` if `vnodes_per_node <= 0`.
  - `add_node(node_id: str, weight: int = 1) -> None`: raises `ValueError` if `node_id == ""`, already present, or `weight <= 0`.
  - `remove_node(node_id: str) -> None`: raises `KeyError` if absent.
  - `get_node(key: str) -> str | None`: returns physical `node_id` or `None`.
  - `get_nodes(key: str, count: int) -> list[str]`: raises `ValueError` if `count < 0`; returns list of distinct physical `node_id`s.
  - `get_node_count() -> int`: returns integer count of physical nodes currently on the ring.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no clock or persistence required.
  - Single-threaded baseline; concurrency is out of scope for the baseline.
- **Scale & Non-Functional Targets**
  - `get_node`: O(log V) time, where V is the total number of virtual nodes on the ring.
  - `add_node` and `remove_node`: O(V) or O(v log V) time, where v is the number of virtual nodes for that physical node.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Ring storage structure:** If asked whether to use a sorted array with binary search (`bisect`) vs. a balanced BST / skip list, bounce back: ask what the lookup vs. mutation complexity tradeoffs are when node membership changes infrequently compared to key lookups.
- **Deterministic hash function and virtual node key format:** If asked which hash algorithm to use (MD5, SHA-256, SHA-1, FNV-1a, Murmur) or how to format virtual node labels (e.g., `f"{node_id}#{i}"`), bounce back: ask what properties they need (uniformity, bit width, determinism across runs, avoiding prefix collisions between node IDs).
- **Virtual node hash collision policy:** Ask how they handle two virtual nodes hashing to the exact same ring point (rehash/probe vs. deterministic tie-break on `(hash_pos, node_id)`).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Hot keys & bounded load):** "One hot shard is receiving 4x average traffic even with 100 virtual nodes. How would you implement bounded-load consistent hashing that caps each node at `ceil(1.25 * avg_load)` while preserving deterministic routing as much as possible?"
- **Wrench 2 (Failure-domain-aware replication):** "Nodes now carry rack/zone metadata (`add_node(node_id, weight=1, zone='us-east-1a')`). Update `get_nodes(key, count)` so replicas are placed on distinct zones whenever enough zones exist, falling back gracefully when `count` exceeds the number of distinct zones."

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens to `get_nodes(key, 3)` if the next three virtual nodes clockwise from `hash(key)` all belong to the same physical host `node-a`, or if `count` is 10 when only 3 physical nodes exist."
- **Level 2 (Constraint/Property):** "Why does Python's built-in `hash()` violate the determinism requirement, and what property guarantees that adding a fourth node moves keys ONLY onto that fourth node?"
- **Level 3 (Conceptual Pivot):** "Map both virtual node labels and lookup keys into the same deterministic integer hash space using a cryptographic or fixed-seed hash, keep virtual node positions sorted for O(log V) clockwise search with wrap-around, and track a `seen` set of physical nodes while walking clockwise for replicas."
- **Level 4 (Direct Rescue):** "Hash strings deterministically with `int.from_bytes(hashlib.sha256(s.encode()).digest()[:8], 'big')`. Store sorted ring positions in parallel arrays (or sorted list of `(pos, node_id)`) plus a `dict[str, list[int]]` of node -> positions. Use `bisect_left` with modulo wrap-around for `get_node`, and walk forward modulo `len(ring)` collecting unseen `node_id`s until `len(result) == min(count, len(nodes))`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Deterministic hashing requirement:** "Must hashing be deterministic across processes and runs rather than using Python's salted built-in `hash()`?" (Default: yes, use SHA-256 or MD5 truncated to an integer.)
- **Virtual node weighting:** "If a physical node has `weight = w`, does it receive `vnodes_per_node * w` virtual positions on the ring?" (Default: yes.)
- **Replica deduplication and capping in `get_nodes`:** "Should `get_nodes(key, count)` return distinct physical nodes in clockwise order, capping at total physical nodes when `count` is larger?" (Default: yes; `count == 0` returns `[]`, `count < 0` raises `ValueError`.)
- **Empty ring and error semantics:** "Should an empty ring return `None` / `[]`, while invalid `vnodes_per_node`, empty/duplicate `node_id`, or `weight <= 0` raise `ValueError` and removing an absent node raises `KeyError`?" (Default: yes.)
- **Mutation vs. lookup complexity:** "Are reads (`get_node`) much more frequent than topology changes (`add_node`/`remove_node`), making O(log V) lookups over a sorted array ideal?" (Default: yes; O(log V) lookup, O(V) or O(v log V) add/remove.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ConsistentHashRing
  - _vnodes_per_node: int
  - _ring: list[tuple[int, str]]       (sorted by (hash_pos, node_id))
  - _node_vnodes: dict[str, set[tuple[int, str]]]   (node_id -> owned entries)
  --------------------------------
  + add_node(node_id, weight=1) -> None
  + remove_node(node_id) -> None
  + get_node(key) -> str | None
  + get_nodes(key, count) -> list[str]
  + get_node_count() -> int
  - _hash(value) -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A sorted `list[tuple[int, str]]` searched with `bisect_left` gives clean O(log V) lookups and deterministic collision tie-breaking without implementing a custom Red-Black tree or skip list in 45 minutes.
- Storing `(hash_pos, node_id)` tuples ensures that even on an unlikely hash collision, removing one node never deletes another node's virtual position and `get_nodes` stays deterministic.
- Skip abstract `HashFunctionStrategy` hierarchies, rack/zone placement policies, and bounded-load state until follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_ring: list[tuple[int, str]]` sorted ascending by `(hash_pos, node_id)`; `_node_vnodes: dict[str, set[tuple[int, str]]]` tracks registered physical nodes and their exact virtual entries.
- **Invariants:** `_ring` is strictly sorted; `len(_node_vnodes)` equals physical node count; every virtual entry in `_ring` belongs to an active key in `_node_vnodes`; hashing uses SHA-256 over UTF-8 bytes (`f"{node_id}#{i}"`) so positions are deterministic across runs.
- **Thread safety:** Single-threaded baseline; read-heavy concurrent access can use a read-write lock or copy-on-write ring swap on topology updates.
- **Complexity:** `get_node` is O(log V); `get_nodes(key, count)` is O(log V + steps to collect distinct nodes); `add_node` is O(V + v log v) (or O(v log V) with tree); `remove_node` is O(V) filtering; space is O(V).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from bisect import bisect_left
import hashlib


class ConsistentHashRing:
    def __init__(self, vnodes_per_node: int = 100) -> None:
        if vnodes_per_node <= 0:
            raise ValueError("vnodes_per_node must be positive")
        self._vnodes_per_node = vnodes_per_node
        self._ring: list[tuple[int, str]] = []
        self._node_vnodes: dict[str, set[tuple[int, str]]] = {}

    @staticmethod
    def _hash(value: str) -> int:
        digest = hashlib.sha256(value.encode("utf-8")).digest()
        return int.from_bytes(digest[:8], "big")

    def add_node(self, node_id: str, weight: int = 1) -> None:
        if not node_id or weight <= 0 or node_id in self._node_vnodes:
            raise ValueError("invalid or duplicate node_id or non-positive weight")
        entries = {
            (self._hash(f"{node_id}#{i}"), node_id)
            for i in range(self._vnodes_per_node * weight)
        }
        self._node_vnodes[node_id] = entries
        self._ring.extend(entries)
        self._ring.sort()

    def remove_node(self, node_id: str) -> None:
        entries = self._node_vnodes.pop(node_id, None)
        if entries is None:
            raise KeyError(node_id)
        self._ring = [item for item in self._ring if item not in entries]

    def get_node(self, key: str) -> str | None:
        if not self._ring:
            return None
        idx = bisect_left(self._ring, (self._hash(key), ""))
        return self._ring[idx % len(self._ring)][1]

    def get_nodes(self, key: str, count: int) -> list[str]:
        if count < 0:
            raise ValueError("count must be non-negative")
        target = min(count, len(self._node_vnodes))
        if target == 0:
            return []
        idx = bisect_left(self._ring, (self._hash(key), ""))
        result: list[str] = []
        seen: set[str] = set()
        ring_len = len(self._ring)
        for offset in range(ring_len):
            node_id = self._ring[(idx + offset) % ring_len][1]
            if node_id not in seen:
                seen.add(node_id)
                result.append(node_id)
                if len(result) == target:
                    break
        return result

    def get_node_count(self) -> int:
        return len(self._node_vnodes)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_consistent_hash_ring`.
- **Validation and empty ring:** Non-positive `vnodes_per_node`, empty/duplicate `node_id`, `weight <= 0`, and `count < 0` raise `ValueError`; removing a missing node raises `KeyError`; empty ring returns `None` and `[]`.
- **Distinct replicas and count capping:** `get_nodes(key, 3)` returns 3 unique physical nodes starting with `get_node(key)`; `count=10` caps at physical node count; `count=0` returns `[]`.
- **Minimal key movement on add:** Adding `"n4"` moves keys strictly from existing nodes onto `"n4"` (never between unchanged nodes).
- **Minimal key movement on remove:** Removing `"n2"` only remaps keys previously owned by `"n2"`; all other keys stay pinned to their existing nodes.
- **Weighted balance:** A weight-3 node captures roughly 3x the keys of a weight-1 node over 2,000 test keys.
