from __future__ import annotations

import unittest

if __package__:
    try:
        from .lease_lock_manager import (  # pyright: ignore[reportMissingImports]
            Lease,
            LeaseLockManager,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.lease_lock_manager":
            raise
        from .todo_lease_lock_manager import (  # pyright: ignore[reportMissingImports]
            Lease,
            LeaseLockManager,
        )
else:
    try:
        from lease_lock_manager import (  # pyright: ignore[reportMissingImports]
            Lease,
            LeaseLockManager,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "lease_lock_manager":
            raise
        from todo_lease_lock_manager import (  # pyright: ignore[reportMissingImports]
            Lease,
            LeaseLockManager,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestLeaseLockManager(unittest.TestCase):
    def test_validation_and_initial_state(self) -> None:
        clock = FakeClock(100)
        mgr = LeaseLockManager(clock=clock)

        self.assertEqual(mgr.get_highest_token("db-1"), 0)
        self.assertFalse(mgr.is_valid_token("db-1", 1))

        with self.assertRaises(ValueError):
            mgr.acquire("", "worker-1", 1000)
        with self.assertRaises(ValueError):
            mgr.acquire("db-1", "", 1000)
        with self.assertRaises(ValueError):
            mgr.acquire("db-1", "worker-1", 0)
        with self.assertRaises(ValueError):
            mgr.renew("db-1", "worker-1", 1, 0)

    def test_exclusive_acquire_renew_and_release(self) -> None:
        clock = FakeClock(1000)
        mgr = LeaseLockManager(clock=clock)

        lease1 = mgr.acquire("res-a", "owner-1", ttl_ms=500)
        self.assertEqual(
            lease1,
            Lease(resource="res-a", owner="owner-1", token=1, expires_at_ms=1500),
        )
        assert lease1 is not None
        self.assertTrue(mgr.is_valid_token("res-a", 1))
        self.assertEqual(mgr.get_highest_token("res-a"), 1)

        # Non-reentrant: neither another owner nor the same owner can re-acquire
        self.assertIsNone(mgr.acquire("res-a", "owner-2", ttl_ms=500))
        self.assertIsNone(mgr.acquire("res-a", "owner-1", ttl_ms=500))

        # Wrong owner or wrong token cannot renew or release
        self.assertIsNone(mgr.renew("res-a", "owner-2", lease1.token, ttl_ms=500))
        self.assertIsNone(mgr.renew("res-a", "owner-1", lease1.token + 1, ttl_ms=500))
        self.assertFalse(mgr.release("res-a", "owner-2", lease1.token))

        # Valid renew extends deadline without changing token
        clock.advance(300)  # t = 1300
        renewed = mgr.renew("res-a", "owner-1", lease1.token, ttl_ms=500)
        self.assertEqual(
            renewed,
            Lease(resource="res-a", owner="owner-1", token=1, expires_at_ms=1800),
        )

        self.assertTrue(mgr.release("res-a", "owner-1", lease1.token))
        self.assertFalse(mgr.release("res-a", "owner-1", lease1.token))
        self.assertFalse(mgr.is_valid_token("res-a", 1))
        self.assertEqual(mgr.get_highest_token("res-a"), 1)

        lease2 = mgr.acquire("res-a", "owner-2", ttl_ms=400)
        assert lease2 is not None
        self.assertEqual(lease2.token, 2)
        self.assertEqual(mgr.get_highest_token("res-a"), 2)

    def test_expiry_takeover_and_resource_isolation(self) -> None:
        clock = FakeClock(0)
        mgr = LeaseLockManager(clock=clock)

        lease1 = mgr.acquire("shard-1", "w1", ttl_ms=200)
        lease_other = mgr.acquire("shard-2", "w1", ttl_ms=200)
        assert lease1 is not None and lease_other is not None
        self.assertEqual(lease1.token, 1)
        self.assertEqual(lease_other.token, 1)

        clock.advance(199)
        self.assertTrue(mgr.is_valid_token("shard-1", 1))
        self.assertIsNone(mgr.acquire("shard-1", "w2", ttl_ms=200))

        clock.advance(1)  # t = 200 == expires_at_ms
        self.assertFalse(mgr.is_valid_token("shard-1", 1))
        self.assertIsNone(mgr.renew("shard-1", "w1", 1, ttl_ms=200))
        self.assertFalse(mgr.release("shard-1", "w1", 1))

        lease2 = mgr.acquire("shard-1", "w2", ttl_ms=300)
        assert lease2 is not None
        self.assertEqual(lease2.token, 2)
        self.assertFalse(mgr.is_valid_token("shard-1", 1))
        self.assertTrue(mgr.is_valid_token("shard-1", 2))
        self.assertEqual(mgr.get_highest_token("shard-1"), 2)


if __name__ == "__main__":
    unittest.main()
