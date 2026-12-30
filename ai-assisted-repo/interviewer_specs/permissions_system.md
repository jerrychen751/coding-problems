# Permissions Management System - Interviewer Spec

- **Source:** `ai-assisted-repo/permissions-system/`
- **Round Type & Target Bar:** AI-Assisted Codebase Round (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Navigating the existing HR-tech permissions codebase (`employees`, `supergroups`, `permissions`) and running the existing test suite; Milestone 1: implementing transitive privilege implication (`PrivilegeGraph`) and integrating it cleanly into `PermissionService.has_permission` (including cycle safety and action-level preservation); Milestone 2: keeping supergroup memberships and permission checks accurate when employee attributes change or implementing precomputed per-user permission documents (`GUACLDocument`) with targeted invalidation on profile/group/employee updates; and adding thorough unit tests.
- **Out of scope:** Persistent SQL/NoSQL storage, distributed cache invalidation over Kafka/Redis, HTTP/gRPC API servers, UI permission editors, and multi-language parity (candidate works in one chosen language folder, e.g. `python/`).

## Opening Prompt (Given Upfront)

You are working in `ai-assisted-repo/permissions-system/` on an in-memory permission management service for an HR Tech product like Rippling. Admins assign `PermissionProfile`s containing `Privilege` grants and `Action` levels (`WRITE > REQUEST > READ`) scoped to `FULL`, `GROUP`, or `NONE`, and the service answers authorization queries such as "Does Alice have `WRITE` privilege of `run_payroll` on Bob?".

Choose your preferred language directory (e.g., `python/`), run `make` to verify the existing tests, and orient yourself in the codebase. We will evolve this prototype across a series of milestones:
- Milestone 1: Support hierarchical privilege implications so granting a parent privilege (such as `manage_payroll`) automatically implies child privileges (such as `run_payroll` and `view_paystubs`) transitively.
- Milestone 2: Optimize read-path authorization lookups (and keep results consistent when employees, supergroups, or permission profiles change).

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Core authorization tuple:** A permission check asks `(subject_employee_id, requested_action, requested_privilege, target_employee_id) -> bool`.
  - **Action hierarchy:** Strictly ordered `WRITE > REQUEST > READ`. A grant for `WRITE` satisfies `WRITE`, `REQUEST`, and `READ`; `REQUEST` satisfies `REQUEST` and `READ`; `READ` satisfies only `READ`.
  - **Scopes:**
    - `FULL`: applies to every active employee in the same company.
    - `GROUP`: applies only to active employees who are currently effective members of `scope.target_group_id` (and in the same company).
    - `NONE`: grants access to no target employees.
  - **Assignees:** A `PermissionProfile` can be assigned either directly to one `EMPLOYEE` or to a `GROUP` (every current effective member of that supergroup inherits the profile).
  - **Privilege hierarchy (Milestone 1):** Directed implication edges `parent_privilege -> child_privilege` (e.g., `admin_hr -> manage_payroll -> run_payroll`). Implication is transitive and applies to any action level granted on the parent (unless an edge optionally caps action level - default: child inherits the same granted action level, so `WRITE` on parent implies `WRITE` on child and `READ` on parent implies `READ` on child).
- **Core Business Rules & Limits**
  - **Tenant (company) isolation:** Cross-company access is ALWAYS denied, even for `FULL` scope profiles or profiles assigned across companies. Also enforce that a profile's `company_id` matches the subject/target company.
  - **Active employee requirement:** Inactive/terminated employees have zero permissions (as subject) and cannot be targeted (as target), returning `False`.
  - **Multi-profile union semantics:** If an employee receives multiple profiles (direct and/or via multiple groups), access is granted if AT LEAST ONE applicable profile grants the requested privilege (directly or via transitive implication) at a sufficient action level over a scope covering the target.
  - **Dynamic employee attribute changes (consistency rule):** If an employee's department, role, title, custom fields, or active status changes, any dynamic rule-based `Supergroup` memberships (and any cached/precomputed authorization state) must reflect the change accurately on the next `has_permission` call.
  - **GUACL / precomputed read optimization (Milestone 2):** Maintain a per-employee precomputed permission view (mapping each effective `(privilege, action)` or privilege to the effective target scope/targets) so `has_permission` does not scan all profiles and re-expand the privilege graph on every check, and incrementally recompute only affected users when a profile, supergroup, employee, or privilege edge changes.
- **Exact Boundaries & Edge Cases**
  - **Cycles in privilege implications:** Guard transitive expansion with a visited set per starting grant so cycles (`A -> B -> A`) never infinite-loop and still propagate the highest action level across the cycle cleanly.
  - **Diamond implications & action levels:** If a profile grants `READ` on `P1` and `WRITE` on `P2`, and both `P1` and `P2` imply `C`, the effective action on `C` must be the highest (`WRITE`), never overwritten by `READ`.
  - **Inactive or missing supergroups:** A profile assigned to an inactive/deleted supergroup grants nothing; a profile with `ScopeType.TARGET_GROUP` pointing to an inactive or nonexistent group covers zero targets.
  - **Self-targeting:** An employee targeting themselves (`subject == target`) follows the exact same scope and grant rules (allowed if covered by their profile's scope, denied otherwise).
  - **Profile mutation / deletion:** Updating (`upsert_profile`) or deleting (`delete_profile`) a profile must immediately take effect on subsequent `has_permission` checks (including revoking access when a profile's assignee, grants, or scope shrinks).
  - **Unknown IDs:** Unknown subject or target employee IDs return `False` cleanly rather than crashing.
- **API, Return Values & Error Contracts**
  - **Backward compatibility:** Preserve existing method signatures and behavior across `EmployeeService`, `SupergroupService`, and `PermissionService` so all starter tests continue to pass.
  - **New configuration APIs:** Add clean methods on `PrivilegeGraph` (e.g., `add_implication(parent, child)`, `expand_grants(...)`) and invalidation/refresh hooks across services as needed.
  - **Return isolation:** Reading a profile or precomputed permission view must not let callers mutate internal authorization structures directly.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** No expiring grants in baseline (good mid-round wrench).
  - **Concurrency:** Single-threaded correctness first; be ready to discuss read-heavy concurrency (many concurrent `has_permission` reads vs. occasional admin profile/group writes) and stale-read prevention.
- **Scale & Non-Functional Targets**
  - **Target scale:** ~100,000 employees across ~1,000 companies, ~5,000 supergroups, ~10,000 permission profiles, ~500 privileges, heavily read-biased (`has_permission` called 100x-1,000x more often than admin edits).
  - **AI-assisted evaluation bar:** Candidate inspects all existing services (`employees`, `supergroups`, `permissions`) and tests before prompting AI, notices existing bugs/gaps (such as missing profile `company_id` enforcement, stale supergroup membership when employees update, or stubbed `PrivilegeGraph`/`GUACLDocument`), scopes AI edits incrementally, and explains invalidation boundaries cleanly.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Cycle policy in `PrivilegeGraph`:** Rejecting cycles on `add_implication` vs. allowing general directed graphs and guarding traversal with a visited set.
- **Precomputation strategy (GUACL) vs. lazy per-user caching:** Eagerly pushing updates to affected users' `GUACLDocument`s on every admin write vs. invalidating affected user entries and lazily rebuilding on the next `has_permission` read (compare write amplification when an all-company group changes!).
- **Handling `FULL` scope inside a precomputed permission document:** Storing `FULL` symbolically rather than expanding it into every employee ID in the company (so hiring a new employee does not force rewriting every admin's document).
- **Keeping `SupergroupService` in sync with `EmployeeService`:** Registering an employee-update callback/listener vs. coordinating through a facade vs. re-evaluating lazily on reads.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Explicit `DENY` overrides & auditability (`explain_permission`):** Add explicit `DENY` grants on profiles where any matching `DENY` overrides every `ALLOW` (at that action level or below, respecting `PrivilegeGraph` implications), plus an `explain_permission(...)` method returning why access was granted or denied (which profile/group/implied privilege matched). Ask how `GUACLDocument` and action-level precedence change.
- **Large all-company group churn (blast-radius probe):** A company has 50,000 employees, and an admin updates a `PermissionProfile` assigned to the "All Employees" supergroup. Walk through the exact time/memory cost of their invalidation strategy and how to avoid a 50,000-user synchronous rebuild spike.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace two scenarios in your code: first, Profile A grants `READ` on `P1` and `WRITE` on `P2` where both imply `child_priv`, and we ask for `WRITE` on `child_priv`; second, an employee changes departments from Sales to Engineering after a supergroup was created.
- **Level 2 (Constraint or property reminder):** Look at how `has_permission` currently iterates over every profile in the system across all companies and expands grants on every read. Which inputs change rarely, and which inputs can you index or precompute per subject without expanding `FULL` scope into every employee ID?
- **Level 3 (Conceptual pivot):** Implement transitive cycle-safe expansion in `PrivilegeGraph` preserving the highest action level per privilege, enforce profile `company_id` matching, and represent each user's precomputed `GUACLDocument` by storing symbolic scopes (`FULL` or target group IDs) per `(privilege, action)` with dirty-flag invalidation on profile, group, or employee changes.
- **Level 4 (Direct rescue):** In `PrivilegeGraph`, store `parent -> set[child]` and run BFS/DFS with a visited set per starting grant to merge highest `Action` per implied privilege. In `PermissionService`, index profiles by company/assignee, keep a per-user `GUACLDocument` cache mapping `privilege -> best Action per Scope` (`FULL` or `target_group_id`), check `company_id` + active status, and invalidate affected users (via `SupergroupService` affected-member return values and profile old/new assignees) on writes.

## Optimal Clarifying Questions (Candidate Checklist)

- **Privilege implication & diamond merging:** "When parent privilege `P` implies child `C`, does `C` inherit the exact granted `Action` level, and if two paths imply `C` with `READ` and `WRITE`, does the highest action (`WRITE`) win?" (Default: yes, cycle-safe transitive expansion taking max action level.)
- **Tenant isolation & profile company check:** "Should a `PermissionProfile` apply ONLY when `profile.company_id == subject.company_id == target.company_id`?" (Default: yes - note the starter code forgets to check `profile.company_id`!)
- **Dynamic employee updates -> supergroup refresh:** "When an employee's department, level, or active flag changes in `EmployeeService`, must rule-based `Supergroup` memberships and cached permissions reflect that change on the very next `has_permission`?" (Default: yes.)
- **GUACL read-path representation (`FULL` vs. `TARGET_GROUP`):** "Should `GUACLDocument` store `FULL` symbolically rather than expanding every employee ID in the company, and lazily rebuild dirty users on read?" (Default: yes, avoids O(N) rebuild spikes on hires or all-company edits.)
- **Backward compatibility:** "Must all existing tests in `tests/test_employees.py`, `tests/test_supergroups.py`, and `tests/test_permissions.py` keep passing unchanged?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
PermissionService (permissions/engine.py)
  -> employee_service: EmployeeService (supports on-change listener callback)
  -> supergroup_service: SupergroupService (recomputes groups on employee change)
  -> privilege_graph: PrivilegeGraph (parent -> set[child] directed graph)
  -> _profiles: dict[str, PermissionProfile]
  -> _profiles_by_emp: dict[str, set[str]]     (assignee employee_id -> profile_ids)
  -> _profiles_by_group: dict[str, set[str]]   (assignee group_id -> profile_ids)
  -> _guacl_cache: dict[str, GUACLDocument]    (subject_id -> precomputed view)

GUACLDocument (permissions/guacl.py)
  -> full_grants: dict[str, Action]                     (privilege -> max Action for FULL scope)
  -> group_grants: dict[str, dict[str, Action]]         (privilege -> {target_group_id: max Action})
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Fixes the 4 exact gaps in the starter repo (`ai-assisted-repo/permissions-system/python/permissions_system/`):**
  - `permissions/privilege_graph.py` is currently a stub (`return set(base_grants)`).
  - `permissions/guacl.py` is currently `class GUACLDocument: pass`.
  - `permissions/engine.py` scans every profile across every company on every `has_permission` call AND omits `if profile.company_id != subject.company_id: continue`.
  - `employees/service.py` (`upsert_employee`, `deactivate_employee`) never notifies `SupergroupService`, so dynamic `POLICY` supergroups go stale after an employee changes department or is deactivated.
- **Lazy invalidation beats eager push for 50k-employee companies:** Deleting affected `subject_id`s from `_guacl_cache` (or bumping a company/group generation counter for huge groups) takes O(1)-O(affected) on write without rebuilding 50,000 unused documents synchronously.
- **Symbolic `FULL` scope inside `GUACLDocument`:** Keeping `full_grants: dict[str, Action]` separate from `group_grants` means hiring a new employee requires zero `GUACLDocument` rebuilds for admins with `FULL` scope!

### Data Structures, Invariants & Complexity

- **Transitive `PrivilegeGraph.expand_grants`:** Maintain `best: dict[str, Action]`. For each `PrivilegeGrant(priv, act)`, BFS/DFS from `priv` skipping nodes already visited with an action `>= act`, updating `best[node] = max(best[node], act)`. Handles cycles and diamonds in O(V + E) with exact highest-action retention.
- **Per-user `GUACLDocument` lookup:** `has_permission(sub, req_action, priv, target)` checks active + same company, fetches or lazily builds `doc = _get_or_build_guacl(sub)`, then checks (1) `doc.full_grants.get(priv)` subsumes `req_action`, else (2) any `gid, act` in `doc.group_grants.get(priv)` where `act.subsumes(req_action)` and `target in supergroup_service.get_effective_members(gid)`.
- **Targeted invalidation:**
  - `upsert_profile` / `delete_profile`: invalidate old and new assignee(s) (single employee or current members of assignee group).
  - `SupergroupService.upsert_group`: returns affected member IDs -> invalidate those users' cached `GUACLDocument`s.
  - `EmployeeService.upsert_employee` / `deactivate_employee`: trigger callback so `SupergroupService` recomputes matching company groups and invalidates affected users.
  - `PrivilegeGraph.add_implication`: clear `_guacl_cache` (rare schema write).
- **Complexity:** Warm `has_permission` is O(1) for `FULL` scope and O(G_priv) for `TARGET_GROUP` scope (typically 1-3 groups), independent of total company profiles or privilege-graph depth.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, Optional, Set
from permissions.models import Action, AssigneeType, PermissionProfile, PrivilegeGrant, ScopeType


class PrivilegeGraph:
    def __init__(self) -> None:
        self._edges: Dict[str, Set[str]] = defaultdict(set)

    def add_implication(self, parent: str, child: str) -> None:
        self._edges[parent].add(child)

    def expand_grants(self, base_grants: Set[PrivilegeGrant]) -> Dict[str, Action]:
        best: Dict[str, Action] = {}
        queue: deque[tuple[str, Action]] = deque()
        for grant in base_grants:
            prev = best.get(grant.privilege)
            if prev is None or grant.action.level > prev.level:
                best[grant.privilege] = grant.action
                queue.append((grant.privilege, grant.action))
        while queue:
            priv, act = queue.popleft()
            if best[priv].level > act.level:
                continue
            for child in self._edges.get(priv, ()):
                prev = best.get(child)
                if prev is None or act.level > prev.level:
                    best[child] = act
                    queue.append((child, act))
        return best


@dataclass
class GUACLDocument:
    subject_id: str
    full_grants: Dict[str, Action] = field(default_factory=dict)
    group_grants: Dict[str, Dict[str, Action]] = field(default_factory=lambda: defaultdict(dict))

    def add_grant(self, privilege: str, action: Action, scope_type: ScopeType, target_group_id: Optional[str]) -> None:
        if scope_type == ScopeType.FULL:
            cur = self.full_grants.get(privilege)
            if cur is None or action.level > cur.level:
                self.full_grants[privilege] = action
        elif scope_type == ScopeType.TARGET_GROUP and target_group_id:
            cur = self.group_grants[privilege].get(target_group_id)
            if cur is None or action.level > cur.level:
                self.group_grants[privilege][target_group_id] = action

    def allows(self, action: Action, privilege: str, target_id: str, get_members) -> bool:
        full_act = self.full_grants.get(privilege)
        if full_act is not None and full_act.subsumes(action):
            return True
        for gid, grp_act in self.group_grants.get(privilege, {}).items():
            if grp_act.subsumes(action) and target_id in get_members(gid):
                return True
        return False
```

### Must-Pass Verification & Edge-Case Tests

- **Transitive implication & diamond max-action merge:** `admin -> manage_payroll -> run_payroll`, and `audit -> run_payroll`; granting `READ` on `audit` and `WRITE` on `admin` grants `WRITE` (not downgraded to `READ`) on `run_payroll`.
- **Cycle safety in `PrivilegeGraph`:** Adding `A -> B -> A` and expanding `WRITE` on `A` terminates immediately and grants `WRITE` on both `A` and `B`.
- **Cross-company profile tenant isolation:** Profile with `company_id="comp_other"` assigned to `emp_alice` (in `comp_rippling_demo`) grants zero access inside `comp_rippling_demo`.
- **Dynamic employee attribute change invalidates supergroup & GUACL:** `emp_bob` moves from `ENGINEERING` to `FINANCE` via `upsert_employee` -> immediately loses `grp_eng` profile permissions and gains `grp_finance` profile permissions on next `has_permission`.
- **Profile update/deletion & inactive group cleanup:** Shrinking a profile's grants, deleting the profile, or deactivating a `TARGET_GROUP` immediately revokes previously cached access.
