# Splitwise (Expense Sharing) - Interviewer Spec

- **Source:** `lld/systems/todo_splitwise.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** User accounts, group creation and membership, adding group and direct expenses with `EQUAL`, `EXACT`, and `PERCENTAGE` split methods, exact integer-cent arithmetic with deterministic remainder handling, net pairwise balance queries (overall and per-group), recording settlements (`settle_up`), expense/transaction history, and concurrency safety.
- **Out of scope:** Multi-currency FX conversion (kept for mid-round wrench), external Venmo/bank payment gateways, receipt OCR, recurring scheduled expenses, email reminders, and persistent databases.

## Opening Prompt (Given Upfront)

Design an in-memory expense-sharing system like Splitwise. Users can register accounts, create groups with other users, and record expenses specifying the payer, amount, description, participants, and split method (equal, exact amounts, or percentages). Users can view their individual balances with other users, settle up balances, inspect group expenses and transaction history, and operate safely under concurrent updates.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Currency & precision:** Single currency (USD). Represent all monetary amounts as integer minor units (cents) or exact fixed-scale `Decimal` - never binary floating point.
  - **Users & groups:** Users have unique `user_id`, name, and email. A group has a unique `group_id`, name, and a set of member `user_id`s.
  - **Expenses:** An expense has `expense_id`, optional `group_id` (or required group scope if modeling group expenses only), `paid_by` user ID, total `amount_cents`, description, split type (`EQUAL`, `EXACT`, `PERCENTAGE`), participant shares, and timestamp.
  - **Settlements:** A settlement is a recorded payment from a debtor to a creditor for a positive amount (optionally scoped to a group) that reduces the owed balance and appears in transaction history.
- **Core Business Rules & Limits**
  - **Group membership validation:** For a group expense, the payer and every participant must belong to that group.
  - **Split validation rules:**
    - `EQUAL`: Total `amount_cents` is split across `k` participants; every participant receives `amount_cents // k`, and the leftover `amount_cents % k` cents are distributed 1 cent each in sorted `user_id` order so the sum of shares equals `amount_cents` exactly.
    - `EXACT`: Every participant's share must be non-negative, and the sum of shares must equal `amount_cents` exactly.
    - `PERCENTAGE`: Percentages (in integer basis points or `Decimal` summing to `100%`) must be non-negative, with any rounding remainder distributed 1 cent each in sorted `user_id` order so the sum of computed cent shares equals `amount_cents` exactly.
  - **Payer included or excluded:** The payer may be one of the participants (their own share is not owed to themselves) or may pay on behalf of others without taking a share.
  - **Netting pairwise balances:** Between any two users A and B, maintain a single net balance: if A owes B $20 and B later owes A $12, the net balance is "A owes B $8" (never show both A owes B $20 and B owes A $12).
  - **Settling up:** Allow partial or full settlements up to the currently owed amount; reject over-settlement above the currently owed amount so accidental overpayments are caught.
- **Exact Boundaries & Edge Cases**
  - **Rounding penny loss:** Splitting `$10.00` (`1000` cents) equally among 3 people must sum to `1000` cents (`334, 333, 333`), never `999` cents.
  - **Non-positive amounts:** Reject expenses or settlements with `amount_cents <= 0`.
  - **Empty or duplicate participants:** Reject an expense with zero participants or duplicate user IDs in the participant list.
  - **Self-only expense or self-settlement:** Reject a user settling with themselves; an expense where the only participant is the payer is either rejected or records zero balance change (prefer rejecting as meaningless).
  - **Zero balances:** Balance queries should omit users whose net balance with the requester is `0`.
- **API, Return Values & Error Contracts**
  - **Core operations:** `create_user`, `create_group`, `add_member`, `add_expense`, `settle_up(from_user, to_user, amount_cents, group_id=None)`, `get_user_balances(user_id)`, `get_group_balances(group_id)`, `get_group_expenses(group_id)`, `get_user_history(user_id)`.
  - **Balance sign convention:** State one clear convention and stick to it (e.g., positive means the other user owes `user_id`, negative means `user_id` owes the other user).
  - **Error handling:** Raise explicit domain errors for split sum mismatches, invalid percentages, non-member participants, unknown users/groups, over-settlement, and non-positive amounts.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** Inject a clock or accept timestamps for ordering transaction history deterministically.
  - **Concurrency:** Multiple members may add expenses and settle up concurrently. Updating pairwise balances for an expense must be atomic so two concurrent expenses or settlements never lose updates or deadlock on opposing user pairs `(A, B)` and `(B, A)`.
- **Scale & Non-Functional Targets**
  - **Target scale:** Tens of thousands of users, thousands of groups, hundreds of thousands of expenses.
  - **Performance target:** Querying a user's current balances should not require replaying the entire expense history from scratch on every read; adding an expense should scale with the number of participants in that expense.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Split calculation extensibility:** Hardcoding `if/elif` on split types inside the expense service vs. isolating split validation and share calculation per split type so future types (such as share ratios like 2:1:1) plug in cleanly.
