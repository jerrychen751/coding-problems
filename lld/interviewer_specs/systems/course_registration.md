# University Course Registration System - Interviewer Spec

- **Source:** lld/systems/todo_course_registration.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Managing students and course offerings (course code, name, instructor, max enrollment capacity, and optional schedule slot/credits if clarified).
  - Searching courses by course code or course name.
  - Student enrollment, dropping a course, and viewing a student's registered courses (plus a course's roster).
  - Enforcing enrollment capacity, preventing duplicate enrollment, and enforcing basic per-student registration limits.
  - Thread-safe concurrent registration and drop requests without race conditions or over-enrollment.
- **Out of scope:**
  - University SSO/authentication, faculty approval overrides, tuition billing, and GPA/transcripts.
  - Multi-semester historical archival (model a single active term).
  - Prerequisites and waitlists in the initial baseline (ideal mid-round wrenches once baseline registration works).
  - UI and database persistence.

## Opening Prompt (Given Upfront)

Design a university course registration system that lets students search for courses by course code or name, register for courses, and view their registered courses. Each course has a course code, name, instructor, and maximum enrollment capacity. The system must prevent enrollment past capacity, handle concurrent registration requests safely without race conditions, maintain data consistency, and stay extensible for future rules.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Course:** Identified by unique course code (e.g., `CS3510`), with name, instructor name, max enrollment capacity (`capacity > 0`), and current enrolled students. Model one offering/section per course code for v1 (multiple sections per course code is out of scope unless asked).
  - **Student:** Identified by unique student ID and name, tracking their currently registered courses.
  - **Term:** Single active registration term; no multi-semester history needed in v1.
  - **Drop operation:** Yes, students can drop a registered course, immediately freeing a seat for other students.
- **Core Business Rules & Limits**
  - **Capacity enforcement:** Total active enrollments in a course must never exceed `max_capacity`.
  - **Duplicate enrollment:** A student cannot register for the same course twice; re-registering an already-enrolled student is rejected cleanly (or treated as a clear error without consuming a second seat).
  - **Per-student load cap:** A student may register for at most 5 courses at a time (configurable limit, default 5).
  - **Prerequisites and time conflicts:** Not required in v1 unless asked; keep the design clean so validation rules (like prerequisites or schedule time overlaps) can be plugged in easily later.
  - **Course catalog updates:** Admins can add new courses or adjust a course's max capacity; lowering capacity below the current enrolled count is rejected cleanly.
- **Exact Boundaries & Edge Cases**
  - **Last seat race:** If a course has `capacity = 30` and 29 enrolled students, and 5 students register concurrently, exactly 1 succeeds and the other 4 fail with a course-full error; enrolled count must remain 30.
  - **Student cap + last seat race:** If a student has 4/5 courses and simultaneously submits registrations for two different courses, at most 1 succeeds so the student never ends up with 6 courses, and the failed course does not leak a reserved seat.
  - **Dropping a non-enrolled course:** Attempting to drop a course the student is not enrolled in fails cleanly without changing counts.
  - **Unknown IDs / invalid capacity:** Unknown student ID, unknown course code, empty code/name, or `max_capacity <= 0` must be rejected cleanly without mutating state.
  - **Bidirectional consistency:** A student's registered-course list and a course's enrolled-student roster must always agree; no half-updated state where the course lists the student but the student does not list the course.
  - **Search behavior:** Case-insensitive substring match against course code or course name; an empty query returns all courses, and no match returns an empty collection.
- **API, Return Values & Error Contracts**
  - **Register / drop:** Return a clear confirmation/result (or boolean/receipt) on success, and raise a clear domain error (or return a structured failure) distinguishing unknown student, unknown course, already enrolled, course full, and student course-limit reached.
  - **View registered courses:** Return a read-only copy/snapshot of the student's enrolled courses so external callers cannot mutate internal enrollment state.
  - **Search courses:** Return matching course summaries including current enrolled count and remaining seats.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** No registration window deadlines required in v1 (may inject a clock if extended to add/drop deadlines).
  - **Concurrency:** Single-process multithreaded; concurrent register/drop operations across the same course or same student must remain atomic and deadlock-free.
