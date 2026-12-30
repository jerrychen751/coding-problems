# DAG Workflow Executor - Interviewer Spec

- **Source:** lld/components/todo_dag_task_executor.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Directed Acyclic Graph (DAG) workflow executor validating missing dependencies and cycles upfront before running any task.
  - Passing declared dependency outputs (`dict[str, object]`) into downstream tasks, executing independent ready tasks concurrently up to `workers_max`.
  - Halting downstream and unstarted tasks on failure while waiting for already-running tasks to finish and raising `TaskExecutionError(task_id, cause)`.
  - Operations: `add_task(task_id, fn, dependencies=())` and `run(workers_max=1)`.
- **Out of scope:**
  - Per-task retries and timeouts, conditional `Skip` branch markers, and caching task outputs across reruns (save for follow-up wrenches).
  - Distributed execution across worker nodes, persistence, or dynamic graph mutation while `run()` is executing.

## Opening Prompt (Given Upfront)

Design and implement an in-memory DAG workflow executor. Callers register named tasks along with their dependencies and functions; when `run(workers_max)` is called, the executor validates the graph, runs each task once all its dependencies succeed (passing their outputs in), runs independent ready tasks concurrently up to `workers_max`, and stops launching new work if any task fails. Clarify validation timing, dependency argument shapes, failure handling, and concurrency rules before sketching your design.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Each task has a non-empty unique `task_id: str`, a callable `fn: Callable[[dict[str, object]], object]`, and an iterable of dependency IDs `dependencies: Iterable[str] = ()`.
  - When invoked, `fn` receives a `dict[str, object]` containing ONLY its declared dependency IDs mapped to their computed return values (an empty dict `{}` if the task has no dependencies).
  - Tasks may be registered via `add_task` in ANY order (a task may declare a dependency whose `add_task` call happens later); full graph integrity is validated at `run()` time.
- **Core Business Rules & Limits**
  - Upfront validation in `run(workers_max=1)` MUST happen BEFORE executing ANY task:
    1. Validate `workers_max > 0` (raises `ValueError` otherwise).
    2. Validate every declared dependency across all tasks is registered (raises `KeyError` if any is missing; zero tasks may have executed).
    3. Validate the graph contains no cycles (raises `CycleError` if any cycle exists, even if an unrelated root task has no dependencies; zero tasks may have executed).
  - Empty graph: `run()` returns `{}` immediately if no tasks are registered (after checking `workers_max > 0`).
  - Execution: every task runs exactly once after all its dependencies complete. When `workers_max > 1`, independent ready tasks (such as branches `b` and `c` in a diamond `a -> {b, c} -> d`) execute concurrently across worker threads.
  - Failure semantics: if any task raises an `Exception`, the executor must NOT launch any downstream dependents or any other unstarted ready tasks, must wait cleanly for any already-running sibling tasks to finish, and must raise `TaskExecutionError(task_id, cause)` storing the failing `task_id` and original `cause` exception.
  - On full success, `run()` returns `dict[str, object]` mapping every `task_id` to its return value.
- **Exact Boundaries & Edge Cases**
  - `add_task` raises `ValueError` if `task_id` is empty (`""`), already registered, or lists `task_id` itself in `dependencies` (self-loop).
  - Duplicate dependency IDs in `dependencies` (e.g., `dependencies=("a", "a")`) should be deduplicated cleanly so remaining dependency counts stay accurate.
  - An indirect cycle coexisting with a valid acyclic root (e.g., `root` plus `x -> y -> z -> x`) must raise `CycleError` WITHOUT running `root`.
  - A missing dependency in one task must raise `KeyError` WITHOUT running any other valid task.
  - `TaskExecutionError` must expose `.task_id` (str) and `.cause` (the original `Exception` instance).
  - Calling `run()` more than once on the same `DAGTaskExecutor` should work cleanly (do not destructively mutate the registered graph definition during `run()`).
  - A task returning `None` is a valid result and must still be recorded in the results dict and passed to downstream dependents.
- **API, Return Values & Error Contracts**
  - `CycleError(Exception)`: raised by `run()` if the graph contains a cycle.
  - `TaskExecutionError(Exception)`: attributes `task_id: str` and `cause: Exception`.
  - `DAGTaskExecutor()`: empty workflow graph.
  - `add_task(task_id: str, fn: Callable[[dict[str, object]], object], dependencies: Iterable[str] = ()) -> None`: raises `ValueError` on empty, duplicate, or self-dependent `task_id`.
  - `run(workers_max: int = 1) -> dict[str, object]`: raises `ValueError`, `KeyError`, `CycleError`, or `TaskExecutionError`.
- **Time, Persistence & Concurrency Scope**
  - Real multi-threaded concurrency when `workers_max > 1` is IN SCOPE (e.g., verified via a `threading.Barrier` across sibling branches).
  - Purely in-memory; no clock or persistence required.