- **Materialized balances vs. ledger replay:** Maintaining incrementally updated net balances alongside the immutable expense/settlement log vs. recomputing balances on demand, and how to keep them consistent if an expense is later edited or deleted.
- **Group-scoped vs. global balance tracking:** Tracking balances per `(group, user_a, user_b)` and summing for global view vs. maintaining a single global pairwise balance sheet.
- **Locking order for multi-party updates:** Single group/service lock vs. per-user locks acquired in canonical sorted user-ID order to avoid deadlocks.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Debt simplification ("Simplify Group Debts"):** Add a group operation that computes a minimal (or reduced) set of settlement transfers clearing everyone's net group balance (e.g., A owes B $10 and B owes C $10 -> A pays C $10). Ask how this interacts with stored pairwise balances and what algorithm/tradeoff they pick for minimizing transaction count.
- **Editing or deleting an expense + multi-currency:** Allow deleting/reversing a past expense safely (preserving audit history) OR adding expenses in multiple currencies (EUR, USD) with explicit exchange rates. Pick one and probe how balances and history remain accurate.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Walk through splitting `$10.00` equally among 3 friends in your code. What is the sum of the three recorded shares, and what happens if you used floats?
- **Level 2 (Constraint or property reminder):** Every expense is a zero-sum transfer between the payer and the participants, and pairwise debts between A and B should net out symmetrically. How do you guarantee `balance[A][B] == -balance[B][A]` under concurrent updates?
- **Level 3 (Conceptual pivot):** Use integer cents everywhere with explicit remainder distribution, separate split-share calculation/validation from balance posting, and update both sides of each pairwise balance inside one atomic critical section.
- **Level 4 (Direct rescue):** Model `Expense` and `Settlement` as immutable ledger records in integer cents, isolate `SplitValidator`/calculators for `EQUAL`/`EXACT`/`PERCENTAGE`, store canonical net balances (maintaining `balance[u][v] = -balance[v][u]` and deleting zero entries), and guard multi-participant balance updates under a lock (or canonically ordered locks).

## Optimal Clarifying Questions (Candidate Checklist)

- **Monetary representation & penny rounding:** "Should all amounts be stored in integer cents (single currency USD), distributing `EQUAL` and `PERCENTAGE` remainder pennies deterministically in sorted `user_id` order so shares always sum to `amount_cents`?" (Default: yes.)
- **Pairwise netting & sign convention:** "Should opposing debts between A and B always net into a single signed balance, hiding zero balances on read?" (Default: yes; e.g., `balances[u][v] > 0` means `v` owes `u`.)
- **Group membership & payer inclusion:** "For a group expense, must the payer and every participant belong to the group, and can the payer either be included in or excluded from participants?" (Default: yes to both.)
- **Settlement limits:** "Should `settle_up` allow partial settlements and reject settling more than currently owed?" (Default: yes.)
- **Debt simplification scope:** "Should baseline track exact pairwise balances and leave 'Simplify Group Debts' for a follow-up?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
SplitwiseService (1)
  -> users: dict[str, User(user_id, name, email)]
  -> groups: dict[str, Group(group_id, name, members: set[str], expense_ids: list[str])]
  -> expenses: dict[str, Expense(expense_id, group_id, paid_by, amount_cents, description, split_type, shares: dict[str, int], created_at)]
  -> settlements: list[Settlement(settlement_id, group_id, from_user, to_user, amount_cents, created_at)]
  -> balances: dict[str, dict[str, int]]   (balances[u][v] > 0 => v owes u; antisymmetric)
  -> _lock: threading.Lock, _clock: Callable[[], float]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 11-file class explosion:** `lld/solutions/python/splitwise/` builds an abstract `Split` hierarchy (`EqualSplit`, `ExactSplit`, `PercentSplit`), separate `SplitStrategy` classes, a `BalanceSheet` class, and a `Singleton` `SplitwiseService` - AND uses Python `float`s, which immediately drop pennies on `$10 / 3`!
- **Pure-function split calculator in integer cents:** One small `compute_shares(split_type, amount_cents, participants, values) -> dict[str, int]` function (or dict dispatch by `SplitType`) validates inputs and computes exact cent shares with deterministic remainder assignment in ~25 lines, easily extensible to `RATIO` splits.
- **Materialized antisymmetric balance sheet + immutable ledger:** Keeping `balances[u][v] = -balances[v][u]` updated atomically alongside append-only `expenses`/`settlements` makes `get_user_balances` O(neighbors) instead of replaying all history.

### Data Structures, Invariants & Complexity