- **Scale & Non-Functional Targets**
  - **Target scale:** Thousands of students, hundreds of courses, up to a few hundred seats per course, with bursty registration traffic right when registration opens.
  - **Latency expectations:** Checking capacity, registering, dropping, and viewing a student's courses should be fast (constant time per check, not scanning all students or all courses).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Source of truth for enrollments:** If asked whether to store enrollments on `Course`, on `Student`, or in a dedicated registration record/table, reflect back: "What consistency and query-speed tradeoffs do you see with each option?"
- **Locking granularity and deadlock prevention:** If asked whether to lock globally, per-course, or on both student and course, ask what breaks if a student registers for two courses simultaneously while another student registers for the same courses, and how they prevent deadlocks.
- **Extensibility for future rules:** If asked how to structure validation so prerequisites, credit caps, and schedule conflicts can be added later without modifying core registration code, ask what minimal abstraction keeps v1 simple while allowing new rules.
- **Search approach:** If asked whether to scan all courses or build a search index, ask what catalog size makes scanning fine vs. when indexing pays off.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Auto-promoting waitlist):** Courses now support a first-come, first-served waitlist when full. When an enrolled student drops, the earliest eligible waitlisted student (who is still under their 5-course cap and not already enrolled) must be automatically promoted into the course atomically. What new deadlock or consistency traps appear?
- **Wrench 2 (Schedule conflicts and prerequisites):** Courses now carry weekly time slots (e.g., Mon/Wed 10:00-11:15) and required prerequisite course codes, while students carry completed course history. How do you enforce both rules without cluttering the core registration method or creating race conditions?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if Student A already has 4 of 5 allowed courses and submits two concurrent threads calling `register(A, CS101)` and `register(A, CS102)` when only per-course locks exist?
- **Level 2 (Constraint or property reminder):** Registration modifies invariants on both the student (course count cap, duplicate check) and the course (enrollment capacity), so locking only one side leaves the other side open to a race.
- **Level 3 (Conceptual pivot):** Coordinate locks across both the student and the course in a deterministic global order (for example, always locking student before course, or sorting lock keys), and validate all preconditions before mutating both sides together.
- **Level 4 (Direct rescue):** Give each student and each course a lock, always acquire the student lock first and the course lock second on `register` and `drop` (never course-then-student), verify duplicate/cap/capacity before updating both records, and expose read-only copies from query methods.

## Optimal Clarifying Questions (Candidate Checklist)

