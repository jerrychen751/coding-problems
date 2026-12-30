# Feature Flag and Percentage Rollout Engine - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** In-memory feature flag evaluation engine supporting boolean flags with: global kill switches (master enabled/disabled toggle), explicit per-user allowlist and denylist overrides, ordered attribute targeting rules (for example, `country == "US"`, `plan in {"pro", "enterprise"}`, `app_version >= 2`), deterministic sticky percentage rollouts hashed by `(flag_key, user_id)` so independent flags do not correlate, and safe fallback defaults on missing flags or incomplete/invalid evaluation contexts.
- **Out of scope:** Multi-variant A/B/n experiments with weighted string/JSON payloads (held as a wrench), atomic hot-reload of versioned flag configs under concurrent reads (held as a wrench), remote config polling/network transport, and analytics exposure logging pipelines.

## Opening Prompt (Given Upfront)

Design an in-memory feature flag and percentage rollout evaluation engine. Product teams should be able to configure flags with a kill switch, explicit user allow and deny overrides, attribute targeting rules, and gradual percentage rollouts. Evaluation must be deterministic and sticky per user, avoid correlating rollouts across independent flags, and fail safely to a fallback default if a flag is missing or context attributes are invalid.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Each flag is identified by a unique non-empty `flag_key` (string) and evaluates to a boolean (`True` or `False`) in the baseline.
  - An `EvaluationContext` carries an optional `user_id` (string) and an optional `attributes` dictionary (for example, `{"country": "US", "plan": "pro", "beta": True, "age": 24}`).
  - A `FlagConfig` includes: `flag_key`, `enabled` (kill switch boolean), `default_value` (fallback boolean), `deny_users` (set of user IDs), `allow_users` (set of user IDs), ordered `rules` (each with condition clauses using operators `EQ`, `NEQ`, `IN`, `NOT_IN`, `GT`, `GTE`, `LT`, `LTE`, `CONTAINS` and a boolean outcome or rule rollout percentage), and `rollout_percentage` (`float` in `[0.0, 100.0]`).
