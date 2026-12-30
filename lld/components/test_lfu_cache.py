from __future__ import annotations

import unittest

if __package__:
    try:
        from .lfu_cache import LFUCache  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.lfu_cache":
            raise
        from .todo_lfu_cache import LFUCache  # pyright: ignore[reportMissingImports]
else:
    try:
        from lfu_cache import LFUCache  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "lfu_cache":
            raise
        from todo_lfu_cache import LFUCache  # pyright: ignore[reportMissingImports]


class TestLFUCache(unittest.TestCase):
    def test_invalid_capacity_raises(self) -> None:
        for bad_capacity in (0, -1, -5):
            with self.assertRaises(ValueError):
                LFUCache[str, int](bad_capacity)

    def test_evicts_least_frequent_and_breaks_ties_by_lru(self) -> None:
        cache = LFUCache[str, int](2)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get_frequency("a"), 2)
        self.assertEqual(cache.get_frequency("b"), 1)

        cache.put("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("c"), 3)
        self.assertEqual(cache.get_frequency("c"), 2)

        # Both "a" and "c" have frequency 2; "a" is less recently used than "c"
        cache.put("d", 4)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(cache.get("c"), 3)
        self.assertEqual(cache.get("d"), 4)

    def test_updating_existing_key_increments_frequency_and_recency(self) -> None:
        cache = LFUCache[str, int](2)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("a", 10)
        self.assertEqual(cache.get_frequency("a"), 2)

        cache.put("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 10)

    def test_delete_sole_min_frequency_key_preserves_eviction_correctness(self) -> None:
        cache = LFUCache[str, int](3)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("c", 3)

        cache.get("a")
        cache.get("a")  # freq("a") == 3
        cache.get("b")  # freq("b") == 2
        # freq("c") == 1 is the sole minimum-frequency key

        self.assertTrue(cache.delete("c"))
        self.assertFalse(cache.delete("c"))
        self.assertIsNone(cache.get_frequency("c"))
        self.assertEqual(len(cache), 2)

        # Fill back to capacity with a freq-2 key, then trigger eviction
        cache.put("d", 4)
        cache.get("d")  # freq("d") == 2, more recent than "b"
        cache.put("e", 5)  # must evict "b" (freq 2, LRU), not "a" (freq 3) or "d" (freq 2, MRU)

        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("d"), 4)
        self.assertEqual(cache.get("e"), 5)

    def test_reinserted_deleted_key_starts_at_frequency_one(self) -> None:
        cache = LFUCache[str, int](2)
        cache.put("a", 1)
        cache.get("a")
        cache.get("a")
        self.assertEqual(cache.get_frequency("a"), 3)

        self.assertTrue(cache.delete("a"))
        cache.put("a", 100)
        self.assertEqual(cache.get_frequency("a"), 1)
        self.assertEqual(cache.get("a"), 100)

    def test_capacity_one(self) -> None:
        cache = LFUCache[int, str](1)
        cache.put(1, "one")
        self.assertEqual(cache.get(1), "one")
        cache.put(2, "two")
        self.assertIsNone(cache.get(1))
        self.assertEqual(cache.get(2), "two")
        self.assertEqual(len(cache), 1)


if __name__ == "__main__":
    unittest.main()