- **Scale & Non-Functional Targets**
  - Validation (missing dependency + cycle detection) should run in O(V + E) time.
  - Task dispatch should wake newly unblocked downstream tasks proportionally to their direct dependents upon completion, without busy-polling loops.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Cycle detection algorithm:** If asked whether to validate cycles with Kahn's topological sort (in-degree queue) vs. 3-color DFS, bounce back: ask which one also gives you the initial in-degree counts and ready set needed for execution.
- **Parallel execution coordination:** Ask whether to coordinate ready tasks via `concurrent.futures.ThreadPoolExecutor` + `wait(..., FIRST_COMPLETED)` (or `as_completed`/callbacks) vs. a custom worker pool + `Condition` queue, and how each handles stopping new submissions immediately on first failure while still waiting for in-flight tasks.
- **Isolating dependency inputs:** Ask why building a fresh `dep_inputs = {dep: results[dep] for dep in task.deps}` per task avoids passing the entire global `results` dict (which could be concurrently mutated or leak undeclared dependencies).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Per-task retries & timeouts):** "Flaky network tasks need configurable `max_retries` and `timeout_ms` per task. How do you integrate retries without blocking other ready tasks in the worker pool, and what happens if a timed-out Python thread is still running in the background?"
- **Wrench 2 (Conditional `Skip` propagation & result caching):** "A branch task may return a `Skip` sentinel meaning downstream tasks depending on it should be skipped rather than failed (unless a downstream task has an `any_parent` trigger). Separately, how would you cache task outputs across reruns when upstream inputs have not changed?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace a diamond graph `a -> {b, c} -> d` where `b` and `c` both call `barrier.wait()` on a 2-thread barrier and `run(workers_max=2)` is invoked, and also trace a graph with `root` plus cycle `x -> y -> z -> x`."
- **Level 2 (Constraint/Property):** "Validation must complete over the entire graph BEFORE launching a single task, and during execution a task becomes ready the moment its count of unfinished dependencies drops to zero."
- **Level 3 (Conceptual Pivot):** "Deduplicate each task's dependencies into a set, verify all referenced IDs exist, run Kahn's algorithm on a copy of in-degrees to verify all V nodes are visited (else raise `CycleError`), then drive execution from a live `in_degree` map and `dependents` adjacency list using `ThreadPoolExecutor(max_workers=workers_max)`."
- **Level 4 (Direct Rescue):** "In `run(workers_max)`: check `workers_max > 0`, verify every `dep in self._tasks` (raising `KeyError`), and verify Kahn's topological sort visits `len(self._tasks)` nodes (else `CycleError`). Then initialize `remaining_deps = {t: len(deps)}`, submit all `remaining_deps == 0` tasks to `ThreadPoolExecutor(max_workers=workers_max)` tracking `in_flight: dict[Future, str]`, loop with `concurrent.futures.wait(in_flight, return_when=FIRST_COMPLETED)`: on exception record the first `TaskExecutionError` and stop submitting new tasks while draining remaining `in_flight`; on success record `results[tid]`, decrement `remaining_deps` of each dependent, and submit newly zero-degree dependents if no failure occurred."

## Optimal Clarifying Questions (Candidate Checklist)

