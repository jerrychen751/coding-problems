from __future__ import annotations

import threading
import unittest

if __package__:
    try:
        from .bounded_blocking_queue import (  # pyright: ignore[reportMissingImports]
            BoundedBlockingQueue,
            QueueClosedError,
            QueueTimeoutError,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.bounded_blocking_queue":
            raise
        from .todo_bounded_blocking_queue import (  # pyright: ignore[reportMissingImports]
            BoundedBlockingQueue,
            QueueClosedError,
            QueueTimeoutError,
        )
else:
    try:
        from bounded_blocking_queue import (  # pyright: ignore[reportMissingImports]
            BoundedBlockingQueue,
            QueueClosedError,
            QueueTimeoutError,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "bounded_blocking_queue":
            raise
        from todo_bounded_blocking_queue import (  # pyright: ignore[reportMissingImports]
            BoundedBlockingQueue,
            QueueClosedError,
            QueueTimeoutError,
        )


class TestBoundedBlockingQueue(unittest.TestCase):
    def test_validation_and_fifo_basic(self) -> None:
        with self.assertRaises(ValueError):
            BoundedBlockingQueue[int](0)
        with self.assertRaises(ValueError):
            BoundedBlockingQueue[int](-3)

        q = BoundedBlockingQueue[int](2)
        with self.assertRaises(ValueError):
            q.put(1, timeout_ms=-1)
        with self.assertRaises(ValueError):
            q.get(timeout_ms=-1)

        q.put(10)
        q.put(20)
        self.assertEqual(len(q), 2)
        self.assertFalse(q.is_closed())

        with self.assertRaises(QueueTimeoutError):
            q.put(30, timeout_ms=20)

        self.assertEqual(q.get(), 10)
        self.assertEqual(q.get(), 20)
        self.assertEqual(len(q), 0)

        with self.assertRaises(QueueTimeoutError):
            q.get(timeout_ms=20)

    def test_blocking_producer_and_consumer_handoff(self) -> None:
        q = BoundedBlockingQueue[int](1)
        q.put(1)

        put_started = threading.Event()
        put_finished = threading.Event()
        errors: list[BaseException] = []

        def produce_item() -> None:
            try:
                put_started.set()
                q.put(2, timeout_ms=2000)
                put_finished.set()
            except BaseException as exc:
                errors.append(exc)

        t = threading.Thread(target=produce_item)
        t.start()
        self.assertTrue(put_started.wait(timeout=2.0))
        self.assertEqual(q.get(timeout_ms=2000), 1)
        self.assertTrue(put_finished.wait(timeout=2.0))
        t.join(timeout=2.0)

        self.assertEqual(errors, [])
        self.assertEqual(q.get(timeout_ms=2000), 2)

    def test_close_drains_buffered_and_wakes_waiters(self) -> None:
        q = BoundedBlockingQueue[int](2)
        q.put(1)
        q.put(2)

        producer_started = threading.Event()
        producer_closed = threading.Event()

        def put_until_closed() -> None:
            try:
                producer_started.set()
                q.put(3, timeout_ms=2000)
            except QueueClosedError:
                producer_closed.set()

        t_prod = threading.Thread(target=put_until_closed)
        t_prod.start()
        self.assertTrue(producer_started.wait(timeout=2.0))
        t_prod.join(timeout=0.02)
        self.assertTrue(t_prod.is_alive())

        q.close()
        q.close()  # idempotent
        self.assertTrue(q.is_closed())
        self.assertTrue(producer_closed.wait(timeout=2.0))
        t_prod.join(timeout=2.0)

        with self.assertRaises(QueueClosedError):
            q.put(99)

        # Buffered items remain drainable in FIFO order after close
        self.assertEqual(q.get(), 1)
        self.assertEqual(q.get(), 2)
        with self.assertRaises(QueueClosedError):
            q.get()

        # Consumer waiting on empty open queue must wake with QueueClosedError on close
        q2 = BoundedBlockingQueue[int](1)
        consumer_started = threading.Event()
        consumer_closed = threading.Event()

        def get_until_closed() -> None:
            try:
                consumer_started.set()
                q2.get(timeout_ms=2000)
            except QueueClosedError:
                consumer_closed.set()

        t_cons = threading.Thread(target=get_until_closed)
        t_cons.start()
        self.assertTrue(consumer_started.wait(timeout=2.0))
        t_cons.join(timeout=0.02)
        self.assertTrue(t_cons.is_alive())
        q2.close()
        self.assertTrue(consumer_closed.wait(timeout=2.0))
        t_cons.join(timeout=2.0)

    def test_multi_producer_multi_consumer_integrity(self) -> None:
        q = BoundedBlockingQueue[int](8)
        producers_count = 4
        items_per_producer = 150
        consumers_count = 4

        consumed: list[int] = []
        consumed_lock = threading.Lock()
        errors: list[BaseException] = []

        def produce_batch(pid: int) -> None:
            try:
                base = pid * items_per_producer
                for i in range(items_per_producer):
                    q.put(base + i, timeout_ms=5000)
            except BaseException as exc:
                errors.append(exc)

        def consume_until_closed() -> None:
            local: list[int] = []
            try:
                while True:
                    local.append(q.get(timeout_ms=5000))
            except QueueClosedError:
                pass
            except BaseException as exc:
                errors.append(exc)
            with consumed_lock:
                consumed.extend(local)

        p_threads = [
            threading.Thread(target=produce_batch, args=(p,))
            for p in range(producers_count)
        ]
        c_threads = [
            threading.Thread(target=consume_until_closed)
            for _ in range(consumers_count)
        ]
        for t in p_threads + c_threads:
            t.start()
        for t in p_threads:
            t.join(timeout=10.0)
        q.close()
        for t in c_threads:
            t.join(timeout=10.0)

        self.assertEqual(errors, [])
        self.assertEqual(
            sorted(consumed),
            list(range(producers_count * items_per_producer)),
        )


if __name__ == "__main__":
    unittest.main()
