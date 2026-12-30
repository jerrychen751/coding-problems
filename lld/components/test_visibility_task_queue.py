from __future__ import annotations

import unittest

if __package__:
    try:
        from .visibility_task_queue import (  # pyright: ignore[reportMissingImports]
            DeadLetterMessage,
            VisibilityTaskQueue,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.visibility_task_queue":
            raise
        from .todo_visibility_task_queue import (  # pyright: ignore[reportMissingImports]
            DeadLetterMessage,
            VisibilityTaskQueue,
        )
else:
    try:
        from visibility_task_queue import (  # pyright: ignore[reportMissingImports]
            DeadLetterMessage,
            VisibilityTaskQueue,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "visibility_task_queue":
            raise
        from todo_visibility_task_queue import (  # pyright: ignore[reportMissingImports]
            DeadLetterMessage,
            VisibilityTaskQueue,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestVisibilityTaskQueue(unittest.TestCase):
    def test_validation_and_empty_queue(self) -> None:
        clock = FakeClock()
        with self.assertRaises(ValueError):
            VisibilityTaskQueue[str](attempts_max=0, clock=clock)
        with self.assertRaises(ValueError):
            VisibilityTaskQueue[str](attempts_max=-1, clock=clock)

        q = VisibilityTaskQueue[str](attempts_max=2, clock=clock)
        with self.assertRaises(ValueError):
            q.lease(0)
        with self.assertRaises(ValueError):
            q.lease(-50)
        self.assertIsNone(q.lease(100))
        self.assertFalse(q.ack("missing", "tok"))
        self.assertFalse(q.nack("missing", "tok"))

    def test_fifo_enqueue_lease_and_ack(self) -> None:
        clock = FakeClock(0)
        q = VisibilityTaskQueue[str](attempts_max=3, clock=clock)

        id1 = q.enqueue("job-1")
        id2 = q.enqueue("job-2")
        self.assertNotEqual(id1, id2)
        self.assertEqual(q.get_ready_count(), 2)
        self.assertEqual(q.get_in_flight_count(), 0)

        msg1 = q.lease(1000)
        self.assertIsNotNone(msg1)
        assert msg1 is not None
        self.assertEqual(msg1.message_id, id1)
        self.assertEqual(msg1.payload, "job-1")
        self.assertEqual(msg1.attempt, 1)
        self.assertEqual(q.get_ready_count(), 1)
        self.assertEqual(q.get_in_flight_count(), 1)

        self.assertFalse(q.ack(msg1.message_id, "wrong-token"))
        self.assertTrue(q.ack(msg1.message_id, msg1.lease_token))
        self.assertFalse(q.ack(msg1.message_id, msg1.lease_token))
        self.assertEqual(q.get_in_flight_count(), 0)

        msg2 = q.lease(1000)
        self.assertIsNotNone(msg2)
        assert msg2 is not None
        self.assertEqual(msg2.message_id, id2)
        self.assertTrue(q.ack(msg2.message_id, msg2.lease_token))
        self.assertIsNone(q.lease(1000))

    def test_lease_expiry_redelivery_stale_token_and_dlq(self) -> None:
        clock = FakeClock(0)
        q = VisibilityTaskQueue[str](attempts_max=2, clock=clock)
        msg_id = q.enqueue("flaky-job")

        lease1 = q.lease(500)
        self.assertIsNotNone(lease1)
        assert lease1 is not None
        self.assertEqual(lease1.attempt, 1)

        clock.advance(499)
        self.assertIsNone(q.lease(500))
        self.assertEqual(q.get_in_flight_count(), 1)

        clock.advance(1)  # t = 500 -> lease1 expired
        self.assertEqual(q.get_in_flight_count(), 0)
        self.assertEqual(q.get_ready_count(), 1)
        # Stale token from expired lease must be rejected
        self.assertFalse(q.ack(msg_id, lease1.lease_token))

        lease2 = q.lease(500)
        self.assertIsNotNone(lease2)
        assert lease2 is not None
        self.assertEqual(lease2.message_id, msg_id)
        self.assertEqual(lease2.attempt, 2)
        self.assertNotEqual(lease2.lease_token, lease1.lease_token)
        # Old token still rejected while lease2 is active
        self.assertFalse(q.ack(msg_id, lease1.lease_token))

        clock.advance(500)  # lease2 expired at attempts_max -> DLQ
        self.assertIsNone(q.lease(500))
        self.assertEqual(q.get_ready_count(), 0)
        self.assertEqual(q.get_in_flight_count(), 0)
        self.assertEqual(
            q.get_dead_letters(),
            [DeadLetterMessage(message_id=msg_id, payload="flaky-job", attempts=2)],
        )

    def test_nack_requeues_until_attempts_max_then_dlq(self) -> None:
        clock = FakeClock(0)
        q = VisibilityTaskQueue[str](attempts_max=2, clock=clock)
        msg_id = q.enqueue("poison")

        lease1 = q.lease(1000)
        assert lease1 is not None
        self.assertTrue(q.nack(msg_id, lease1.lease_token))
        self.assertFalse(q.nack(msg_id, lease1.lease_token))
        self.assertEqual(q.get_ready_count(), 1)
        self.assertEqual(q.get_dead_letters(), [])

        lease2 = q.lease(1000)
        assert lease2 is not None
        self.assertEqual(lease2.attempt, 2)
        self.assertTrue(q.nack(msg_id, lease2.lease_token))
        self.assertEqual(q.get_ready_count(), 0)
        self.assertEqual(
            q.get_dead_letters(),
            [DeadLetterMessage(message_id=msg_id, payload="poison", attempts=2)],
        )


if __name__ == "__main__":
    unittest.main()
