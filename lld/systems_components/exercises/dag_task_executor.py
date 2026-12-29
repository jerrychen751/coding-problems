"""
DAG Workflow Executor

Design a Directed Acyclic Graph (DAG) workflow executor that validates dependency
graphs upfront, passes dependency outputs into downstream tasks, runs independent ready
tasks in parallel up to workers_max, and halts downstream execution if a task fails.

Public API:

- CycleError(Exception): raised by run() if the registered task graph contains a cycle.
- TaskExecutionError(Exception): raised by run() when any task raises an exception.
  Stores attributes:
  - task_id: str (the failing task's id)
  - cause: Exception (the original exception raised by the task)
- DAGTaskExecutor(): creates an empty workflow graph.
- add_task(task_id: str, fn: Callable[[dict[str, object]], object],
  dependencies: Iterable[str] = ()) -> None:
  - Raises ValueError if task_id is empty, already registered, or lists itself in
    dependencies.
  - Registers fn to run only after every dependency in dependencies has succeeded.
  - When invoked, fn receives a dict mapping each declared dependency id to its
    computed return value (empty dict if the task has no dependencies).
- run(workers_max: int = 1) -> dict[str, object]:
  - Raises ValueError if workers_max <= 0.
  - Validates BEFORE running any task that:
    1. Every declared dependency has been registered (raises KeyError if any is missing).
    2. The graph is acyclic (raises CycleError if any cycle exists).
  - Returns {} immediately if no tasks are registered.
  - Executes every task once after all of its dependencies complete. When
    workers_max > 1, independent ready tasks run concurrently across worker threads.
  - If a task raises an Exception, does not launch any downstream dependents (or new
    unstarted tasks), waits for already-running tasks to finish, and raises
    TaskExecutionError(task_id, cause).
  - On full success, returns a dict mapping every task_id to its return value.

Follow-up Extensions:

1. Support per-task retry policies and execution timeouts.
2. Allow conditional branches where a task may return a Skip marker that skips
   downstream nodes cleanly.
3. Cache completed task outputs across reruns when upstream inputs are unchanged.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable


class CycleError(Exception):
    pass


class TaskExecutionError(Exception):
    def __init__(self, task_id: str, cause: Exception) -> None:
        self.task_id = task_id
        self.cause = cause
        super().__init__(f"Task {task_id!r} failed: {cause}")


class DAGTaskExecutor:
    def __init__(self) -> None:
        raise NotImplementedError

    def add_task(
        self,
        task_id: str,
        fn: Callable[[dict[str, object]], object],
        dependencies: Iterable[str] = (),
    ) -> None:
        raise NotImplementedError

    def run(self, workers_max: int = 1) -> dict[str, object]:
        raise NotImplementedError
