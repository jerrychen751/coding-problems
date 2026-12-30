"""
Consistent Hash Ring with Virtual Nodes

Design a deterministic consistent hashing ring that maps arbitrary string keys onto a
dynamic set of weighted physical nodes using virtual nodes, supporting replication to
distinct physical hosts.

Public API:

- ConsistentHashRing(vnodes_per_node: int = 100): creates an empty ring where each
  weight-1 physical node owns vnodes_per_node virtual positions. Raises ValueError if
  vnodes_per_node <= 0.
- add_node(node_id: str, weight: int = 1) -> None: adds a physical node with
  vnodes_per_node * weight virtual nodes placed deterministically on the ring. Raises
  ValueError if node_id is empty, already present, or weight <= 0.
- remove_node(node_id: str) -> None: removes node_id and all of its virtual nodes.
  Raises KeyError if node_id is absent.
- get_node(key: str) -> str | None: returns the physical node_id responsible for key
  (first virtual node clockwise from hash(key), wrapping around), or None if the ring
  is empty.
- get_nodes(key: str, count: int) -> list[str]: raises ValueError if count < 0.
  Returns up to min(count, number_of_physical_nodes) distinct physical node_ids in
  clockwise ring order starting from hash(key).
- get_node_count() -> int: returns the number of physical nodes currently on the ring.

Invariants:

- Hashing must be deterministic (do not rely on Python's salted built-in hash()).
- Adding a node only moves keys from existing nodes onto the newly added node; keys
  never move between two unchanged nodes.
- Removing a node only moves keys that belonged to the removed node.

Complexity Targets:

- get_node: O(log V) where V is total virtual nodes.
- add_node / remove_node: O(V) or O(v log V) where v is virtual nodes for that host.

Follow-up Extensions:

1. Implement bounded-load consistent hashing to cap each node at ceil(1.25 * avg_load).
2. Add rack/zone metadata so get_nodes(key, count) spreads replicas across distinct
   failure domains whenever possible.
3. Compare key movement and balance against Jump Consistent Hash.
"""

from __future__ import annotations


class ConsistentHashRing:
    def __init__(self, vnodes_per_node: int = 100) -> None:
        raise NotImplementedError

    def add_node(self, node_id: str, weight: int = 1) -> None:
        raise NotImplementedError

    def remove_node(self, node_id: str) -> None:
        raise NotImplementedError

    def get_node(self, key: str) -> str | None:
        raise NotImplementedError

    def get_nodes(self, key: str, count: int) -> list[str]:
        raise NotImplementedError

    def get_node_count(self) -> int:
        raise NotImplementedError