- **Course offering granularity and term scope:** "Is there one offering per unique course code in a single active term, or multiple sections across semesters?" -> Default: single active term, one offering per course code.
- **Drop support and per-student limits:** "Can students drop courses to free seats immediately, and is there a max course limit per student?" -> Default: yes to drop; default cap of 5 active courses per student.
- **Prerequisites, time conflicts, and waitlists in v1:** "Should prerequisites, schedule overlaps, or waitlists be built in v1 or kept cleanly extensible?" -> Default: out of v1 baseline; design validation hooks cleanly so rules plug in later.
- **Concurrency races across both sides:** "Do we need to prevent both over-enrolling a course's last seat AND a single student concurrently registering past their 5-course cap?" -> Default: yes, enforce both invariants atomically without deadlocking.
- **Capacity reductions and duplicate enrollment:** "What happens if an admin lowers capacity below current enrollment or a student registers twice?" -> Default: reject both cleanly without mutating state.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `Student`: `student_id: str`, `name: str`, `enrolled_courses: set[str]` (`* <-> *` reference to `Course`), `lock: Lock`.
  - `Course`: `code: str`, `name: str`, `instructor: str`, `max_capacity: int`, `enrolled_students: set[str]` (`* <-> *` reference to `Student`), `lock: Lock`.
  - `RegistrationReceipt` (frozen dataclass): `student_id: str`, `course_code: str`, `timestamp: datetime`.
  - `CourseRegistrationSystem`: owns `students: dict[str, Student]` (`1 -> *`), `courses: dict[str, Course]` (`1 -> *`), `max_courses_per_student: int = 5`, `clock: Callable[[], datetime]`; methods `add_student`, `add_course`, `update_capacity`, `search_courses`, `register`, `drop`, `get_student_courses`, `get_course_roster`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/courseregistrationsystem/`) makes `CourseRegistrationSystem` a global `Singleton`, leaves `drop` and per-student caps unimplemented, keeps a dead `_notify_observers` stub, and synchronizes with a single coarse lock on `register_course` without bidirectional Student-Course consistency checks.
  - For a 45-minute Python interview, drop the Singleton and unused observer stub, use fine-grained per-student and per-course locks with a strict `student.lock -> course.lock` hierarchy, and store sets of IDs on both sides so every check is O(1) and bidirectional invariants never drift.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `students: dict[str, Student]`, `courses: dict[str, Course]`; `student.enrolled_courses: set[str]` and `course.enrolled_students: set[str]` kept in lockstep.
  - Key invariants: `course.code in student.enrolled_courses` iff `student.student_id in course.enrolled_students`; `len(course.enrolled_students) <= course.max_capacity`; `len(student.enrolled_courses) <= max_courses_per_student`; read queries return copied tuples/frozensets.
  - Concurrency boundary: every mutation (`register`, `drop`) always acquires `student.lock` first, then `course.lock` (global two-tier lock order -> provably deadlock-free). Single-entity admin edits (`update_capacity`) acquire only `course.lock`.
  - Complexity: `register` O(1); `drop` O(1); `get_student_courses` O(k) where `k <= 5`; `search_courses` O(C) over the course catalog.
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Callable

@dataclass
class Student:
    student_id: str
    name: str
    enrolled_courses: set[str] = field(default_factory=set)
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass
class Course:
    code: str
    name: str
    instructor: str
    max_capacity: int
    enrolled_students: set[str] = field(default_factory=set)
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass(frozen=True)
class CourseSummary:
    code: str
    name: str
    instructor: str
    enrolled: int
    max_capacity: int

class CourseRegistrationSystem:
    def __init__(self, max_per_student: int = 5, clock: Callable[[], datetime] | None = None) -> None:
        self._max_per_student = max_per_student
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._students: dict[str, Student] = {}
        self._courses: dict[str, Course] = {}

    def register(self, student_id: str, course_code: str) -> datetime:
        student = self._students[student_id]
        course = self._courses[course_code]
        with student.lock:
            with course.lock:
                if course_code in student.enrolled_courses:
                    raise ValueError("Already enrolled")
                if len(student.enrolled_courses) >= self._max_per_student:
                    raise ValueError("Student course limit reached")
                if len(course.enrolled_students) >= course.max_capacity:
                    raise ValueError("Course is full")
                student.enrolled_courses.add(course_code)
                course.enrolled_students.add(student_id)
                return self._clock()

    def drop(self, student_id: str, course_code: str) -> None:
        student = self._students[student_id]
        course = self._courses[course_code]
        with student.lock:
            with course.lock:
                if course_code not in student.enrolled_courses:
                    raise ValueError("Student not enrolled in course")
                student.enrolled_courses.remove(course_code)
                course.enrolled_students.remove(student_id)

    def get_student_courses(self, student_id: str) -> tuple[str, ...]:
        student = self._students[student_id]
        with student.lock:
            return tuple(sorted(student.enrolled_courses))

    def search_courses(self, query: str = "") -> list[CourseSummary]:
        q = query.strip().lower()
        results: list[CourseSummary] = []
        for c in self._courses.values():
            if not q or q in c.code.lower() or q in c.name.lower():
                with c.lock:
                    results.append(CourseSummary(c.code, c.name, c.instructor, len(c.enrolled_students), c.max_capacity))
        return results
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Last-seat race:** Course has `max_capacity = 1`; 10 students register concurrently; assert exactly 1 succeeds, `len(course.enrolled_students) == 1`, and only that 1 student lists the course.
  - **Student-cap race:** Student holds 4/5 courses and two threads concurrently call `register(S1, CS101)` and `register(S1, CS102)`; assert at most 1 succeeds, student holds 5 courses, and the rejected course does not leak a seat.
  - **Drop frees seat immediately:** Student A drops a full course; Student B immediately registers and succeeds; dropping again raises cleanly.
  - **Bidirectional snapshot safety:** Mutating the returned collection from `get_student_courses` cannot alter internal enrollment state; lowering `max_capacity` below `len(enrolled_students)` raises.
  - **Duplicate & unknown-ID rejection:** Registering twice for the same course or with unknown IDs fails cleanly without mutating either side.
