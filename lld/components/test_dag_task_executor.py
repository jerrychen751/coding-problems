from __future__ import annotations

import threading
import unittest

if __package__:
    try:
        from .dag_task_executor import (  # pyright: ignore[reportMissingImports]
            CycleError,
            DAGTaskExecutor,
            TaskExecutionError,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.dag_task_executor":
            raise
        from .todo_dag_task_executor import (  # pyright: ignore[reportMissingImports]
            CycleError,
            DAGTaskExecutor,
            TaskExecutionError,
        )
else:
    try:
        from dag_task_executor import (  # pyright: ignore[reportMissingImports]
            CycleError,
            DAGTaskExecutor,
            TaskExecutionError,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "dag_task_executor":
            raise
        from todo_dag_task_executor import (  # pyright: ignore[reportMissingImports]
            CycleError,
            DAGTaskExecutor,
            TaskExecutionError,
        )


class TestDAGTaskExecutor(unittest.TestCase):
    def test_validation_missing_dependency_and_cycle_before_execution(self) -> None:
        dag = DAGTaskExecutor()
        self.assertEqual(dag.run(), {})

        with self.assertRaises(ValueError):
            dag.run(workers_max=0)
        with self.assertRaises(ValueError):
            dag.add_task("", lambda _deps: 1)
        with self.assertRaises(ValueError):
            dag.add_task("self", lambda _deps: 1, dependencies=("self",))

        dag.add_task("a", lambda _deps: 1)
        with self.assertRaises(ValueError):
            dag.add_task("a", lambda _deps: 2)

        # Missing dependency must raise KeyError before running any task
        ran: list[str] = []
        dag_missing = DAGTaskExecutor()
        dag_missing.add_task("ok", lambda _deps: ran.append("ok"))
        dag_missing.add_task("bad", lambda _deps: ran.append("bad"), dependencies=("nope",))
        with self.assertRaises(KeyError):
            dag_missing.run()
        self.assertEqual(ran, [])

        # Indirect cycle must raise CycleError before running any task
        dag_cycle = DAGTaskExecutor()
        dag_cycle.add_task("root", lambda _deps: ran.append("root"))
        dag_cycle.add_task("x", lambda _deps: ran.append("x"), dependencies=("z",))
        dag_cycle.add_task("y", lambda _deps: ran.append("y"), dependencies=("x",))
        dag_cycle.add_task("z", lambda _deps: ran.append("z"), dependencies=("y",))
        with self.assertRaises(CycleError):
            dag_cycle.run()
        self.assertEqual(ran, [])

    def test_diamond_dag_dependency_passing_and_parallelism(self) -> None:
        dag = DAGTaskExecutor()
        barrier = threading.Barrier(2, timeout=2.0)
        call_counts: dict[str, int] = {"a": 0, "b": 0, "c": 0, "d": 0}
        count_lock = threading.Lock()

        def run_task_a(deps: dict[str, object]) -> int:
            self.assertEqual(deps, {})
            with count_lock:
                call_counts["a"] += 1
            return 10

        def run_task_b(deps: dict[str, object]) -> int:
            barrier.wait()
            with count_lock:
                call_counts["b"] += 1
            a_val = deps["a"]
            assert isinstance(a_val, int)
            return a_val + 5

        def run_task_c(deps: dict[str, object]) -> int:
            barrier.wait()
            with count_lock:
                call_counts["c"] += 1
            a_val = deps["a"]
            assert isinstance(a_val, int)
            return a_val * 3

        def run_task_d(deps: dict[str, object]) -> int:
            with count_lock:
                call_counts["d"] += 1
            b_val = deps["b"]
            c_val = deps["c"]
            assert isinstance(b_val, int) and isinstance(c_val, int)
            return b_val + c_val

        dag.add_task("a", run_task_a)
        dag.add_task("b", run_task_b, dependencies=("a",))
        dag.add_task("c", run_task_c, dependencies=("a",))
        dag.add_task("d", run_task_d, dependencies=("b", "c"))

        results = dag.run(workers_max=2)
        self.assertEqual(results, {"a": 10, "b": 15, "c": 30, "d": 45})
        self.assertEqual(call_counts, {"a": 1, "b": 1, "c": 1, "d": 1})

    def test_failure_propagates_and_skips_downstream(self) -> None:
        dag = DAGTaskExecutor()
        downstream_ran = False

        def fail_task(_deps: dict[str, object]) -> object:
            raise RuntimeError("step failed")

        def run_downstream(_deps: dict[str, object]) -> object:
            nonlocal downstream_ran
            downstream_ran = True
            return "never"

        dag.add_task("first", lambda _deps: "ok")
        dag.add_task("second", fail_task, dependencies=("first",))
        dag.add_task("third", run_downstream, dependencies=("second",))

        with self.assertRaises(TaskExecutionError) as ctx:
            dag.run(workers_max=2)

        self.assertEqual(ctx.exception.task_id, "second")
        self.assertIsInstance(ctx.exception.cause, RuntimeError)
        self.assertFalse(downstream_ran)


if __name__ == "__main__":
    unittest.main()
