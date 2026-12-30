from __future__ import annotations

import unittest

if __package__:
    try:
        from .token_bucket_rate_limiter import (  # pyright: ignore[reportMissingImports]
            TokenBucketRateLimiter,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.token_bucket_rate_limiter":
            raise
        from .todo_token_bucket_rate_limiter import (  # pyright: ignore[reportMissingImports]
            TokenBucketRateLimiter,
        )
else:
    try:
        from token_bucket_rate_limiter import (  # pyright: ignore[reportMissingImports]
            TokenBucketRateLimiter,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "token_bucket_rate_limiter":
            raise
        from todo_token_bucket_rate_limiter import (  # pyright: ignore[reportMissingImports]
            TokenBucketRateLimiter,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestTokenBucketRateLimiter(unittest.TestCase):
    def test_invalid_arguments_raise(self) -> None:
        clock = FakeClock()
        with self.assertRaises(ValueError):
            TokenBucketRateLimiter(0, 5.0, clock=clock)
        with self.assertRaises(ValueError):
            TokenBucketRateLimiter(5.0, 0, clock=clock)
        with self.assertRaises(ValueError):
            TokenBucketRateLimiter(-1.0, 5.0, clock=clock)

        limiter = TokenBucketRateLimiter(5.0, 2.0, clock=clock)
        with self.assertRaises(ValueError):
            limiter.allow("u1", tokens=0)
        with self.assertRaises(ValueError):
            limiter.allow("u1", tokens=-1.0)
        with self.assertRaises(ValueError):
            limiter.get_retry_after_ms("u1", tokens=0)

    def test_initial_burst_and_rejection_does_not_drain_tokens(self) -> None:
        clock = FakeClock(1000)
        limiter = TokenBucketRateLimiter(capacity=3.0, refill_rate_per_sec=2.0, clock=clock)

        self.assertAlmostEqual(limiter.get_available_tokens("u1"), 3.0)
        self.assertTrue(limiter.allow("u1"))
        self.assertTrue(limiter.allow("u1"))
        self.assertFalse(limiter.allow("u1", tokens=2.0))
        # Rejected weighted request must not consume the remaining 1.0 token
        self.assertAlmostEqual(limiter.get_available_tokens("u1"), 1.0)
        self.assertTrue(limiter.allow("u1"))
        self.assertFalse(limiter.allow("u1"))

    def test_refill_cap_and_retry_after(self) -> None:
        clock = FakeClock(0)
        limiter = TokenBucketRateLimiter(capacity=4.0, refill_rate_per_sec=2.0, clock=clock)

        self.assertTrue(limiter.allow("u1", tokens=4.0))
        self.assertEqual(limiter.get_retry_after_ms("u1", tokens=1.0), 500)
        self.assertEqual(limiter.get_retry_after_ms("u1", tokens=3.0), 1500)
        self.assertIsNone(limiter.get_retry_after_ms("u1", tokens=5.0))
        self.assertFalse(limiter.allow("u1", tokens=5.0))

        clock.advance(250)  # +0.5 tokens
        self.assertAlmostEqual(limiter.get_available_tokens("u1"), 0.5)
        self.assertEqual(limiter.get_retry_after_ms("u1", tokens=1.0), 250)
        self.assertFalse(limiter.allow("u1", tokens=1.0))

        clock.advance(250)  # +0.5 -> 1.0 token
        self.assertEqual(limiter.get_retry_after_ms("u1", tokens=1.0), 0)
        self.assertTrue(limiter.allow("u1", tokens=1.0))

        clock.advance(10_000)  # long idle period caps at capacity
        self.assertAlmostEqual(limiter.get_available_tokens("u1"), 4.0)

    def test_per_key_isolation(self) -> None:
        clock = FakeClock(0)
        limiter = TokenBucketRateLimiter(capacity=1.0, refill_rate_per_sec=1.0, clock=clock)

        self.assertTrue(limiter.allow("alice"))
        self.assertFalse(limiter.allow("alice"))
        self.assertTrue(limiter.allow("bob"))
        self.assertEqual(limiter.get_retry_after_ms("alice"), 1000)
        self.assertEqual(limiter.get_retry_after_ms("charlie"), 0)


if __name__ == "__main__":
    unittest.main()
