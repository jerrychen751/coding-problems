from __future__ import annotations

import unittest

if __package__:
    try:
        from .lru_cache import CacheStats, LRUCache  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.lru_cache":
            raise
        from .todo_lru_cache import CacheStats, LRUCache  # pyright: ignore[reportMissingImports]
else:
    try:
        from lru_cache import CacheStats, LRUCache  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "lru_cache":
            raise
        from todo_lru_cache import CacheStats, LRUCache  # pyright: ignore[reportMissingImports]


class TestLRUCache(unittest.TestCase):
    def test_invalid_capacity_raises(self) -> None:
        for bad_capacity in (0, -1, -100):
            with self.assertRaises(ValueError):
                LRUCache[str, int](bad_capacity)

    def test_basic_put_get_and_eviction(self) -> None:
        cache = LRUCache[str, int](2)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)

        cache.put("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("c"), 3)
        self.assertEqual(len(cache), 2)

    def test_update_existing_key_refreshes_recency_without_eviction(self) -> None:
        cache = LRUCache[str, int](2)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("a", 10)
        cache.put("c", 3)

        self.assertEqual(cache.get("a"), 10)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("c"), 3)
        self.assertEqual(cache.get_stats().evictions, 1)

    def test_peek_does_not_refresh_recency_or_change_stats(self) -> None:
        cache = LRUCache[str, int](2)
        cache.put("a", 1)
        cache.put("b", 2)

        self.assertEqual(cache.peek("a"), 1)
        self.assertIsNone(cache.peek("missing"))
        self.assertEqual(
            cache.get_stats(),
            CacheStats(hits=0, misses=0, evictions=0, size=2, capacity=2),
        )

        # Because peek did not touch "a", "a" remains the least recently used entry
        cache.put("c", 3)
        self.assertIsNone(cache.peek("a"))
        self.assertEqual(cache.peek("b"), 2)
        self.assertEqual(cache.peek("c"), 3)

    def test_delete_does_not_count_as_eviction(self) -> None:
        cache = LRUCache[str, int](2)
        cache.put("a", 1)
        cache.put("b", 2)

        self.assertTrue(cache.delete("a"))
        self.assertFalse(cache.delete("a"))
        self.assertEqual(len(cache), 1)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(
            cache.get_stats(),
            CacheStats(hits=0, misses=1, evictions=0, size=1, capacity=2),
        )

    def test_resize_shrink_and_grow(self) -> None:
        cache = LRUCache[str, int](4)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("c", 3)
        cache.put("d", 4)
        self.assertEqual(cache.get("a"), 1)

        with self.assertRaises(ValueError):
            cache.resize(0)
        with self.assertRaises(ValueError):
            cache.resize(-2)

        cache.resize(2)
        self.assertEqual(len(cache), 2)
        self.assertIsNone(cache.peek("b"))
        self.assertIsNone(cache.peek("c"))
        self.assertEqual(cache.peek("d"), 4)
        self.assertEqual(cache.peek("a"), 1)
        self.assertEqual(
            cache.get_stats(),
            CacheStats(hits=1, misses=0, evictions=2, size=2, capacity=2),
        )

        cache.resize(3)
        cache.put("e", 5)
        self.assertEqual(len(cache), 3)
        self.assertEqual(cache.get_stats().evictions, 2)
        self.assertEqual(cache.get_stats().capacity, 3)

    def test_capacity_one(self) -> None:
        cache = LRUCache[str, str](1)
        cache.put("k1", "v1")
        cache.put("k2", "v2")
        self.assertIsNone(cache.get("k1"))
        self.assertEqual(cache.get("k2"), "v2")
        self.assertEqual(cache.get_stats().evictions, 1)


if __name__ == "__main__":
    unittest.main()
