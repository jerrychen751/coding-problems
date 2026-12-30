from __future__ import annotations

import threading
import unittest

if __package__:
    try:
        from .thread_pool import (  # pyright: ignore[reportMissingImports]
            FutureTimeoutError,
            PoolShutdownError,
            ThreadPool,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.thread_pool":
            raise
        from .todo_thread_pool import (  # pyright: ignore[reportMissingImports]
            FutureTimeoutError,
            PoolShutdownError,
            ThreadPool,
        )
else:
    try:
        from thread_pool import (  # pyright: ignore[reportMissingImports]
            FutureTimeoutError,
            PoolShutdownError,
            ThreadPool,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "thread_pool":
            raise
        from todo_thread_pool import (  # pyright: ignore[reportMissingImports]
            FutureTimeoutError,
            PoolShutdownError,
            ThreadPool,
        )


class TestThreadPool(unittest.TestCase):
    def test_invalid_arguments_raise(self) -> None:
        with self.assertRaises(ValueError):
            ThreadPool(0)
        with self.assertRaises(ValueError):
            ThreadPool(-2)
        with self.assertRaises(ValueError):
            ThreadPool(2, queue_size_max=0)
        with self.assertRaises(ValueError):
            ThreadPool(2, queue_size_max=-1)

    def test_concurrent_execution_and_args_kwargs(self) -> None:
        barrier = threading.Barrier(2, timeout=2.0)

        def add_after_sync(a: int, b: int, scale: int = 1) -> int:
            barrier.wait()
            return (a + b) * scale

        with ThreadPool(workers_max=2) as pool:
            f1 = pool.submit(add_after_sync, 2, 3, scale=10)
            f2 = pool.submit(add_after_sync, 4, 5, scale=2)

            self.assertEqual(f1.get_result(timeout_ms=2000), 50)
            self.assertEqual(f2.get_result(timeout_ms=2000), 18)
            self.assertTrue(f1.is_done())
            self.assertTrue(f2.is_done())

    def test_exception_propagation_does_not_kill_worker(self) -> None:
        def raise_key_error() -> int:
            raise KeyError("missing-field")

        with ThreadPool(workers_max=1) as pool:
            bad_future = pool.submit(raise_key_error)
            good_future = pool.submit(lambda: "still alive")

            with self.assertRaises(KeyError):
                bad_future.get_result(timeout_ms=2000)
            self.assertTrue(bad_future.is_done())
            self.assertEqual(good_future.get_result(timeout_ms=2000), "still alive")

    def test_future_timeout_and_negative_timeout(self) -> None:
        release = threading.Event()
        started = threading.Event()

        def wait_for_signal() -> str:
            started.set()
            release.wait(timeout=2.0)
            return "done"

        with ThreadPool(workers_max=1) as pool:
            fut = pool.submit(wait_for_signal)
            self.assertTrue(started.wait(timeout=2.0))

            with self.assertRaises(ValueError):
                fut.get_result(timeout_ms=-5)
            with self.assertRaises(FutureTimeoutError):
                fut.get_result(timeout_ms=20)
            self.assertFalse(fut.is_done())

            release.set()
            self.assertEqual(fut.get_result(timeout_ms=2000), "done")
            self.assertTrue(fut.is_done())

    def test_shutdown_drains_submitted_and_rejects_new(self) -> None:
        pool = ThreadPool(workers_max=2, queue_size_max=4)
        futures = [pool.submit(lambda x: x * x, i) for i in range(10)]

        pool.shutdown(wait=True)
        pool.shutdown(wait=True)  # idempotent

        self.assertEqual([f.get_result(timeout_ms=2000) for f in futures], [i * i for i in range(10)])
        with self.assertRaises(PoolShutdownError):
            pool.submit(lambda: 1)


if __name__ == "__main__":
    unittest.main()