- **Registration order and validation timing:** "Can tasks be added before their dependencies are registered, with full missing-dependency (`KeyError`) and cycle (`CycleError`) validation happening upfront inside `run()` before any task executes?" (Default: yes; self-loops, empty IDs, and duplicate IDs fail immediately in `add_task`.)
- **Dependency output argument shape:** "Should each task receive only a dict of its declared dependency outputs (`{dep_id: value}`), or the full workflow results map?" (Default: only declared dependencies; `{}` for root tasks.)
- **Failure and cancellation semantics:** "When a task raises an exception, should we immediately stop scheduling downstream and unstarted tasks, wait cleanly for already-running tasks, and raise `TaskExecutionError(task_id, cause)`?" (Default: yes.)
- **Parallelism and repeatability:** "Must independent ready tasks run concurrently when `workers_max > 1`, and should calling `run()` multiple times on the same executor work cleanly without mutating the graph?" (Default: yes.)
- **Retries, timeouts, and skips:** "Are per-task retries, timeouts, and conditional `Skip` propagation out of scope for the baseline?" (Default: yes; save for follow-up wrenches.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
CycleError (Exception)

TaskExecutionError (Exception)
  - task_id: str
  - cause: Exception

DAGTaskExecutor
  - _tasks: dict[str, tuple[Callable[[dict[str, object]], object], frozenset[str]]]
  --------------------------------
  + add_task(task_id, fn, dependencies=()) -> None
  + run(workers_max=1) -> dict[str, object]
  - _validate_and_build_graph() -> tuple[dict[str, int], dict[str, list[str]]]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Using `concurrent.futures.ThreadPoolExecutor` + `wait(..., return_when=FIRST_COMPLETED)` driven by Kahn's topological in-degree table solves graph validation, parallel diamond execution, and fail-fast draining cleanly in ~65 lines without re-implementing a custom thread pool.
- Deduplicating `dependencies` into a `frozenset[str]` on `add_task` keeps `_tasks` immutable across repeated `run()` calls and prevents double-counting duplicate edges.
- Skip DAG node/edge wrapper classes, persistent workflow state machines, and retry/timeout schedulers until follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_tasks` maps `task_id -> (fn, frozenset(dependencies))`; `run()` builds fresh local `in_degree: dict[str, int]` and `dependents: dict[str, list[str]]` per invocation so `run()` is safely repeatable.
- **Invariants:** Upfront validation runs Kahn's topological sort over all nodes before submitting a single future, guaranteeing zero side effects on `KeyError` or `CycleError`; every task receives an isolated `{dep: results[dep]}` dict; once `first_error` is set, zero new futures are submitted while all in-flight futures drain before exiting the executor context.
- **Thread safety:** Main coordinator thread owns `in_degree`, `results`, and future submission; worker threads only execute pure `fn(dep_inputs)` with isolated input dicts, avoiding shared-state lock contention.
- **Complexity:** Validation is O(V + E) time; execution overhead is O(V + E) plus task runtime across `workers_max` threads; space is O(V + E).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait


class CycleError(Exception):
    pass


class TaskExecutionError(Exception):
    def __init__(self, task_id: str, cause: Exception) -> None:
        self.task_id = task_id
        self.cause = cause
        super().__init__(f"Task {task_id!r} failed: {cause}")


class DAGTaskExecutor:
    def __init__(self) -> None:
        self._tasks: dict[str, tuple[Callable[[dict[str, object]], object], frozenset[str]]] = {}

    def add_task(
        self,
        task_id: str,
        fn: Callable[[dict[str, object]], object],
        dependencies: Iterable[str] = (),
    ) -> None:
        deps = frozenset(dependencies)
        if not task_id or task_id in self._tasks or task_id in deps:
            raise ValueError("invalid, duplicate, or self-dependent task_id")
        self._tasks[task_id] = (fn, deps)

    def _validate_and_build_graph(self) -> tuple[dict[str, int], dict[str, list[str]]]:
        in_degree: dict[str, int] = {}
        dependents: dict[str, list[str]] = {tid: [] for tid in self._tasks}
        for tid, (_, deps) in self._tasks.items():
            for dep in deps:
                if dep not in self._tasks:
                    raise KeyError(dep)
                dependents[dep].append(tid)
            in_degree[tid] = len(deps)
        check_deg = dict(in_degree)
        queue = deque(tid for tid, deg in check_deg.items() if deg == 0)
        visited = 0
        while queue:
            cur = queue.popleft()
            visited += 1
            for nxt in dependents[cur]:
                check_deg[nxt] -= 1
                if check_deg[nxt] == 0:
                    queue.append(nxt)
        if visited != len(self._tasks):
            raise CycleError("task graph contains a cycle")
        return in_degree, dependents

    def run(self, workers_max: int = 1) -> dict[str, object]:
        if workers_max <= 0:
            raise ValueError("workers_max must be positive")
        if not self._tasks:
            return {}
        in_degree, dependents = self._validate_and_build_graph()
        results: dict[str, object] = {}
        first_error: TaskExecutionError | None = None
        with ThreadPoolExecutor(max_workers=workers_max) as pool:
            in_flight: dict[Future[object], str] = {}
            for tid, deg in in_degree.items():
                if deg == 0:
                    fn, _ = self._tasks[tid]
                    in_flight[pool.submit(fn, {})] = tid
            while in_flight:
                done, _ = wait(in_flight, return_when=FIRST_COMPLETED)
                for fut in done:
                    tid = in_flight.pop(fut)
                    exc = fut.exception()
                    if exc is not None:
                        if first_error is None and isinstance(exc, Exception):
                            first_error = TaskExecutionError(tid, exc)
                        continue
                    results[tid] = fut.result()
                    if first_error is not None:
                        continue
                    for nxt in dependents[tid]:
                        in_degree[nxt] -= 1
                        if in_degree[nxt] == 0:
                            fn, deps = self._tasks[nxt]
                            dep_inputs = {d: results[d] for d in deps}
                            in_flight[pool.submit(fn, dep_inputs)] = nxt
        if first_error is not None:
            raise first_error
        return results
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_dag_task_executor`.
- **Upfront validation with zero side effects:** Empty/duplicate/self-loop `task_id` and `workers_max <= 0` raise `ValueError`; missing dependency raises `KeyError` and indirect cycle (`root` + `x -> y -> z -> x`) raises `CycleError` without running any task.
- **Empty graph:** `DAGTaskExecutor().run()` returns `{}`.
- **Diamond DAG parallelism and dependency isolation:** `a -> {b, c} -> d` passes exact declared dependency outputs (`{}` for `a`, `{"a": 10}` for `b`/`c`, `{"b": 15, "c": 30}` for `d`) and runs `b` and `c` concurrently past a 2-thread `Barrier`, executing each node exactly once.
- **Failure propagation and downstream halt:** When `"second"` raises `RuntimeError`, `"third"` never runs and `run()` raises `TaskExecutionError` with `.task_id == "second"` and `isinstance(.cause, RuntimeError)`.
