from __future__ import annotations

import unittest

if __package__:
    try:
        from .idempotency_store import (  # pyright: ignore[reportMissingImports]
            IdempotencyConflictError,
            IdempotencyStatus,
            IdempotencyStore,
            StartOutcome,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.idempotency_store":
            raise
        from .todo_idempotency_store import (  # pyright: ignore[reportMissingImports]
            IdempotencyConflictError,
            IdempotencyStatus,
            IdempotencyStore,
            StartOutcome,
        )
else:
    try:
        from idempotency_store import (  # pyright: ignore[reportMissingImports]
            IdempotencyConflictError,
            IdempotencyStatus,
            IdempotencyStore,
            StartOutcome,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "idempotency_store":
            raise
        from todo_idempotency_store import (  # pyright: ignore[reportMissingImports]
            IdempotencyConflictError,
            IdempotencyStatus,
            IdempotencyStore,
            StartOutcome,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestIdempotencyStore(unittest.TestCase):
    def test_validation_errors(self) -> None:
        clock = FakeClock()
        with self.assertRaises(ValueError):
            IdempotencyStore[dict[str, int]](0, clock=clock)
        with self.assertRaises(ValueError):
            IdempotencyStore[dict[str, int]](-100, clock=clock)

        store = IdempotencyStore[dict[str, int]](1000, clock=clock)
        with self.assertRaises(ValueError):
            store.start_request("", "hash1")
        with self.assertRaises(KeyError):
            store.complete_request("missing", {"ok": 1})
        with self.assertRaises(KeyError):
            store.fail_request("missing")

    def test_lifecycle_in_progress_completed_and_conflict(self) -> None:
        clock = FakeClock(100)
        store = IdempotencyStore[dict[str, object]](1000, clock=clock)

        first = store.start_request("req-1", "sha256:aaa")
        self.assertEqual(
            first,
            StartOutcome(is_new=True, status=IdempotencyStatus.IN_PROGRESS, response=None),
        )

        # Duplicate while in progress
        dup = store.start_request("req-1", "sha256:aaa")
        self.assertEqual(
            dup,
            StartOutcome(is_new=False, status=IdempotencyStatus.IN_PROGRESS, response=None),
        )

        # Different payload hash while in progress raises conflict
        with self.assertRaises(IdempotencyConflictError):
            store.start_request("req-1", "sha256:bbb")

        clock.advance(400)  # t = 500
        store.complete_request("req-1", {"charge_id": "ch_1"})

        # Re-completing or failing a completed key raises ValueError
        with self.assertRaises(ValueError):
            store.complete_request("req-1", {"charge_id": "ch_2"})
        with self.assertRaises(ValueError):
            store.fail_request("req-1")

        # Replay returns cached response; mismatched payload raises conflict
        replay = store.start_request("req-1", "sha256:aaa")
        self.assertEqual(
            replay,
            StartOutcome(
                is_new=False,
                status=IdempotencyStatus.COMPLETED,
                response={"charge_id": "ch_1"},
            ),
        )
        with self.assertRaises(IdempotencyConflictError):
            store.start_request("req-1", "sha256:ccc")

        # Completion at t = 500 extended TTL to t = 1500
        clock.advance(999)  # t = 1499
        self.assertEqual(
            store.start_request("req-1", "sha256:aaa").status,
            IdempotencyStatus.COMPLETED,
        )

        clock.advance(1)  # t = 1500 -> expired, may be reused with new payload
        reused = store.start_request("req-1", "sha256:new")
        self.assertEqual(
            reused,
            StartOutcome(is_new=True, status=IdempotencyStatus.IN_PROGRESS, response=None),
        )

    def test_fail_request_releases_key_and_purge_expired(self) -> None:
        clock = FakeClock(0)
        store = IdempotencyStore[str](500, clock=clock)

        store.start_request("k1", "h1")
        store.fail_request("k1")
        retry = store.start_request("k1", "h2")
        self.assertTrue(retry.is_new)

        store.start_request("k2", "h1")
        clock.advance(500)
        self.assertEqual(store.purge_expired(), 2)
        self.assertEqual(store.purge_expired(), 0)


if __name__ == "__main__":
    unittest.main()