- **Core Business Rules & Limits**
  - Strict evaluation precedence order (highest to lowest):
    1. **Unknown flag:** return caller-supplied `default` (never crash application code in production).
    2. **Kill switch (`enabled == False`):** immediately return `False` (or `flag.off_value`, defaulting to `False`), overriding allowlists, rules, and rollouts so an emergency shutoff works unconditionally.
    3. **Explicit user overrides:** check `deny_users` before `allow_users` (deny wins if a user accidentally appears in both) when `user_id` is provided.
    4. **Attribute targeting rules:** evaluate rules in configured priority order; the first rule whose conditions all match (logical AND within a rule) determines the result (either a direct boolean or that rule's own percentage rollout).
    5. **Default percentage rollout:** if `user_id` is present, deterministically bucket `(flag_key, user_id)` into `[0, 100)` (or `[0, 10_000)`) and return `True` if `bucket < rollout_percentage`.
    6. **Fallback:** if `user_id` is missing/empty and no earlier rule matched, return `flag.default_value` (or caller `default`).
  - Stickiness and monotonicity: if a flag's rollout percentage increases from 10% to 25%, every user who received `True` at 10% MUST continue receiving `True` at 25% (no flickering).
  - Cross-flag independence: a user who falls into the first 5% of `flag_a` must NOT automatically fall into the first 5% of `flag_b`; bucketing must incorporate `flag_key` (or a per-flag salt) along with `user_id`.
- **Exact Boundaries & Edge Cases**
  - Validation on flag registration/update: reject empty `flag_key`, `rollout_percentage < 0` or `> 100`, or invalid rule operators with `ValueError`.
  - Percentage boundary checks: `0%` rollout MUST return `False` for every user; `100%` rollout MUST return `True` for every user (strict `<` against bucket in `[0, 100)` or `[0, 10_000)` handles both `0` and `100` cleanly!).
  - Missing or mismatched context attributes in a rule condition (for example, rule checks `age >= 18`, but `context.attributes` omits `"age"` or has `"age": "unknown"`): that condition evaluates to `False` (non-match) without throwing `KeyError` or `TypeError`, letting evaluation fall through safely to subsequent rules or defaults.
  - Deterministic cross-process bucketing: must NOT use Python's salted `hash()`, because restarts or different worker processes would flip users between enabled and disabled.
  - Returning optional evaluation reason metadata (for example, `evaluate_with_reason` returning `(value, reason)` such as `KILL_SWITCH`, `DENY_LIST`, `ALLOW_LIST`, `RULE_MATCH`, `PERCENTAGE_ROLLOUT`, `DEFAULT`) is valuable for debugging and testing.
- **API, Return Values & Error Contracts**
  - `register_flag(config: FlagConfig) -> None` (or `upsert_flag`), `delete_flag(flag_key: str) -> bool`
  - `evaluate(flag_key: str, context: EvaluationContext | None = None, default: bool = False) -> bool`
  - Optional `evaluate_detail(flag_key, context=None, default=False) -> EvaluationResult(value, reason, rule_id)`
  - Configuration APIs raise `ValueError` on invalid config; `evaluate` never raises on unknown flags or malformed attribute values (returns safe default).
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; single-threaded synchronous baseline; no clock dependency in the baseline.
- **Scale & Non-Functional Targets**
  - `evaluate` should be fast (microseconds: O(R * C) where R is rules on that flag and C is clauses per rule, O(1) for kill switch / allowlist / rollout).
  - Expect hundreds of flags and millions of evaluations per second across services.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Hash bucketing precision and function: integer percentage `0..100` vs. basis points `0..10_000` (enabling `0.1%` canary rollouts), and deterministic hash choice (SHA-256 / Blake2b / MurmurHash3) over `f"{flag_key}:{user_id}"` vs. optional explicit per-flag `salt`.
- Rule condition modeling: declarative structured predicates (`(attribute, operator, expected_value)`) supporting `EQ`, `NEQ`, `IN`, `NOT_IN`, `GT`, `GTE`, `LT`, `LTE`, `CONTAINS` vs. arbitrary callable predicates (serializability and safety tradeoffs).
- Precedence when a user is in both `allow_users` and `deny_users`, and whether `enabled == False` overrides `allow_users` (emergency kill switch vs. internal QA bypass).
- Immutable config objects vs. mutable flag records and defensive copying so callers cannot mutate registered flags accidentally.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Multi-Variant A/B/n Experiments):** Extend flags beyond booleans to weighted multi-variant experiments (for example, `control: 50%`, `variant_a: 30%`, `variant_b: 20%`, returning typed payloads). Ask how to validate weights, map the hash bucket onto cumulative weight intervals, and keep variant assignments minimally disruptive if weights adjust.
- **Wrench 2 (Atomic Config Hot-Reload Under Concurrent Reads):** Flag configs are pushed as full snapshots every 30 seconds while hundreds of threads call `evaluate()` continuously. Ask how to apply a new config snapshot atomically with versioning (so a single evaluation or request sees a consistent config version, readers do not block writers, and invalid snapshots are rejected before swap).

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose you bucket users using `hash(user_id) % 100 < rollout_pct`. Name two bugs with that line in a multi-process production service running 20 independent feature flags.
- **Level 2 (Constraint/Property):** Combining `flag_key` and `user_id` into a deterministic digest isolates flags from each other and survives restarts, while mapping that digest to `[0, 10_000)` and comparing strictly `< int(rollout_pct * 100)` guarantees `0%` is always false, `100%` is always true, and raising the percentage never drops existing users.
- **Level 3 (Conceptual Pivot):** Implement `evaluate` as a short-circuiting pipeline in strict precedence order (unknown -> kill switch -> deny -> allow -> ordered rules -> percentage rollout -> fallback), wrapping attribute comparisons in safe type-checked helpers that return `False` instead of raising on missing or incompatible types.
- **Level 4 (Direct Rescue):** Compute deterministic bucket via `digest = hashlib.sha256(f"{flag_key}:{user_id}".encode()).digest()` and `bucket = int.from_bytes(digest[:4], "big") % 10_000`; return `bucket < round(rollout_pct * 100)`. Evaluate a flag in exact order: (1) missing flag -> `default`; (2) `not flag.enabled` -> `False`; (3) `user_id in flag.deny_users` -> `False`; (4) `user_id in flag.allow_users` -> `True`; (5) first rule where every `(attr, op, target)` safely matches `context.attributes` -> return rule's value/rollout; (6) if `user_id` is non-empty -> bucket check against `flag.rollout_percentage`; (7) else `flag.default_value`.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Strict precedence hierarchy:** "Is the evaluation precedence strictly: unknown flag -> kill switch (`enabled=False`) -> `deny_users` -> `allow_users` -> ordered attribute rules -> percentage rollout -> `default_value`?" (Default assumption: yes, so kill switches and denylists override everything below.)
- **2. Rollout stickiness and cross-flag independence:** "Must raising a flag from 10% to 25% keep every previously enabled user enabled, while hashing `(flag_key, user_id)` deterministically across processes so independent flags do not correlate?" (Default assumption: yes, SHA-256 over `f"{flag_key}:{user_id}"` mapped to `[0, 10_000)`.)
- **3. Fail-safe behavior on bad context:** "When a rule compares `age >= 18` but `attributes` omits `age` or passes a string, should that clause evaluate to `False` safely instead of raising?" (Default assumption: yes, `evaluate` never crashes application code.)
- **4. Missing `user_id` during percentage rollout:** "If no targeting rule matches and `user_id` is `None`/empty, should evaluation return `flag.default_value` rather than hashing an empty string?" (Default assumption: yes.)
- **5. Scope cuts (multi-variant experiments and hot-reload):** "Are multi-variant A/B/n payloads and concurrent atomic config hot-reload out of scope for the baseline?" (Default assumption: yes, held as wrenches.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
Condition (frozen dataclass: attr, op, expected)
TargetingRule (frozen dataclass: rule_id, conditions, value=None, rollout_pct=None)
FlagConfig (frozen dataclass: flag_key, enabled, default_value, deny_users, allow_users, rules, rollout_percentage)
EvaluationContext (frozen dataclass: user_id=None, attributes=...)
EvaluationResult (frozen dataclass: value, reason, rule_id=None)

FeatureFlagEngine
  +-- _flags: dict[str, FlagConfig]
  +-- register_flag(config) -> None
  +-- delete_flag(flag_key) -> bool
  +-- evaluate(flag_key, context=None, default=False) -> bool
  +-- evaluate_detail(flag_key, context=None, default=False) -> EvaluationResult
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses frozen dataclasses + a small operator dispatch helper instead of an AST expression parser or GoF Specification/Interpreter class hierarchy (keeps rule evaluation readable, serializable, and under 60 lines).
- Uses SHA-256 mapped to basis points `[0, 10_000)` so `0%`, `100%`, and `0.1%` canary steps all work cleanly with strict `<` and zero external hash dependencies.
- Copies `allow_users`/`deny_users` into `frozenset` and `rules` into `tuple` inside `FlagConfig`, preventing external mutation without extra lock layers.

### Data Structures, Invariants & Complexity

- **Backing structures:** `dict[str, FlagConfig]` storing immutable flag definitions with `frozenset[str]` allow/deny sets and ordered `tuple[TargetingRule, ...]`.
- **Key invariants:**
  - `0.0 <= rollout_percentage <= 100.0` validated on `register_flag` (along with valid operators and non-empty `flag_key`).
  - Bucket is in `[0, 9999]`; threshold is `round(pct * 100)` in `[0, 10_000]`, so `0.0%` (`bucket < 0`) is ALWAYS `False` and `100.0%` (`bucket < 10_000`) is ALWAYS `True`.
  - Monotonicity: since `bucket(flag_key, user_id)` is constant for a given pair, increasing `rollout_percentage` is strictly monotonic.
  - `evaluate` catches type mismatches on ordered comparisons (`<`, `<=`, `>`, `>=`) and missing keys, returning `False` for that clause instead of raising.
- **Complexity:** O(1) for unknown flag, kill switch, deny/allow lookup, and hash bucketing; O(R * C) worst case for R rules with C clauses each; O(F) space for F registered flags.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

_VALID_OPS = {"EQ", "NEQ", "IN", "NOT_IN", "GT", "GTE", "LT", "LTE", "CONTAINS"}


@dataclass(frozen=True)
class Condition:
    attr: str
    op: str
    expected: Any


@dataclass(frozen=True)
class TargetingRule:
    rule_id: str
    conditions: tuple[Condition, ...]
    value: bool | None = None
    rollout_percentage: float | None = None


@dataclass(frozen=True)
class FlagConfig:
    flag_key: str
    enabled: bool = True
    default_value: bool = False
    deny_users: frozenset[str] = field(default_factory=frozenset)
    allow_users: frozenset[str] = field(default_factory=frozenset)
    rules: tuple[TargetingRule, ...] = ()
    rollout_percentage: float = 0.0


@dataclass(frozen=True)
class EvaluationContext:
    user_id: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvaluationResult:
    value: bool
    reason: str
    rule_id: str | None = None


class FeatureFlagEngine:
    def __init__(self) -> None:
        self._flags: dict[str, FlagConfig] = {}

    def register_flag(self, config: FlagConfig) -> None:
        if not config.flag_key or not (0.0 <= config.rollout_percentage <= 100.0):
            raise ValueError("invalid flag config")
        for rule in config.rules:
            if rule.rollout_percentage is not None and not (0.0 <= rule.rollout_percentage <= 100.0):
                raise ValueError("invalid rule rollout_percentage")
            if any(c.op not in _VALID_OPS for c in rule.conditions):
                raise ValueError("unsupported condition operator")
        self._flags[config.flag_key] = config

    def delete_flag(self, flag_key: str) -> bool:
        return self._flags.pop(flag_key, None) is not None

    def _in_rollout(self, flag_key: str, user_id: str, pct: float) -> bool:
        digest = hashlib.sha256(f"{flag_key}:{user_id}".encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % 10_000
        return bucket < round(pct * 100)

    def _match_condition(self, cond: Condition, attrs: dict[str, Any]) -> bool:
        if cond.attr not in attrs:
            return False
        actual, exp = attrs[cond.attr], cond.expected
        ops = {
            "EQ": lambda a, b: a == b,
            "NEQ": lambda a, b: a != b,
            "IN": lambda a, b: a in b,
            "NOT_IN": lambda a, b: a not in b,
            "CONTAINS": lambda a, b: b in a,
            "GT": lambda a, b: a > b,
            "GTE": lambda a, b: a >= b,
            "LT": lambda a, b: a < b,
            "LTE": lambda a, b: a <= b,
        }
        try:
            return bool(ops[cond.op](actual, exp))
        except (KeyError, TypeError):
            return False

    def evaluate_detail(self, flag_key: str, context: EvaluationContext | None = None, default: bool = False) -> EvaluationResult:
        flag = self._flags.get(flag_key)
        if flag is None:
            return EvaluationResult(default, "UNKNOWN_FLAG")
        if not flag.enabled:
            return EvaluationResult(False, "KILL_SWITCH")
        ctx = context or EvaluationContext()
        if ctx.user_id and ctx.user_id in flag.deny_users:
            return EvaluationResult(False, "DENY_LIST")
        if ctx.user_id and ctx.user_id in flag.allow_users:
            return EvaluationResult(True, "ALLOW_LIST")
        for rule in flag.rules:
            if all(self._match_condition(c, ctx.attributes) for c in rule.conditions):
                if rule.value is not None:
                    return EvaluationResult(rule.value, "RULE_MATCH", rule.rule_id)
                if rule.rollout_percentage is not None and ctx.user_id:
                    return EvaluationResult(self._in_rollout(flag_key, ctx.user_id, rule.rollout_percentage), "RULE_ROLLOUT", rule.rule_id)
        if ctx.user_id:
            return EvaluationResult(self._in_rollout(flag_key, ctx.user_id, flag.rollout_percentage), "PERCENTAGE_ROLLOUT")
        return EvaluationResult(flag.default_value, "DEFAULT")

    def evaluate(self, flag_key: str, context: EvaluationContext | None = None, default: bool = False) -> bool:
        return self.evaluate_detail(flag_key, context, default).value
```

### Must-Pass Verification & Edge-Case Tests

- **1. Strict precedence order:** Configure a flag where `"u1"` is in both `allow_users` and `deny_users` -> returns `False` (`DENY_LIST`); set `enabled=False` -> even `"allow_only"` user gets `False` (`KILL_SWITCH`).
- **2. Rollout boundaries (`0%` and `100%`) and monotonicity:** Test 500 user IDs: assert `0.0%` enables 0 users, `100.0%` enables all 500 users, and the set enabled at `10.0%` is a strict subset of the set enabled at `30.0%`.
- **3. Cross-flag independence:** Evaluate two flags `flag_a` and `flag_b` at `20.0%` across 1,000 users; assert the enabled user sets are NOT identical (proves `flag_key` is mixed into the hash).
- **4. Malformed/missing context safety:** Evaluate rule `age >= 18` with `attributes={}` and `attributes={"age": "twenty"}`; assert zero exceptions are raised and evaluation falls through cleanly.
- **5. Unknown flag and invalid config:** Evaluating an unregistered flag returns caller `default`; registering `rollout_percentage=105.0` or invalid operator `"REGEX"` raises `ValueError`.
