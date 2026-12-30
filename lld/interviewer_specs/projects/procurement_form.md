# Procurement Form System - Interviewer Spec

- **Source:** `lld/projects/procurement_form/`
- **Round Type & Target Bar:** AI-Assisted Codebase Round (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Navigating the existing in-memory procurement form prototype and test suite, Part 1 (extending comparison operators to support `<`, `>`, `<=`, `>=` alongside existing equality operators with safe type validation), Part 2 (supporting arbitrary nested `AND` / `OR` compound logical conditions across multiple child conditions while keeping existing single-condition callers and tests working), and comprehensive unit tests covering boundary and malformed cases.
- **Out of scope:** Parsing arbitrary raw string expression grammars (unless requested as a stretch/wrench), persistent database storage, form UI rendering, authentication/approval routing, and distributed execution.

## Opening Prompt (Given Upfront)

You are working in `lld/projects/procurement_form/` on an in-memory procurement form prototype. Run `make` to see the existing test suite. Your task has two parts:
- Part 1: Extend condition evaluation to support `<`, `>`, `<=`, and `>=` comparison operators.
- Part 2: Extend conditions to support `AND` and `OR` logical combinations that can nest arbitrarily, such as `(x > 10) AND (x < 20)` or `((department == "ENGINEERING") AND (salary > 100000) AND (...)) OR (department == "LOGISTICS")`.

Read the existing codebase and tests before making changes, keep existing behavior intact, and explain every decision you ship.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Form, Question, Answer:** A `Form` holds questions keyed by `question_id` and submitted answers keyed by `question_id`. Each question can optionally attach a visibility/eligibility condition referencing other questions on the form.
  - **Condition inputs:** Conditions are constructed programmatically using domain objects (not parsed from raw text strings unless asked later). A compound logical condition can combine two or more child conditions, and child conditions may themselves be simple comparisons or nested compound conditions.
  - **Answer value types:** Answers may be numbers (`int`, `float`), strings, booleans, or `None`/missing depending on the question format.
- **Core Business Rules & Limits**
  - **Backward compatibility:** Existing single-condition construction, evaluation, and service helper calls must continue working without breaking existing tests or callers.
  - **Form resolution at evaluation time:** A condition may be evaluated against a `Form` passed into `evaluate(form)` (overriding or supplying the target form) or against a form bound at construction. Passing a `Form` at the root of a nested logical condition must propagate cleanly down to every nested leaf condition.
  - **Ordering operator semantics (`<`, `>`, `<=`, `>=`):**
    - Ordering operators apply to comparable numeric values (`int`, `float`) - note that in Python `bool` is a subclass of `int`, so booleans must NOT be treated as numbers for `<`, `>`, `<=`, `>=`.
    - String ordering comparisons are not required (treat non-numeric values with ordering operators as returning `False` rather than crashing, or explicitly reject mismatched types consistently - default: return `False` cleanly when types are incompatible, matching the existing safe-evaluation style).
  - **Logical operator semantics:**
    - `AND` evaluates to `True` only if every child condition evaluates to `True` (short-circuiting allowed).
    - `OR` evaluates to `True` if at least one child condition evaluates to `True` (short-circuiting allowed).
    - Support N-ary child lists (2 or more children, matching `(A) AND (B) AND (C)` in the prompt) rather than restricting strictly to binary pairs if reasonable, or clearly support nesting arbitrary depth.
- **Exact Boundaries & Edge Cases**
  - **Missing question or unanswered question:** If a leaf condition references a `question_id` that does not exist on the form or has no answer yet, it evaluates to `False` (never raises an unhandled exception).
  - **Boolean vs. integer trap:** In Python, `isinstance(True, int)` is `True` and `True == 1` is `True`. Ensure `True > 0` or `False <= 5` does not accidentally evaluate as a numeric comparison!
  - **Exact boundary values:** `10 < 10` is `False`, `10 <= 10` is `True`, `10 > 10` is `False`, `10 >= 10` is `True`, including negative numbers and floating-point values (e.g., `10 == 10.0`, `9.99 < 10`).
  - **Empty child list in a logical condition:** Reject constructing an `AND`/`OR` condition with zero child conditions (raise `ValueError`) so vacuous truth bugs do not silently hide bad rules.
  - **Type mismatch on condition target value:** If a condition compares `answer > "100"` or `"ENGINEERING" > 100`, fail safely (`False` or validation error at construction) instead of letting a raw `TypeError` crash form evaluation.
  - **Deep nesting & missing form:** Evaluating a nested logical condition with `form=None` (when leaves also have no bound form) returns `False` cleanly.
- **API, Return Values & Error Contracts**
  - **Uniform evaluation contract:** Both simple conditions and compound logical conditions should share a common `evaluate(form=None) -> bool` interface so callers (including `Question.condition` and `filter_conditions_met`) do not need separate code paths for simple vs. nested conditions.
  - **Error handling:** Raise `ValueError` for invalid construction (e.g., unsupported operator, empty logical child list); return `bool` cleanly on evaluation when answers are missing or non-numeric.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory prototype; no database or serialization required in baseline.
  - **Time:** No date/time comparisons required in baseline (numeric/string values only).
  - **Concurrency:** Single-threaded evaluation is sufficient; evaluations must be pure/read-only and never mutate the `Form` or condition objects.
- **Scale & Non-Functional Targets**
  - **Target scale:** Forms with hundreds of questions and condition expressions nested up to ~10-20 levels deep.
  - **AI-assisted evaluation bar:** Candidate should read existing models, enums, conditions, service functions, and tests first, prompt AI incrementally, catch subtle bugs (like Python `bool` being an `int` subclass or `form` parameter not propagating through nested conditions), and own every line in the diff.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Modeling simple vs. compound conditions:** Unified condition interface/protocol shared by leaf and compound nodes vs. separate evaluation functions, and how that impacts `service.py` and `Question.condition`.
- **Binary vs. N-ary logical nodes:** Accepting a variable list of child conditions (`conditions: list[...]`) vs. fixed `(left, right)` pairs, given the 3-way `AND` example in `requirements.md`.
- **Type validation timing:** Rejecting non-numeric target values at condition construction time vs. returning `False` at evaluation time (and how to handle `bool` cleanly).
- **Handling `NOT_EQUAL` on missing answers:** Returning `False` when a question is unanswered vs. treating `None != "X"` as `True` (probe why unanswered questions usually should not satisfy a rule).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Add `NOT` operator + cyclic/visible-question check on `Form`:** Add unary `NOT` negation and a `form.get_visible_questions()` method that returns only questions whose condition is `None` or evaluates to `True`, plus detect if Question A's condition depends on Question B which depends on Question A (or if a hidden question's stale answer should be ignored during evaluation).
- **Add string/list operators (`IN`, `CONTAINS`) or expression serialization:** Extend the system to support `department IN ["ENGINEERING", "FINANCE"]` and serialize/deserialize a nested condition to a plain JSON-compatible dictionary without touching existing evaluation callers.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if someone creates a nested logical condition without binding a form at construction, and then calls `evaluate(form)` at the top level - or passes a boolean answer `True` into a `salary > 0` rule?
- **Level 2 (Constraint or property reminder):** Look at `service.py` and `Question.condition` - right now callers expect any condition to be evaluable with the same `evaluate(form)` call. How does introducing a separate `evaluate_logical_condition` signature affect callers?
- **Level 3 (Conceptual pivot):** Give leaf conditions and compound logical conditions the same `evaluate(form=None) -> bool` contract, pass `form` recursively to every child, support a non-empty list of children for `AND`/`OR`, and explicitly exclude `bool` when checking numeric types.
- **Level 4 (Direct rescue):** Define a shared base/protocol `BaseCondition` with `evaluate(form: Optional[Form] = None) -> bool`, guard numeric operators with `isinstance(v, (int, float)) and not isinstance(v, bool)` on both answer and target value, and implement `LogicalCondition(operator, conditions)` forwarding `form` to every child with `all(...)` / `any(...)` after rejecting empty child lists.

