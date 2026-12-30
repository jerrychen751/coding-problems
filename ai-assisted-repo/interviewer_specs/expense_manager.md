# Expense Manager - Interviewer Spec

- **Source:** `ai-assisted-repo/expense-manager/`
- **Round Type & Target Bar:** AI-Assisted Codebase Round (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Exploring the existing multi-module repository (`employees`, `currency`, `policies`, `routing`, `ledger`, `expenses`) and test suite; completing the expense approval/rejection workflow (`approve_expense` and `reject_expense`) with sequential multi-step approval chain enforcement and ledger posting on final approval; extending approval routing beyond a single manager (e.g., tiered/escalation chains based on USD thresholds and manager hierarchy); and adding thorough tests across edge cases.
- **Out of scope:** Persistent SQL databases, live third-party FX APIs, real payment rail disbursements, receipt image OCR, authentication/SSO middleware, and multi-language parity (candidate chooses one language directory, e.g. `python/`).

## Opening Prompt (Given Upfront)

You are working in `ai-assisted-repo/expense-manager/` on an enterprise expense management codebase covering employee management, currency conversion, policy evaluation, approval routing, and accounting ledger posting. Choose your preferred language directory (e.g., `python/`), run `make` to inspect the existing tests, and orient yourself in the codebase.

Your first milestone is to complete the pending-expense approval and rejection workflow (`approve_expense` and `reject_expense`) end-to-end, including posting finalized expenses to the ledger. Once that is solid, we will layer on multi-step approval routing rules and additional business requirements.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Expense record states:** Expenses move from `PENDING_APPROVAL` to either `APPROVED` or `REJECTED` (auto-approved and policy-rejected expenses are already terminal on submission).
  - **Approval chain:** A pending expense holds an ordered `approver_chain` of approver IDs (employee IDs or queue IDs such as `"FINANCE_QUEUE"`), a `current_step` pointer, and an append-only `approval_history` recording each approval or rejection decision.
  - **Monetary amounts:** All monetary values use integer minor units (`amount_cents`) paired with `Currency`, normalized to `USD` via the FX service using half-up rounding at submission time.
  - **Ledger entries:** Only `APPROVED` expenses are posted to the ledger, exactly once, using their normalized USD amount and the submitter's department and expense category.
- **Core Business Rules & Limits**
  - **Sequential approval order:** Approvals must happen strictly in `approver_chain` order. Only the `current_required_approver` at `current_step` may approve or reject the expense at that step.
  - **Final approval & ledger posting:** Approving an intermediate step advances `current_step`, records the approval in `approval_history`, and keeps status `PENDING_APPROVAL`. Approving the final step transitions status to `APPROVED`, records the approval, and posts the expense to the ledger exactly once.
  - **Rejection semantics:** Any valid `current_required_approver` rejecting the expense immediately transitions the expense to `REJECTED` (terminating the chain with no further steps), records the rejection and optional reason in `approval_history`, and NEVER posts to the ledger.
  - **Multi-step routing milestone (Milestone 2, once Milestone 1 works):**
    - Expenses up to `$1,000` (`<= 100_000` cents): direct manager only (or `"FINANCE_QUEUE"` if no manager).
    - Expenses `> $1,000` and `<= $5,000`: walk up 2 levels of active managers (direct manager -> skip-level manager); if the org chart terminates early (e.g., CEO has no manager), fall back to `"FINANCE_QUEUE"` at the end so the chain still gets final oversight.
    - Expenses `> $5,000`: direct manager -> skip-level manager (if any) -> `"FINANCE_QUEUE"` always appended as final approver.
    - Never place the submitter in their own approval chain, skip inactive managers (escalating up to their manager), and guard against cycles in bad org data.
  - **Duplicate expense IDs:** Reject submitting an `expense_id` that already exists rather than silently overwriting an existing expense record or double-posting to the ledger.
- **Exact Boundaries & Edge Cases**
  - **Wrong approver or out-of-order approval:** If someone other than `current_required_approver` calls `approve_expense` or `reject_expense`, raise a clear domain error without mutating state.
  - **Acting on terminal or unknown expenses:** Approving or rejecting an unknown `expense_id`, or an expense already `APPROVED` or `REJECTED`, raises an error cleanly and never double-posts to the ledger.
  - **Inactive approver mid-flight:** If a human approver in `approver_chain` becomes inactive before approving (skipping queue IDs like `"FINANCE_QUEUE"` which are not employee records), reject their approval attempt cleanly with `ValueError` without mutating state.
  - **Empty approval chain guard:** If a pending expense somehow had an empty chain, never silently approve without authorization.
  - **Threshold boundaries:** Exact boundary `$1,000.00` (`100_000` cents) falls in the `<= $1,000` tier; `$1,000.01` (`100_001` cents) triggers the next tier. Same for `$5,000.00` (`500_000` cents).
  - **Duplicate approvers in chain:** Do not require the same approver ID to approve twice consecutively if a fallback produces a duplicate.
- **API, Return Values & Error Contracts**
  - **Existing contracts to honor:** Keep existing `ExpenseService`, `PolicyService`, `RoutingService`, `FXService`, `LedgerService`, and `EmployeeService` signatures backward-compatible so all pre-existing tests keep passing.
  - **Approval/rejection signatures:** `approve_expense(expense_id: str, approver_id: str) -> ExpenseRecord` and `reject_expense(expense_id: str, approver_id: str, reason: str = "") -> ExpenseRecord`.
  - **Error contract:** Raise `ValueError` (or domain-specific subclasses of `ValueError`) for unknown expense IDs, unauthorized approvers, invalid state transitions, and duplicate expense IDs.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process services.
  - **Time:** No wall-clock SLA timers required in Milestone 1-2 (keep deterministic; timestamps optional unless asked in a wrench).
  - **Concurrency:** Single-threaded correctness first; probe concurrency safety if two threads call `approve_expense` or `approve_expense` + `reject_expense` on the same `expense_id` simultaneously (must never advance twice or double-post to ledger).
- **Scale & Non-Functional Targets**
  - **Target scale:** Enterprise org with ~10,000 employees, ~100 departments, hundreds of policy rules, and hundreds of thousands of expenses.
  - **AI-assisted evaluation bar:** Candidate reads existing tests and service modules before prompting AI, scopes prompts cleanly per module, verifies FX/policy/routing/ledger interactions manually, and spots subtle edge cases (duplicate `expense_id`, inactive approvers, cycle guards in org traversal, ledger double-posting).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Approval chain escalation rule representation:** Hardcoding threshold branches inside `RoutingService` vs. making routing tiers/steps configurable so finance can adjust dollar thresholds without code edits.
- **Handling an approver who becomes inactive while an expense is pending:** Failing the approval and requiring rerouting/re-submission vs. dynamically resolving the next active ancestor at approval time, and how each affects auditability.
- **Record mutation vs. returning defensive copies:** Mutating `ExpenseRecord` in place vs. guarding internal state so external callers holding a returned `ExpenseRecord` cannot tamper with `status` or `approver_chain`.
- **Corporate card & budget tracking placement (if reached):** Adding a dedicated budget/card module vs. embedding spend limits inside `PolicyService` or `LedgerService`.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Department monthly spend budgets & spend caps:** Add department budgets (e.g., Engineering Hardware `$10,000` cap) where an expense that would push `approved_ledger_spend + pending_approved_pipeline` (or just approved spend) over budget must either escalate to `"FINANCE_QUEUE"` or be rejected. Ask where the check belongs and how pending vs. approved spend interacts when two expenses are approved concurrently.
- **Delegation / out-of-office approvers:** Managers can set an active delegate (`delegate_id`) while out of office; the delegate may approve on the manager's behalf (recording both the original required approver and actual actor in `approval_history`), except a delegate can never approve their own expense or chain-delegate further.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Walk through what happens in `ExpenseService` if someone calls `approve_expense` twice with the final approver's ID, or submits two different expenses with the same `expense_id`.
- **Level 2 (Constraint or property reminder):** Look closely at `ExpenseRecord` and `LedgerService.record_expense` - what fields track progress through the chain, and when exactly should an expense hit the ledger?
- **Level 3 (Conceptual pivot):** Validate existence, `PENDING_APPROVAL` status, and exact match against `current_required_approver` before mutating state; only post to the ledger when the final step completes, and keep routing logic isolated inside `RoutingService` with cycle and inactive-manager guards.
- **Level 4 (Direct rescue):** In `approve_expense`, verify record exists, status is `PENDING_APPROVAL`, and `approver_id == record.current_required_approver`; append to `approval_history`, increment `current_step`, and if `current_step == len(record.approver_chain)` flip status to `APPROVED` and call `ledger_service.record_expense(...)`. In `reject_expense`, perform the same guards, record the rejection with reason, and flip status to `REJECTED` without touching the ledger.

## Optimal Clarifying Questions (Candidate Checklist)

- **Sequential chain & final ledger posting:** "Must approvals occur strictly in `approver_chain` order (matching `current_required_approver`), posting to `LedgerService` once and only once when the final step approves?" (Default: yes; rejection terminates immediately and never posts to ledger.)
- **Duplicate `expense_id` protection:** "Should `submit_expense` reject an already-existing `expense_id` with `ValueError` instead of silently overwriting the prior record or double-posting?" (Default: yes.)
- **Multi-step routing thresholds (Milestone 2):** "Are the escalation tiers `<= $1,000` (direct manager), `$1,000.01-$5,000` (2 active management levels, falling back to `FINANCE_QUEUE` if chain is short), and `> $5,000` (up to 2 active managers + `FINANCE_QUEUE` always appended), skipping inactive managers?" (Default: yes.)
- **Inactive approver mid-flight:** "If an employee in `approver_chain` is deactivated before approving (excluding queue IDs like `FINANCE_QUEUE`), should `approve_expense` raise `ValueError`?" (Default: yes.)
- **Backward compatibility with existing tests:** "Should all existing module tests (`currency`, `employees`, `policies`, `routing`, `ledger`, `expenses`) keep passing unchanged?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ExpenseService (expenses/service.py)
  -> employee_service: EmployeeService (org hierarchy + cycle validation)
  -> fx_service: FXService             (Decimal ROUND_HALF_UP -> USD cents)
  -> policy_service: PolicyService     (unconditional > role > closest dept > priority)
  -> routing_service: RoutingService   (USD threshold tiers -> ApprovalChain)
  -> ledger_service: LedgerService     (append-only USD entries, CAPEX/OPEX, dup guard)
  -> _records: dict[str, ExpenseRecord]
  -> _lock: threading.Lock

ExpenseRecord -> expense, status (PENDING_APPROVAL|APPROVED|REJECTED), usd_amount, matched_rule_id, approver_chain, current_step, approval_history
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Respect the existing 6-module repo architecture without inventing extra layers:** Keep `ExpenseService` focused on workflow orchestration (`submit_expense`, `approve_expense`, `reject_expense`) and isolate escalation logic purely inside `RoutingService.build_approval_chain` instead of introducing workflow-engine abstractions or event buses.
- **Fix subtle gaps in starter `expenses/service.py` and `routing/service.py`:**
  - Starter `submit_expense` overwrites `self._records[expense.expense_id]` on duplicate IDs instead of raising `ValueError`.
  - Starter `RoutingService.build_approval_chain` only checks `emp.manager_id` without checking `mgr.is_active` or USD escalation tiers.
  - Starter `approve_expense` and `reject_expense` raise `NotImplementedError`.
- **Reuse `EmployeeService.get_management_chain` cleanly:** It already handles cycle safety; filtering `[m.employee_id for m in chain if m.is_active and m.employee_id != submitter_id]` handles inactive-manager skipping in 2 lines.

### Data Structures, Invariants & Complexity

- **State machine guard helper `_validate_action(expense_id, approver_id)`:** Checks (1) record exists, (2) `status == PENDING_APPROVAL`, (3) `approver_chain` non-empty and `approver_id == record.current_required_approver`, (4) if `approver_id != finance_queue_id`, `employee_service.get_employee(approver_id)` exists and is active.
- **Key invariants:**
  - `LedgerService.record_expense` is invoked at most once per `expense_id`, strictly when status becomes `APPROVED`.
  - `approver_chain` contains zero duplicates, never contains `submitter_id`, and is never empty for a `PENDING_APPROVAL` expense.
  - Exact integer-cent tier boundaries: `<= 100_000`, `100_001..500_000`, `> 500_000`.
- **Complexity:** `approve_expense` / `reject_expense` O(1); `build_approval_chain` O(H) where H is management chain depth (typically <= 10).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
import threading
from currency.models import Money
from employees.service import EmployeeService
from expenses.models import Expense, ExpenseRecord, ExpenseStatus
from ledger.service import LedgerService
from routing.models import ApprovalChain


class TieredRoutingService:
    TIER_1_MAX_CENTS = 100_000  # $1,000.00
    TIER_2_MAX_CENTS = 500_000  # $5,000.00

    def __init__(self, employee_service: EmployeeService, finance_queue_id: str = "FINANCE_QUEUE") -> None:
        self.employee_service = employee_service
        self.finance_queue_id = finance_queue_id

    def build_approval_chain(self, submitter_id: str, usd_amount: Money) -> ApprovalChain:
        active_mgrs = [
            m.employee_id
            for m in self.employee_service.get_management_chain(submitter_id)
            if m.is_active and m.employee_id != submitter_id
        ]
        amt = usd_amount.amount_cents
        approvers: list[str] = []
        requires_finance = False
        if amt <= self.TIER_1_MAX_CENTS:
            approvers = active_mgrs[:1] if active_mgrs else [self.finance_queue_id]
        elif amt <= self.TIER_2_MAX_CENTS:
            approvers = active_mgrs[:2]
            if len(approvers) < 2:
                approvers.append(self.finance_queue_id)
                requires_finance = True
        else:
            approvers = active_mgrs[:2] + [self.finance_queue_id]
            requires_finance = True
        deduped = list(dict.fromkeys(approvers))
        return ApprovalChain(approvers=deduped, requires_finance_signoff=requires_finance)


class ExpenseApprovalMixin:
    def _validate_pending_actor(self, records: dict[str, ExpenseRecord], emp_svc: EmployeeService, finance_queue_id: str, expense_id: str, approver_id: str) -> ExpenseRecord:
        record = records.get(expense_id)
        if record is None:
            raise ValueError(f"Unknown expense_id: {expense_id}")
        if record.status != ExpenseStatus.PENDING_APPROVAL:
            raise ValueError(f"Expense {expense_id} is already terminal: {record.status.value}")
        if not record.approver_chain or record.current_required_approver != approver_id:
            raise ValueError(f"Approver {approver_id} is not the current required approver")
        if approver_id != finance_queue_id:
            actor = emp_svc.get_employee(approver_id)
            if actor is None or not actor.is_active:
                raise ValueError(f"Approver {approver_id} is inactive")
        return record

    def approve_expense(self, lock: threading.Lock, records: dict[str, ExpenseRecord], emp_svc: EmployeeService, ledger_svc: LedgerService, finance_queue_id: str, expense_id: str, approver_id: str) -> ExpenseRecord:
        with lock:
            record = self._validate_pending_actor(records, emp_svc, finance_queue_id, expense_id, approver_id)
            record.approval_history.append((approver_id, "APPROVED"))
            record.current_step += 1
            if record.current_step == len(record.approver_chain):
                record.status = ExpenseStatus.APPROVED
                sub = emp_svc.get_employee(record.expense.employee_id)
                assert sub is not None
                ledger_svc.record_expense(record.expense.expense_id, sub.employee_id, sub.department_id, record.expense.category, record.usd_amount)
            return record

    def reject_expense(self, lock: threading.Lock, records: dict[str, ExpenseRecord], emp_svc: EmployeeService, finance_queue_id: str, expense_id: str, approver_id: str, reason: str = "") -> ExpenseRecord:
        with lock:
            record = self._validate_pending_actor(records, emp_svc, finance_queue_id, expense_id, approver_id)
            note = f"REJECTED: {reason}" if reason else "REJECTED"
            record.approval_history.append((approver_id, note))
            record.status = ExpenseStatus.REJECTED
            return record
```

### Must-Pass Verification & Edge-Case Tests

- **Sequential multi-step approval + single ledger post:** `$6,000` expense gets chain `["e_mgr", "e_vp", "FINANCE_QUEUE"]`; `e_vp` calling early raises `ValueError`; `e_mgr` then `e_vp` advance `current_step` while ledger stays `0`; `"FINANCE_QUEUE"` final approval sets `APPROVED` and posts `$6,000` once.
- **Rejection short-circuits without ledger post:** Step 1 rejects with reason `"No receipt"` -> status flips to `REJECTED`, ledger stays `0`, and any subsequent approve/reject call raises `ValueError`.
- **Exact routing threshold boundaries & inactive manager skip:** `$1,000.00` (`100_000` cents) routes to 1 manager; `$1,000.01` (`100_001` cents) routes to 2 managers; `$5,000.00` routes to 2 managers; `$5,000.01` appends `"FINANCE_QUEUE"`; if direct manager is inactive, skips cleanly to skip-level manager.
- **Duplicate `expense_id` & mid-flight deactivation:** Re-submitting an existing `expense_id` raises `ValueError`; deactivating `e_mgr` while an expense awaits `e_mgr` rejects `e_mgr`'s approval cleanly.
- **Concurrent approve/reject race:** Two threads call `approve_expense` and `reject_expense` on the final step simultaneously -> exactly one succeeds and ledger is posted at most once.