- **Antisymmetric net balance map:** `balances[u][v]` holds integer cents that `v` owes `u`. Helper `_adjust_balance(creditor, debtor, delta_cents)` adds `+delta` to `balances[creditor][debtor]` and `-delta` to `balances[debtor][creditor]`, deleting both keys whenever the net value reaches `0`.
- **Key invariants:**
  - Zero-sum conservation: `sum(shares.values()) == expense.amount_cents` for every expense, and `sum(all balances) == 0` globally at all times.
  - Symmetry: `balances[u].get(v, 0) == -balances[v].get(u, 0)` for all `u, v`.
  - No self-debts (`u != v` always) and no zero entries stored in `balances`.
- **Complexity:** `add_expense` is O(K log K) for K participants (sorting for deterministic penny distribution); `settle_up` is O(1); `get_user_balances` is O(D) where D is number of non-zero counterparties.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from enum import Enum
import threading
import time
from typing import Callable
import uuid


class SplitType(str, Enum):
    EQUAL = "EQUAL"
    EXACT = "EXACT"
    PERCENTAGE = "PERCENTAGE"


@dataclass(frozen=True)
class Expense:
    expense_id: str
    paid_by: str
    amount_cents: int
    description: str
    split_type: SplitType
    shares: dict[str, int]
    created_at: float
    group_id: str | None = None


def compute_shares(
    split_type: SplitType,
    amount_cents: int,
    participants: list[str],
    values: dict[str, int | Decimal] | None = None,
) -> dict[str, int]:
    if amount_cents <= 0 or not participants or len(set(participants)) != len(participants):
        raise ValueError("Invalid amount or participants")
    ordered = sorted(participants)
    if split_type == SplitType.EQUAL:
        base, rem = divmod(amount_cents, len(ordered))
        return {u: base + (1 if i < rem else 0) for i, u in enumerate(ordered)}
    if values is None or set(values.keys()) != set(ordered):
        raise ValueError("Values must match participants exactly")
    if split_type == SplitType.EXACT:
        shares = {u: int(values[u]) for u in ordered}
        if any(v < 0 for v in shares.values()) or sum(shares.values()) != amount_cents:
            raise ValueError("Exact shares must be non-negative and sum to amount_cents")
        return shares
    pcts = {u: Decimal(str(values[u])) for u in ordered}
    if any(p < 0 for p in pcts.values()) or sum(pcts.values()) != Decimal("100"):
        raise ValueError("Percentages must be non-negative and sum to 100")
    shares = {u: int((Decimal(amount_cents) * pcts[u] / Decimal("100")).to_integral_value(rounding=ROUND_DOWN)) for u in ordered}
    rem = amount_cents - sum(shares.values())
    for u in ordered[:rem]:
        shares[u] += 1
    return shares


class SplitwiseService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._users: set[str] = set()
        self._balances: dict[str, dict[str, int]] = {}
        self._expenses: list[Expense] = []

    def _adjust(self, creditor: str, debtor: str, delta_cents: int) -> None:
        if creditor == debtor or delta_cents == 0:
            return
        new_val = self._balances[creditor].get(debtor, 0) + delta_cents
        if new_val == 0:
            self._balances[creditor].pop(debtor, None)
            self._balances[debtor].pop(creditor, None)
        else:
            self._balances[creditor][debtor] = new_val
            self._balances[debtor][creditor] = -new_val

    def add_expense(self, paid_by: str, amount_cents: int, desc: str, split_type: SplitType, participants: list[str], values: dict[str, int | Decimal] | None = None) -> Expense:
        shares = compute_shares(split_type, amount_cents, participants, values)
        if participants == [paid_by]:
            raise ValueError("Self-only expense not allowed")
        with self._lock:
            if paid_by not in self._users or any(u not in self._users for u in shares):
                raise ValueError("Unknown user")
            for user_id, share in shares.items():
                self._adjust(paid_by, user_id, share)
            exp = Expense(str(uuid.uuid4()), paid_by, amount_cents, desc, split_type, shares, self._clock())
            self._expenses.append(exp)
            return exp
```

### Must-Pass Verification & Edge-Case Tests

- **Penny-exact equal & percentage splits:** Splitting `1000` cents equally among `["u1", "u2", "u3"]` yields `{"u1": 334, "u2": 333, "u3": 333}` summing to `1000`; `33.33 / 33.33 / 33.34` percentage split also sums to `1000` with zero penny loss.
- **Pairwise netting & zero deletion:** A pays `$20` for B, then B pays `$20` for A -> `get_user_balances("A")` and `get_user_balances("B")` are both empty `{}`.
- **Over-settlement & self-settlement guard:** When B owes A `$8.00`, settling `$8.01` or settling A -> A raises `ValueError` without altering balances; settling `$5.00` leaves B owing A `$3.00`.
- **Invalid split & group membership validation:** Exact split summing to `999` instead of `1000`, duplicate participants, or a non-member in a group expense all raise `ValueError` atomically.
- **Concurrent opposing expenses:** 20 threads alternately add A-pays-B and B-pays-A expenses simultaneously -> `balances[A][B] == -balances[B][A]` and exact net sum holds at completion.