## Optimal Clarifying Questions (Candidate Checklist)

- **Backward compatibility with existing callers:** "Should existing `Condition`, `LogicalCondition`, `evaluate_condition`, and `filter_conditions_met` signatures and unit tests keep passing without breaking callers?" (Default: yes, unify under a shared `evaluate(form=None) -> bool` contract.)
- **N-ary vs. binary logical nesting:** "Should `LogicalCondition` accept an arbitrary non-empty list of child conditions (matching the 3-way `AND` example in `requirements.md`) while keeping any existing binary calls working?" (Default: yes, reject empty child lists with `ValueError`.)
- **Form propagation on nested trees:** "If `evaluate(form)` is called on a root `LogicalCondition` whose leaf conditions were created without a bound form, should `form` propagate recursively to every leaf?" (Default: yes.)
- **Numeric operator type safety & Python `bool` trap:** "Should `<`, `>`, `<=`, `>=` apply strictly to real numbers (`int`/`float`, explicitly excluding `bool`!) and return `False` cleanly on missing answers or type mismatches instead of raising `TypeError`?" (Default: yes.)
- **String expression parsing scope:** "Are conditions constructed programmatically via Python objects rather than parsed from raw strings in baseline?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
BaseCondition (Protocol)
  + evaluate(form: Form | None = None) -> bool
      ^
      +-- Condition(condition_id, question_id, operator: ConditionOperator, value, form=None)
      +-- LogicalCondition(condition_id, operator: LogicalOperator, conditions: Sequence[BaseCondition])

