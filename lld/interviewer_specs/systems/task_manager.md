# Task Management System - Interviewer Spec

- **Source:** `lld/systems/todo_task_manager.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** User registration, task CRUD (create, update, delete), task metadata (title, description, due date, priority, status), task assignment/reassignment, reminders with due-reminder queries, multi-criteria search/filtering, marking tasks completed, per-user and per-task history/audit trail, and concurrency safety.
- **Out of scope:** Email/push notification delivery servers, recurring cron schedules (good mid-round wrench), file attachments, Kanban UI boards, OAuth/RBAC permissions beyond basic user identity, and persistent databases.

## Opening Prompt (Given Upfront)

Design an in-memory task management system. Users can create, update, delete, assign, and complete tasks, where each task has a title, description, due date, priority, and status (such as pending, in progress, completed). The system supports reminders, searching and filtering tasks by criteria like priority, due date, and assigned user, viewing task history, safe concurrent access, and clean extensibility for future features.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Users:** Each user has a unique `user_id` and display name/email.
  - **Tasks:** Each task has a unique `task_id`, `title` (non-empty), `description`, optional `due_at` timestamp, `priority` (`LOW=1`, `MEDIUM=2`, `HIGH=3`, `URGENT=4`), `status` (`PENDING`, `IN_PROGRESS`, `COMPLETED`), `created_by`, optional `assignee_id`, `created_at`, and `updated_at`.
  - **Reminders:** A reminder belongs to a task (one or more reminders per task) with a `remind_at` timestamp, recipient `user_id` (defaults to assignee or creator), and fired/pending state.
  - **History:** Track an append-only list of completed tasks per user and/or an audit log of task lifecycle events (created, updated, reassigned, completed, deleted) with timestamps and actor IDs.
- **Core Business Rules & Limits**
  - **Status transitions:** Valid lifecycle transitions are `PENDING -> IN_PROGRESS -> COMPLETED`, `PENDING -> COMPLETED`, and reopening `COMPLETED -> IN_PROGRESS` or `PENDING`.
  - **Assignment rules:** A task can be assigned to any registered user (or unassigned/`None`). Reassigning updates assignee filters cleanly without leaving stale entries under the previous assignee.
  - **Reminder triggering:** Because this is an in-memory component, expose a deterministic check/poll method (e.g., `trigger_due_reminders(now)`) that returns reminders with `remind_at <= now` that have not yet fired for non-completed, non-deleted tasks, marking them fired so each reminder fires once.
  - **Filtering & search:** Support combining optional filter criteria with AND semantics: `assignee_id`, `status`, `priority`, due-date range (`due_before`, `due_after`), and case-insensitive keyword match on title/description. Support deterministic sorting (e.g., by priority descending or due date ascending).
  - **Deletion semantics:** Deleting a task marks it deleted (removing it from active queries and cancelling its pending reminders) while preserving the audit history record.
- **Exact Boundaries & Edge Cases**
  - **Empty title or invalid user:** Reject creating/updating a task with an empty/blank title, or assigning to an unregistered `assignee_id`.
  - **Reminder on completed/deleted task:** Once a task is completed or deleted, its unfired reminders must not fire.
  - **Reminder exact boundary:** A reminder with `remind_at == now` is due and should trigger once, never a second time on subsequent calls at `>= now`.
  - **Updating fields vs. partial updates:** Partial updates (changing only priority or due date) must preserve all unspecified fields and keep any filter views consistent.
  - **Already completed / deleted task:** Marking an already completed task completed is an idempotent no-op (no duplicate history entry); updating or completing a deleted task raises an error.
- **API, Return Values & Error Contracts**
  - **Core operations:** `create_user`, `create_task`, `update_task`, `delete_task`, `assign_task`, `mark_completed`, `add_reminder`, `trigger_due_reminders(now)`, `search_tasks(filter_criteria)`, `get_task_history(task_id_or_user_id)`.
  - **Error handling:** Raise explicit domain errors for unknown `task_id`/`user_id`, empty title, invalid enum values, or modifying a deleted task.
  - **Read isolation:** Return copies/snapshots of tasks and history records so callers cannot mutate internal task fields and desynchronize secondary views.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** Inject a clock or pass explicit timestamps into operations and reminder checks so due dates and reminders are deterministically testable.
  - **Concurrency:** Multiple users may update, reassign, complete, delete, and search tasks concurrently. Concurrent updates must not leave a task listed under two assignees or let a reminder fire twice concurrently.
- **Scale & Non-Functional Targets**
  - **Target scale:** Up to ~50,000 users and ~500,000 tasks.
  - **Performance target:** Task lookup by ID and common filtered queries (by assignee or status) should avoid scanning all tasks unnecessarily, and reminder triggering should scale with due reminders rather than scanning every task in the system.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Filter extensibility:** Passing a fixed parameter list to `search_tasks(...)` vs. composing filter predicates/criteria objects so future filters (tags, overdue-only, creator) add without changing method signatures.
- **Hard delete vs. soft delete:** Physically removing deleted tasks vs. tombstoning them so audit history remains intact, and the tradeoff for memory and query filtering.
- **Optimistic vs. pessimistic concurrency on updates:** Rejecting stale concurrent edits via a task `version` field vs. last-write-wins under a lock.
- **Reminder execution model:** Pull-based `trigger_due_reminders(now)` driven by caller/scheduler vs. a background thread, and how each affects deterministic unit testing.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Task dependencies (blocking subtasks):** Tasks can declare `blocked_by` task IDs; a task cannot move to `COMPLETED` while any blocker is incomplete, and circular dependencies (`A -> B -> A`) must be rejected on update. Ask how they validate cycles and enforce completion guards.
- **Recurring tasks:** Add recurrence rules (`DAILY`, `WEEKLY`, `MONTHLY`); when a recurring task is marked `COMPLETED`, automatically create the next occurrence with shifted due date and reminders while preserving the completed instance in history.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens in your search results if a task is reassigned from Alice to Bob, or its status changes from `PENDING` to `COMPLETED`, while another thread is calling `search_tasks`?
- **Level 2 (Constraint or property reminder):** Search criteria may grow over time (tags, projects, overdue checks), and reminders should fire at most once even if `trigger_due_reminders` is called twice concurrently at the same timestamp. Which pieces of logic are currently coupled together?
- **Level 3 (Conceptual pivot):** Separate task storage and indexing from composable filter specifications, and treat reminders as their own state-tracked records that atomically flip from pending to fired when checked against the current time.
- **Level 4 (Direct rescue):** Split into `TaskService` (CRUD + atomic updates/history), `TaskFilter` / predicate composition for extensible search, and `ReminderService` (storing pending reminders ordered by `remind_at`, skipping completed/deleted tasks, and flipping fired state atomically inside a synchronized check).

## Optimal Clarifying Questions (Candidate Checklist)

- **Reminder execution model:** "Should reminders be triggered deterministically via `trigger_due_reminders(now)` (with an injectable clock) rather than a background thread?" (Default: yes, deterministic pull/poll with exact `remind_at <= now` boundary.)
- **Search & filter composition:** "Should `search_tasks` combine optional filters (`assignee_id`, `status`, `priority`, `due_before`, `due_after`, `keyword`) with AND semantics via an extensible `TaskFilter` criteria object?" (Default: yes.)
- **Deletion & audit history:** "Should `delete_task` hide the task from active searches and suppress its pending reminders while preserving its audit history?" (Default: yes, soft-delete flag `is_deleted`.)
- **Completion idempotency & reopening:** "Is `mark_completed` idempotent if already completed, and can a completed task be reopened?" (Default: yes to both.)
- **Concurrency & index consistency:** "Should concurrent task reassignment, status updates, and reminder triggering keep secondary indexes consistent and fire each reminder at most once?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
TaskManagerService (1)
  -> users: dict[str, User(user_id, name)]
  -> tasks: dict[str, Task(task_id, title, description, priority, status, due_at, created_by, assignee_id, is_deleted, updated_at)]
  -> by_assignee: dict[str | None, set[str]]   (active task_ids per assignee)
  -> by_status: dict[TaskStatus, set[str]]     (active task_ids per status)
  -> reminder_heap: list[tuple[float, str]]    (min-heap of (remind_at, reminder_id))
  -> reminders: dict[str, Reminder(reminder_id, task_id, user_id, remind_at, fired)]
  -> history: dict[str, list[HistoryEvent]]    (task_id -> events)
  -> _lock: threading.Lock, _clock: Callable[[], float]

TaskFilter (frozen) -> assignee_id, status, priority, due_after, due_before, keyword
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 15-file ceremony:** `lld/solutions/python/taskmanagementsystem/` splits `TaskState` subclasses, `TaskObserver`, `TaskSortStrategy`, `TaskList`, `Comment`, `Tag`, `ActivityLog`, and a `Singleton` `TaskManagementSystem` across 15 files, while skipping reminder scheduling and atomic index updates.
- **Composable `TaskFilter` + secondary indexes:** Passing a single `TaskFilter` dataclass (with optional extra predicate callable) keeps `search_tasks` signature stable forever, while intersecting `by_assignee` / `by_status` sets avoids scanning all 500k tasks.
- **Min-heap for O(D log R) due reminders:** Instead of scanning every task or reminder on `trigger_due_reminders(now)`, a min-heap pops only entries with `remind_at <= now`, skipping reminders whose task is completed or deleted.

### Data Structures, Invariants & Complexity

- **Synchronized secondary indexes:** Whenever `assignee_id`, `status`, or `is_deleted` changes, remove `task_id` from old index sets and add to new index sets inside `_lock` so a task never appears under two assignees or two statuses.
- **Reminder heap invariant:** Every pending reminder is pushed once onto `reminder_heap`; `trigger_due_reminders(now)` pops while `remind_at <= now` under `_lock`, flips `rem.fired = True`, and emits it only if `not task.is_deleted and task.status != COMPLETED`.
- **Read isolation:** Return `dataclasses.replace(task)` copies so callers cannot mutate live task objects and desync indexes.
- **Complexity:** `create_task`, `assign_task`, `mark_completed`, `delete_task` are O(1); `add_reminder` O(log R); `trigger_due_reminders` O(D log R) for D due reminders; `search_tasks` O(C log C) over indexed candidate set C.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, replace
from enum import Enum, IntEnum
import heapq
import threading
import time
from typing import Callable
import uuid


class Priority(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    URGENT = 4


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


@dataclass
class Task:
    task_id: str
    title: str
    description: str
    priority: Priority
    created_by: str
    assignee_id: str | None = None
    due_at: float | None = None
    status: TaskStatus = TaskStatus.PENDING
    is_deleted: bool = False
    updated_at: float = 0.0


@dataclass
class Reminder:
    reminder_id: str
    task_id: str
    user_id: str
    remind_at: float
    fired: bool = False


@dataclass(frozen=True)
class TaskFilter:
    assignee_id: str | None = None
    status: TaskStatus | None = None
    priority: Priority | None = None
    due_before: float | None = None
    keyword: str | None = None


class TaskManagerService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._users: set[str] = set()
        self._tasks: dict[str, Task] = {}
        self._by_assignee: dict[str | None, set[str]] = {}
        self._by_status: dict[TaskStatus, set[str]] = {s: set() for s in TaskStatus}
        self._reminders: dict[str, Reminder] = {}
        self._rem_heap: list[tuple[float, str]] = []
        self._history: dict[str, list[tuple[float, str]]] = {}

    def create_task(self, title: str, created_by: str, priority: Priority = Priority.MEDIUM, description: str = "", assignee_id: str | None = None, due_at: float | None = None) -> Task:
        if not title.strip() or created_by not in self._users:
            raise ValueError("Invalid title or creator")
        if assignee_id is not None and assignee_id not in self._users:
            raise ValueError("Unknown assignee")
        with self._lock:
            now = self._clock()
            t = Task(str(uuid.uuid4()), title.strip(), description, priority, created_by, assignee_id, due_at, TaskStatus.PENDING, False, now)
            self._tasks[t.task_id] = t
            self._by_assignee.setdefault(assignee_id, set()).add(t.task_id)
            self._by_status[t.status].add(t.task_id)
            self._history[t.task_id] = [(now, "CREATED")]
            return replace(t)

    def assign_task(self, task_id: str, new_assignee_id: str | None) -> Task:
        with self._lock:
            t = self._tasks.get(task_id)
            if t is None or t.is_deleted:
                raise ValueError("Task not found")
            if new_assignee_id is not None and new_assignee_id not in self._users:
                raise ValueError("Unknown assignee")
            self._by_assignee.get(t.assignee_id, set()).discard(task_id)
            t.assignee_id = new_assignee_id
            t.updated_at = self._clock()
            self._by_assignee.setdefault(new_assignee_id, set()).add(task_id)
            self._history[task_id].append((t.updated_at, f"ASSIGNED:{new_assignee_id}"))
            return replace(t)

    def trigger_due_reminders(self, now: float | None = None) -> list[Reminder]:
        ts = self._clock() if now is None else now
        fired: list[Reminder] = []
        with self._lock:
            while self._rem_heap and self._rem_heap[0][0] <= ts:
                _, rid = heapq.heappop(self._rem_heap)
                rem = self._reminders[rid]
                task = self._tasks[rem.task_id]
                if not rem.fired and not task.is_deleted and task.status != TaskStatus.COMPLETED:
                    rem.fired = True
                    fired.append(replace(rem))
        return fired
```

### Must-Pass Verification & Edge-Case Tests

- **Reassignment keeps secondary indexes clean:** Assign task to Alice, then reassign to Bob -> `search_tasks(TaskFilter(assignee_id="alice"))` returns `[]` and `assignee_id="bob"` returns `[task]`.
- **Exact reminder boundary & fire-once guarantee:** Reminder at `t=100` does not fire at `t=99`, fires once at `t=100`, and returns `[]` at `t=100` again or `t=105`.
- **Completed or deleted task suppresses pending reminders:** Adding a reminder at `t=100`, then marking the task `COMPLETED` or deleting it at `t=50` -> `trigger_due_reminders(100)` returns `[]`.
- **Idempotent completion & deleted-task guard:** Calling `mark_completed` twice logs only 1 completion event; calling `update_task` on a deleted task raises `ValueError`.
- **Multi-criteria AND search & read isolation:** Combining `assignee_id`, `priority`, `due_before`, and case-insensitive `keyword` returns exact matches; mutating returned `Task` copy does not mutate internal state.
