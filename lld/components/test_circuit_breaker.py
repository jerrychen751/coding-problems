from __future__ import annotations

import unittest

if __package__:
    try:
        from .circuit_breaker import (  # pyright: ignore[reportMissingImports]
            CircuitBreaker,
            CircuitOpenError,
            CircuitState,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.circuit_breaker":
            raise
        from .todo_circuit_breaker import (  # pyright: ignore[reportMissingImports]
            CircuitBreaker,
            CircuitOpenError,
            CircuitState,
        )
else:
    try:
        from circuit_breaker import (  # pyright: ignore[reportMissingImports]
            CircuitBreaker,
            CircuitOpenError,
            CircuitState,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "circuit_breaker":
            raise
        from todo_circuit_breaker import (  # pyright: ignore[reportMissingImports]
            CircuitBreaker,
            CircuitOpenError,
            CircuitState,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestCircuitBreaker(unittest.TestCase):
    def test_invalid_arguments_raise(self) -> None:
        clock = FakeClock()
        with self.assertRaises(ValueError):
            CircuitBreaker(0, 1000, clock=clock)
        with self.assertRaises(ValueError):
            CircuitBreaker(2, 0, clock=clock)
        with self.assertRaises(ValueError):
            CircuitBreaker(2, 1000, half_open_success_threshold=0, clock=clock)

    def test_success_resets_consecutive_failure_streak(self) -> None:
        clock = FakeClock(0)
        cb = CircuitBreaker(failure_threshold=2, open_duration_ms=500, clock=clock)
        self.assertEqual(cb.get_state(), CircuitState.CLOSED)

        def fail() -> int:
            raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            cb.call(fail)
        self.assertEqual(cb.get_state(), CircuitState.CLOSED)

        self.assertEqual(cb.call(lambda: 42), 42)
        with self.assertRaises(RuntimeError):
            cb.call(fail)
        # Streak was reset by the intervening success, so still CLOSED
        self.assertEqual(cb.get_state(), CircuitState.CLOSED)

    def test_open_cooldown_half_open_and_recovery(self) -> None:
        clock = FakeClock(100)
        cb = CircuitBreaker(
            failure_threshold=2,
            open_duration_ms=1000,
            half_open_success_threshold=2,
            clock=clock,
        )

        def fail() -> int:
            raise ValueError("downstream down")

        with self.assertRaises(ValueError):
            cb.call(fail)
        with self.assertRaises(ValueError):
            cb.call(fail)
        self.assertEqual(cb.get_state(), CircuitState.OPEN)

        invoked = False

        def probe() -> str:
            nonlocal invoked
            invoked = True
            return "ok"

        clock.advance(999)
        with self.assertRaises(CircuitOpenError):
            cb.call(probe)
        self.assertFalse(invoked)

        clock.advance(1)  # exact cooldown boundary -> HALF_OPEN
        self.assertEqual(cb.get_state(), CircuitState.HALF_OPEN)
        self.assertEqual(cb.call(probe), "ok")
        self.assertTrue(invoked)
        self.assertEqual(cb.get_state(), CircuitState.HALF_OPEN)

        self.assertEqual(cb.call(lambda: "ok2"), "ok2")
        self.assertEqual(cb.get_state(), CircuitState.CLOSED)

    def test_half_open_failure_reopens_and_restarts_cooldown(self) -> None:
        clock = FakeClock(0)
        cb = CircuitBreaker(
            failure_threshold=1,
            open_duration_ms=500,
            half_open_success_threshold=2,
            clock=clock,
        )

        def fail() -> None:
            raise ConnectionError("timeout")

        with self.assertRaises(ConnectionError):
            cb.call(fail)
        self.assertEqual(cb.get_state(), CircuitState.OPEN)

        clock.advance(500)
        self.assertEqual(cb.get_state(), CircuitState.HALF_OPEN)
        self.assertEqual(cb.call(lambda: "first_ok"), "first_ok")

        clock.advance(100)  # t = 600
        with self.assertRaises(ConnectionError):
            cb.call(fail)
        self.assertEqual(cb.get_state(), CircuitState.OPEN)

        clock.advance(499)  # t = 1099 < 600 + 500
        self.assertEqual(cb.get_state(), CircuitState.OPEN)
        clock.advance(1)  # t = 1100
        self.assertEqual(cb.get_state(), CircuitState.HALF_OPEN)

        cb.reset()
        self.assertEqual(cb.get_state(), CircuitState.CLOSED)


if __name__ == "__main__":
    unittest.main()