Form      -> form_id, _questions: dict[str, Question], _answers: dict[str, Answer], is_submitted
Question  -> question_id, text, question_format, options, condition: BaseCondition | None
service.py -> evaluate_condition(cond: BaseCondition, form=None), filter_conditions_met(conds, form=None)
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Fixes three real bugs/gaps in `lld/projects/procurement_form/procurement_form/procurement_form/conditions.py`:**
  - The starter's `isinstance(answer.value, (int, float))` misses Python's `bool`-is-an-`int` trap (`True > 0` evaluates `True`!) and fails to check `self.value` (causing `TypeError` when `answer.value` is `int` and `self.value` is `str`).
  - The starter's `LogicalCondition` is binary-only (`c1, c2`), lacks `form` propagation in `evaluate(form=None)`, and forced `service.py` to add a redundant `evaluate_logical_condition` function instead of polymorphism.
  - Keeping a tiny `BaseCondition` `Protocol` lets `Question.condition`, `evaluate_condition`, and `filter_conditions_met` work uniformly on arbitrarily nested trees without Visitor or AST-parser bloat!
- **Preserve backward-compatible `LogicalCondition` construction if existing tests call it:** In the starter repo (`test_procurement_form.py`), `LogicalCondition("lc1", c1, c2, LogicalOperator.AND)` and `evaluate_logical_condition(lc)` exist; a clean ground truth either supports N-ary `LogicalCondition(id, operator, conditions)` (with a small helper or compat shim if existing binary tests must stay untouched) and delegates `evaluate_logical_condition(lc, form=None)` straight to `lc.evaluate(form)`.

### Data Structures, Invariants & Complexity

- **Composite condition tree:** Leaf `Condition` nodes hold `(question_id, operator, value, form)`; internal `LogicalCondition` nodes hold `(operator: AND|OR, conditions: tuple[BaseCondition, ...])`.
- **Safe numeric helper:** `_is_number(v) -> bool` returns `isinstance(v, (int, float)) and not isinstance(v, bool)`. For `<`, `<=`, `>`, `>=`, return `False` unless both `_is_number(answer.value)` and `_is_number(self.value)` hold.
- **Key invariants:**
  - `LogicalCondition` rejects empty `conditions` at construction (`ValueError`) to prevent vacuous truth bugs.
  - Evaluation is 100% pure/read-only (never mutates `Form`, `Question`, or `Answer`) and short-circuits via Python `all(...)` / `any(...)`.
  - Unanswered or missing `question_id` always evaluates to `False` (even for `!=`).
