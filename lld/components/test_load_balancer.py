from __future__ import annotations

from collections import Counter
import unittest

if __package__:
    try:
        from .load_balancer import (  # pyright: ignore[reportMissingImports]
            BackendStats,
            BalancingStrategy,
            LoadBalancer,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.load_balancer":
            raise
        from .todo_load_balancer import (  # pyright: ignore[reportMissingImports]
            BackendStats,
            BalancingStrategy,
            LoadBalancer,
        )
else:
    try:
        from load_balancer import (  # pyright: ignore[reportMissingImports]
            BackendStats,
            BalancingStrategy,
            LoadBalancer,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "load_balancer":
            raise
        from todo_load_balancer import (  # pyright: ignore[reportMissingImports]
            BackendStats,
            BalancingStrategy,
            LoadBalancer,
        )


class TestLoadBalancer(unittest.TestCase):
    def test_validation_and_missing_backends(self) -> None:
        lb = LoadBalancer()
        self.assertIsNone(lb.acquire_backend())

        with self.assertRaises(ValueError):
            lb.add_backend("", weight=1)
        with self.assertRaises(ValueError):
            lb.add_backend("b1", weight=0)
        with self.assertRaises(ValueError):
            lb.add_backend("b1", weight=-3)

        lb.add_backend("b1", weight=2)
        with self.assertRaises(ValueError):
            lb.add_backend("b1", weight=1)

        with self.assertRaises(KeyError):
            lb.remove_backend("missing")
        with self.assertRaises(KeyError):
            lb.set_healthy("missing", False)
        with self.assertRaises(KeyError):
            lb.drain_backend("missing")
        with self.assertRaises(KeyError):
            lb.release_backend("missing")
        with self.assertRaises(KeyError):
            lb.get_backend_stats("missing")
        with self.assertRaises(ValueError):
            lb.release_backend("b1")

    def test_weighted_round_robin_exact_cycle_distribution(self) -> None:
        lb = LoadBalancer(BalancingStrategy.WEIGHTED_ROUND_ROBIN)
        lb.add_backend("a", weight=3)
        lb.add_backend("b", weight=2)
        lb.add_backend("c", weight=1)

        first_cycle = Counter(lb.acquire_backend() for _ in range(6))
        self.assertEqual(first_cycle, Counter({"a": 3, "b": 2, "c": 1}))

        second_cycle = Counter(lb.acquire_backend() for _ in range(12))
        self.assertEqual(second_cycle, Counter({"a": 6, "b": 4, "c": 2}))

        self.assertEqual(lb.get_backend_stats("a").active_connections, 9)
        self.assertEqual(lb.get_backend_stats("b").active_connections, 6)
        self.assertEqual(lb.get_backend_stats("c").active_connections, 3)

    def test_health_checks_and_draining(self) -> None:
        lb = LoadBalancer(BalancingStrategy.WEIGHTED_ROUND_ROBIN)
        lb.add_backend("a", weight=1)
        lb.add_backend("b", weight=1)

        first = lb.acquire_backend()
        self.assertIsNotNone(first)
        assert first is not None

        lb.drain_backend(first)
        self.assertEqual(
            lb.get_backend_stats(first),
            BackendStats(
                backend_id=first,
                weight=1,
                is_healthy=True,
                is_draining=True,
                active_connections=1,
            ),
        )

        other = "b" if first == "a" else "a"
        for _ in range(4):
            self.assertEqual(lb.acquire_backend(), other)

        # Releasing existing connection on a draining backend must still succeed
        lb.release_backend(first)
        self.assertEqual(lb.get_backend_stats(first).active_connections, 0)

        lb.set_healthy(other, False)
        self.assertIsNone(lb.acquire_backend())

        lb.set_healthy(other, True)
        self.assertEqual(lb.acquire_backend(), other)

        lb.remove_backend(other)
        with self.assertRaises(KeyError):
            lb.get_backend_stats(other)

    def test_least_connections_respects_active_count_and_weight(self) -> None:
        lb = LoadBalancer(BalancingStrategy.LEAST_CONNECTIONS)
        lb.add_backend("small", weight=1)
        lb.add_backend("large", weight=3)

        # First two calls must give each backend at least one connection (0/1 == 0/3)
        picks = [lb.acquire_backend(), lb.acquire_backend()]
        self.assertEqual(set(picks), {"small", "large"})

        # Now small has 1/1 = 1.0 and large has 1/3 = 0.33, so next two go to large
        self.assertEqual(lb.acquire_backend(), "large")
        self.assertEqual(lb.acquire_backend(), "large")
        self.assertEqual(lb.get_backend_stats("large").active_connections, 3)

        # Release on small drops it to 0/1 = 0.0, so small is picked next
        lb.release_backend("small")
        self.assertEqual(lb.acquire_backend(), "small")


if __name__ == "__main__":
    unittest.main()
