from __future__ import annotations

import unittest

if __package__:
    try:
        from .delayed_task_scheduler import (  # pyright: ignore[reportMissingImports]
            DelayedTaskScheduler,
            ScheduledTask,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.delayed_task_scheduler":
            raise
        from .todo_delayed_task_scheduler import (  # pyright: ignore[reportMissingImports]
            DelayedTaskScheduler,
            ScheduledTask,
        )
else:
    try:
        from delayed_task_scheduler import (  # pyright: ignore[reportMissingImports]
            DelayedTaskScheduler,
            ScheduledTask,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "delayed_task_scheduler":
            raise
        from todo_delayed_task_scheduler import (  # pyright: ignore[reportMissingImports]
            DelayedTaskScheduler,
            ScheduledTask,
        )


class FakeClock:
    def __init__(self, start_ms: int = 0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> int:
        return self.now_ms

    def advance(self, delta_ms: int) -> None:
        self.now_ms += delta_ms


class TestDelayedTaskScheduler(unittest.TestCase):
    def test_validation_and_empty_scheduler(self) -> None:
        clock = FakeClock(0)
        sched = DelayedTaskScheduler[str](clock=clock)
        self.assertEqual(len(sched), 0)
        self.assertIsNone(sched.get_next_run_at_ms())
        self.assertEqual(sched.poll_due(), [])

        with self.assertRaises(ValueError):
            sched.schedule_once("", 100, "x")
        with self.assertRaises(ValueError):
            sched.schedule_recurring("", 100, 50, "x")
        with self.assertRaises(ValueError):
            sched.schedule_recurring("r1", 100, 0, "x")
        with self.assertRaises(ValueError):
            sched.schedule_recurring("r1", 100, -10, "x")

        sched.schedule_once("t1", 100, "a")
        with self.assertRaises(ValueError):
            sched.schedule_once("t1", 200, "b")

    def test_ordering_by_time_priority_and_fifo(self) -> None:
        clock = FakeClock(0)
        sched = DelayedTaskScheduler[str](clock=clock)

        sched.schedule_once("late", 200, "L", priority=0)
        sched.schedule_once("low_prio", 100, "P5", priority=5)
        sched.schedule_once("high_1", 100, "P1a", priority=1)
        sched.schedule_once("high_2", 100, "P1b", priority=1)
        sched.schedule_once("early", 50, "E", priority=10)

        self.assertEqual(sched.get_next_run_at_ms(), 50)
        self.assertEqual(len(sched), 5)

        clock.advance(100)
        due = sched.poll_due()
        self.assertEqual(
            due,
            [
                ScheduledTask("early", 50, 10, "E"),
                ScheduledTask("high_1", 100, 1, "P1a"),
                ScheduledTask("high_2", 100, 1, "P1b"),
                ScheduledTask("low_prio", 100, 5, "P5"),
            ],
        )
        self.assertEqual(len(sched), 1)
        self.assertEqual(sched.get_next_run_at_ms(), 200)

        # Completed one-shot task_id can be scheduled again
        sched.schedule_once("early", 300, "E2")
        self.assertEqual(len(sched), 2)

    def test_cancellation_updates_len_and_next_run(self) -> None:
        clock = FakeClock(0)
        sched = DelayedTaskScheduler[str](clock=clock)

        sched.schedule_once("first", 50, "a")
        sched.schedule_once("second", 150, "b")
        self.assertEqual(sched.get_next_run_at_ms(), 50)

        self.assertTrue(sched.cancel("first"))
        self.assertFalse(sched.cancel("first"))
        self.assertEqual(len(sched), 1)
        self.assertEqual(sched.get_next_run_at_ms(), 150)

        # Cancelled task_id can be reused immediately
        sched.schedule_once("first", 200, "a_new")
        clock.advance(160)
        self.assertEqual([t.task_id for t in sched.poll_due()], ["second"])
        self.assertEqual(sched.get_next_run_at_ms(), 200)

    def test_recurring_task_fixed_delay_and_cancel(self) -> None:
        clock = FakeClock(0)
        sched = DelayedTaskScheduler[str](clock=clock)
        sched.schedule_recurring("heartbeat", first_run_at_ms=100, interval_ms=50, payload="hb")

        clock.advance(120)  # polled 20ms late -> next run is 120 + 50 = 170
        due1 = sched.poll_due()
        self.assertEqual(due1, [ScheduledTask("heartbeat", 100, 0, "hb")])
        self.assertEqual(len(sched), 1)
        self.assertEqual(sched.get_next_run_at_ms(), 170)

        clock.advance(49)  # t = 169
        self.assertEqual(sched.poll_due(), [])

        clock.advance(1)  # t = 170
        due2 = sched.poll_due()
        self.assertEqual(due2, [ScheduledTask("heartbeat", 170, 0, "hb")])
        self.assertEqual(sched.get_next_run_at_ms(), 220)

        self.assertTrue(sched.cancel("heartbeat"))
        self.assertEqual(len(sched), 0)
        self.assertIsNone(sched.get_next_run_at_ms())


if __name__ == "__main__":
    unittest.main()
