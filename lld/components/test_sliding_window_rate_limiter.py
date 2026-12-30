from __future__ import annotations

import unittest

if __package__:
    try:
        from .sliding_window_rate_limiter import (  # pyright: ignore[reportMissingImports]
            SlidingWindowRateLimiter,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.sliding_window_rate_limiter":
            raise
        from .todo_sliding_window_rate_limiter import (  # pyright: ignore[reportMissingImports]
            SlidingWindowRateLimiter,
        )
else:
    try:
        from sliding_window_rate_limiter import (  # pyright: ignore[reportMissingImports]
            SlidingWindowRateLimiter,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "sliding_window_rate_limiter":
            raise
        from todo_sliding_window_rate_limiter import (  # pyright: ignore[reportMissingImports]
            SlidingWindowRateLimiter,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestSlidingWindowRateLimiter(unittest.TestCase):
    def test_invalid_arguments_raise(self) -> None:
        clock = FakeClock()
        with self.assertRaises(ValueError):
            SlidingWindowRateLimiter(0, 1000, clock=clock)
        with self.assertRaises(ValueError):
            SlidingWindowRateLimiter(5, 0, clock=clock)
        with self.assertRaises(ValueError):
            SlidingWindowRateLimiter(-2, 1000, clock=clock)

    def test_exact_window_boundary_and_rejected_not_recorded(self) -> None:
        clock = FakeClock(100)
        limiter = SlidingWindowRateLimiter(requests_max=2, window_ms=1000, clock=clock)

        self.assertEqual(limiter.get_remaining("k1"), 2)
        self.assertEqual(limiter.get_retry_after_ms("k1"), 0)
        self.assertTrue(limiter.allow("k1"))  # t = 100

        clock.advance(400)  # t = 500
        self.assertTrue(limiter.allow("k1"))  # t = 500
        self.assertEqual(limiter.get_remaining("k1"), 0)
        self.assertEqual(limiter.get_retry_after_ms("k1"), 600)

        clock.advance(200)  # t = 700
        self.assertFalse(limiter.allow("k1"))  # must not be recorded
        self.assertEqual(limiter.get_retry_after_ms("k1"), 400)

        clock.advance(399)  # t = 1099: first request at 100 still active
        self.assertFalse(limiter.allow("k1"))
        self.assertEqual(limiter.get_retry_after_ms("k1"), 1)

        clock.advance(1)  # t = 1100 == 100 + 1000: first request expired
        self.assertEqual(limiter.get_remaining("k1"), 1)
        self.assertEqual(limiter.get_retry_after_ms("k1"), 0)
        self.assertTrue(limiter.allow("k1"))  # t = 1100
        self.assertFalse(limiter.allow("k1"))
        # Next expiry is the t = 500 request at t = 1500
        self.assertEqual(limiter.get_retry_after_ms("k1"), 400)

    def test_per_key_isolation(self) -> None:
        clock = FakeClock(0)
        limiter = SlidingWindowRateLimiter(requests_max=1, window_ms=500, clock=clock)

        self.assertTrue(limiter.allow("a"))
        self.assertFalse(limiter.allow("a"))
        self.assertTrue(limiter.allow("b"))
        self.assertEqual(limiter.get_remaining("a"), 0)
        self.assertEqual(limiter.get_remaining("c"), 1)


if __name__ == "__main__":
    unittest.main()