- **Complexity:** O(N) time and O(D) recursion stack space for a tree of N nodes and nesting depth D (each leaf lookup is O(1) on `Form._questions`/`Form._answers`).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from typing import Any, Optional, Protocol, Sequence
from procurement_form.enums import ConditionOperator, LogicalOperator, NUMERIC_OPERATORS
from procurement_form.models import Form


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


class BaseCondition(Protocol):
    def evaluate(self, form: Optional[Form] = None) -> bool: ...


class Condition:
    def __init__(self, condition_id: str, question_id: str, operator: ConditionOperator, value: Any, form: Optional[Form] = None) -> None:
        self.condition_id = condition_id
        self.question_id = question_id
        self.operator = operator
        self.value = value
        self.form = form

    def evaluate(self, form: Optional[Form] = None) -> bool:
        target_form = form or self.form
        if target_form is None or target_form.get_question(self.question_id) is None:
            return False
        answer = target_form.get_answer(self.question_id)
        if answer is None:
            return False
        lhs, rhs = answer.value, self.value
        if self.operator in NUMERIC_OPERATORS:
            if not (_is_number(lhs) and _is_number(rhs)):
                return False
            if self.operator == ConditionOperator.LT:
                return lhs < rhs
            if self.operator == ConditionOperator.LTE:
                return lhs <= rhs
            if self.operator == ConditionOperator.GT:
                return lhs > rhs
            return lhs >= rhs
        if self.operator == ConditionOperator.EQUAL:
            return type(lhs) is not bool and type(rhs) is not bool and lhs == rhs or (isinstance(lhs, bool) and isinstance(rhs, bool) and lhs == rhs)
        if self.operator == ConditionOperator.NOT_EQUAL:
            return not (lhs == rhs and (isinstance(lhs, bool) == isinstance(rhs, bool)))
        return False


class LogicalCondition:
    def __init__(self, condition_id: str, operator: LogicalOperator, conditions: Sequence[BaseCondition]) -> None:
        if not conditions:
            raise ValueError("LogicalCondition requires at least one child condition")
        self.id = condition_id
        self.op = operator
        self.conditions = tuple(conditions)

    def evaluate(self, form: Optional[Form] = None) -> bool:
        if self.op == LogicalOperator.AND:
            return all(c.evaluate(form) for c in self.conditions)
        if self.op == LogicalOperator.OR:
            return any(c.evaluate(form) for c in self.conditions)
        raise ValueError(f"Unsupported logical operator: {self.op}")
```

### Must-Pass Verification & Edge-Case Tests

- **Ordering boundary values:** `10 < 10` (`False`), `10 <= 10` (`True`), `10 > 10` (`False`), `10 >= 10` (`True`), negative numbers `-5 < -1` (`True`), and mixed `int`/`float` (`9.99 < 10` -> `True`).
- **Python `bool` vs. `int` trap:** Answer `True` with `> 0`, `>= 1`, or `== 1` returns `False`; answer `1` with `> False` returns `False`; mismatched `answer="100"` with `> 50` returns `False` without raising `TypeError`.
- **Deep N-ary nesting with root `form` propagation:** `((dept == "ENGINEERING") AND (salary > 100000) AND (level >= 5)) OR (dept == "LOGISTICS")` constructed with `form=None` on every leaf evaluates accurately when `root.evaluate(form)` is called.
- **Missing / unanswered question & empty child list:** Unanswered `question_id` returns `False` for both `==` and `!=` and `<`; constructing `LogicalCondition("lc", LogicalOperator.AND, [])` raises `ValueError`.
- **Uniform service integration:** `filter_conditions_met([simple_cond, nested_logical_cond], form)` evaluates both seamlessly without branching on type.
