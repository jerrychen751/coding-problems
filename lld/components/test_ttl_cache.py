from __future__ import annotations

import unittest

if __package__:
    try:
        from .ttl_cache import TTLCache  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.ttl_cache":
            raise
        from .todo_ttl_cache import TTLCache  # pyright: ignore[reportMissingImports]
else:
    try:
        from ttl_cache import TTLCache  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "ttl_cache":
            raise
        from todo_ttl_cache import TTLCache  # pyright: ignore[reportMissingImports]


class FakeClock:
    def __init__(self, start_ms: int = 1000) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestTTLCache(unittest.TestCase):
    def test_invalid_arguments_raise(self) -> None:
        clock = FakeClock()
        with self.assertRaises(ValueError):
            TTLCache[str, int](0, 100, clock=clock)
        with self.assertRaises(ValueError):
            TTLCache[str, int](2, 0, clock=clock)
        with self.assertRaises(ValueError):
            TTLCache[str, int](2, -10, clock=clock)

        cache = TTLCache[str, int](2, 100, clock=clock)
        with self.assertRaises(ValueError):
            cache.put("a", 1, ttl_ms=0)
        with self.assertRaises(ValueError):
            cache.put("a", 1, ttl_ms=-5)

    def test_expiration_exact_boundary(self) -> None:
        clock = FakeClock(1000)
        cache = TTLCache[str, int](3, default_ttl_ms=500, clock=clock)
        cache.put("a", 1)

        clock.advance(499)
        self.assertEqual(cache.get_ttl_remaining_ms("a"), 1)
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(len(cache), 1)

        clock.advance(1)  # now == 1500 == expires_at_ms
        self.assertIsNone(cache.get_ttl_remaining_ms("a"))
        self.assertIsNone(cache.get("a"))
        self.assertEqual(len(cache), 0)

    def test_capacity_prefers_dropping_expired_over_evicting_live(self) -> None:
        clock = FakeClock(0)
        cache = TTLCache[str, int](2, default_ttl_ms=1000, clock=clock)
        cache.put("short", 1, ttl_ms=100)
        cache.put("long", 2, ttl_ms=1000)

        clock.advance(100)
        # "short" is expired; inserting "fresh" must not evict live "long"
        cache.put("fresh", 3)

        self.assertIsNone(cache.get("short"))
        self.assertEqual(cache.get("long"), 2)
        self.assertEqual(cache.get("fresh"), 3)
        self.assertEqual(len(cache), 2)

    def test_lru_eviction_among_live_entries(self) -> None:
        clock = FakeClock(0)
        cache = TTLCache[str, int](2, default_ttl_ms=1000, clock=clock)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)

        cache.put("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("c"), 3)

    def test_update_resets_ttl(self) -> None:
        clock = FakeClock(0)
        cache = TTLCache[str, int](2, default_ttl_ms=100, clock=clock)
        cache.put("a", 1)

        clock.advance(80)
        cache.put("a", 2)
        self.assertEqual(cache.get_ttl_remaining_ms("a"), 100)

        clock.advance(50)  # total 130ms, past original 100ms expiry
        self.assertEqual(cache.get("a"), 2)
        self.assertEqual(cache.get_ttl_remaining_ms("a"), 50)

    def test_delete_and_purge_expired(self) -> None:
        clock = FakeClock(0)
        cache = TTLCache[str, int](4, default_ttl_ms=100, clock=clock)
        cache.put("a", 1, ttl_ms=50)
        cache.put("b", 2, ttl_ms=50)
        cache.put("c", 3, ttl_ms=200)

        clock.advance(60)
        self.assertFalse(cache.delete("a"))
        self.assertEqual(cache.purge_expired(), 1)  # only "b" remained expired
        self.assertTrue(cache.delete("c"))
        self.assertFalse(cache.delete("c"))
        self.assertEqual(len(cache), 0)


if __name__ == "__main__":
    unittest.main()
