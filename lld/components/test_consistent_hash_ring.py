from __future__ import annotations

from collections import Counter
import unittest

if __package__:
    try:
        from .consistent_hash_ring import ConsistentHashRing  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.consistent_hash_ring":
            raise
        from .todo_consistent_hash_ring import ConsistentHashRing  # pyright: ignore[reportMissingImports]
else:
    try:
        from consistent_hash_ring import ConsistentHashRing  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "consistent_hash_ring":
            raise
        from todo_consistent_hash_ring import ConsistentHashRing  # pyright: ignore[reportMissingImports]


class TestConsistentHashRing(unittest.TestCase):
    def test_validation_and_empty_ring(self) -> None:
        with self.assertRaises(ValueError):
            ConsistentHashRing(0)
        with self.assertRaises(ValueError):
            ConsistentHashRing(-10)

        ring = ConsistentHashRing(vnodes_per_node=50)
        self.assertEqual(ring.get_node_count(), 0)
        self.assertIsNone(ring.get_node("user:1"))
        self.assertEqual(ring.get_nodes("user:1", 3), [])

        with self.assertRaises(ValueError):
            ring.get_nodes("user:1", -1)
        with self.assertRaises(ValueError):
            ring.add_node("", weight=1)
        with self.assertRaises(ValueError):
            ring.add_node("n1", weight=0)
        with self.assertRaises(KeyError):
            ring.remove_node("n1")

        ring.add_node("n1")
        with self.assertRaises(ValueError):
            ring.add_node("n1")

    def test_distinct_replicas_and_count_capping(self) -> None:
        ring = ConsistentHashRing(vnodes_per_node=80)
        ring.add_node("node-a")
        ring.add_node("node-b")
        ring.add_node("node-c")

        for i in range(50):
            key = f"item:{i}"
            primary = ring.get_node(key)
            replicas = ring.get_nodes(key, 3)
            self.assertEqual(len(replicas), 3)
            self.assertEqual(len(set(replicas)), 3)
            self.assertEqual(replicas[0], primary)
            self.assertEqual(ring.get_nodes(key, 10), replicas)
            self.assertEqual(ring.get_nodes(key, 0), [])

    def test_minimal_key_movement_on_add_and_remove(self) -> None:
        ring = ConsistentHashRing(vnodes_per_node=100)
        for node in ("n1", "n2", "n3"):
            ring.add_node(node)

        keys = [f"key-{i}" for i in range(1000)]
        before_add = {k: ring.get_node(k) for k in keys}

        ring.add_node("n4")
        self.assertEqual(ring.get_node_count(), 4)
        after_add = {k: ring.get_node(k) for k in keys}

        moved_on_add = [k for k in keys if before_add[k] != after_add[k]]
        # Every remapped key must move exclusively to the newly added node
        for k in moved_on_add:
            self.assertEqual(after_add[k], "n4")
        self.assertGreater(len(moved_on_add), 100)
        self.assertLess(len(moved_on_add), 450)

        ring.remove_node("n2")
        self.assertEqual(ring.get_node_count(), 3)
        after_remove = {k: ring.get_node(k) for k in keys}

        for k in keys:
            if after_add[k] != "n2":
                self.assertEqual(after_remove[k], after_add[k])
            else:
                self.assertNotEqual(after_remove[k], "n2")
                self.assertIsNotNone(after_remove[k])

    def test_weighted_distribution(self) -> None:
        ring = ConsistentHashRing(vnodes_per_node=100)
        ring.add_node("light", weight=1)
        ring.add_node("heavy", weight=3)

        counts = Counter(ring.get_node(f"req-{i}") for i in range(2000))
        # Expect roughly 75% on heavy, allow generous margin for any hash function
        self.assertGreater(counts["heavy"], counts["light"] * 2)


if __name__ == "__main__":
    unittest.main()
