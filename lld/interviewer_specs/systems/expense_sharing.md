# Expense Sharing System (Splitwise) - Interviewer Spec

- **Source:** lld/systems/expense_sharing.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Managing users within a shared group (single group for the 45-minute baseline; multi-group support makes a clean mid-round wrench).
  - Recording shared expenses paid by one user and split among a subset (or all) of members using equal splits, exact/custom splits, and optionally percentage splits.
  - Tracking pairwise net balances (knowing how much each user owes or is owed by every other user).
  - Recording settlements/payments between two users to reduce balances, and querying per-user or group-wide balance reports.
  - Exact integer-cent accounting (zero floating-point rounding drift) and defensive input validation.
- **Out of scope:**
  - Built-in digital wallet / real money transfers (Venmo/Stripe), bank integrations, and payment holds.
  - Multi-currency expenses and FX conversion.
  - Removing users with non-zero balances, receipt OCR scanning, recurring expenses, authentication, UI, and database persistence.
  - Minimum-cash-flow debt simplification across unrelated users in v1 (strong mid-round wrench).

## Opening Prompt (Given Upfront)

Design an in-memory expense-sharing system like Splitwise where members of a group can record shared expenses, split costs evenly or unevenly across participants, record payments to settle balances, and view how much each person owes or is owed by others.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Group scope:** Assume one shared group of up to ~100 users for v1 (adding new users to the group is supported; leaving a group is out of scope).
  - **User:** Unique user ID and display name (e.g., first/last name or username).
  - **Expense:** Unique expense ID, description (optional), payer user ID, total amount (in single currency, USD), split type (`EQUAL`, `EXACT` / `CUSTOM`, and optionally `PERCENT`), participant shares, and timestamp.
  - **Settlement (payment):** Records that a debtor user paid a creditor user a specific amount to reduce what they owe.
- **Core Business Rules & Limits**
  - **Split types:**
    - **Equal split:** Divides the total amount evenly across a specified non-empty subset of group members (which may or may not include the payer).
    - **Exact / custom split:** Caller specifies the exact amount each participant owes; the sum of all participant shares must equal the expense total exactly.
    - **Percentage split (optional if asked):** Caller specifies percentages per participant summing to exactly 100%, converted into exact cents summing to the total.
  - **Payer's own share:** If the payer is included among the participants, the payer does not owe themselves; only non-payer participants incur debt toward the payer.
  - **Net pairwise balances:** Balances between any pair `(A, B)` are netted cleanly: if A owes B $30 and later B owes A $10, reports should show only that A owes B $20 (never both "A owes B $30" and "B owes A $10").
  - **Who can add expenses:** Any member in the group can add an expense (assuming valid registered payer and participants).
  - **Settling up:** Paying an expense reduces what `payer` owes `recipient` against their current net pairwise balance. Overpaying above the currently owed net balance (`amount > net_owed`) is rejected cleanly so settlements never accidentally invert debt.
- **Exact Boundaries & Edge Cases**
  - **Indivisible cent remainder (equal split):** When `total_cents` does not divide evenly among `k` participants (e.g., $10.00 split 3 ways = 1000 cents / 3 -> 334, 333, 333 cents), distribute the `remainder = total_cents % k` extra single cents deterministically across the first `remainder` participants so all shares sum to `total_cents` with zero lost pennies.
  - **Monetary precision:** Store and compute all balances in exact integer cents (or fixed-precision `Decimal`); reject or cleanly convert inputs so repeated additions never accumulate float drift.
  - **Invalid expense inputs:** Reject `amount <= 0`, duplicate `expense_id` (prevents retry double-charging), unknown payer or participant user ID, empty participant list, negative share amounts, duplicate participants in an equal split, or exact/percentage shares that do not sum exactly to the total (without mutating any balance).
  - **Invalid settlement inputs:** Reject self-payment (`payer == recipient`), unknown users, `amount <= 0`, or paying more than currently owed.
  - **Zero-balance omission:** Balance reports should omit pairs whose net balance is `0`.
  - **Payer not in participants:** Allowed (e.g., Alice pays $40 for Bob and Carol's lunch -> Bob owes Alice $20, Carol owes Alice $20).
- **API, Return Values & Error Contracts**
  - **Core operations:** `add_member`, `add_expense`, `record_payment` / `settle`, and `get_balances(user_id)` (plus optional `get_all_balances()`).
  - **Balance query return shape:** Return structured net balance records (who `user_id` owes and who owes `user_id`, with exact amounts) rather than only printing to stdout, so callers and tests can assert results cleanly.
  - **Error semantics:** Fail fast with clear domain errors (or explicit failure results) on invalid splits, unknown users, or invalid settlements without partially updating balances.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Optional injectable clock for expense/payment timestamps if history is kept.
  - **Concurrency:** Single-threaded is acceptable for the core 45-minute build unless asked; if asked about concurrent requests, keep balance updates atomic so simultaneous expenses/payments cannot drop updates.
- **Scale & Non-Functional Targets**
  - **Target scale:** Up to ~100 users in the group and thousands of expenses/settlements.
  - **Latency expectations:** Recording an expense should scale with the number of participants in that expense; querying a user's balances should be fast without replaying all historical expenses from scratch.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Balance representation (gross pairwise vs. single net ledger):** If asked whether to store directional debts `owed[A][B]` and `owed[B][A]` separately and net on read, or maintain a single canonical net value per pair on write, reflect back: "What tradeoffs do you see in settlement validation, read complexity, and avoiding stale reverse debts?"
- **Split extensibility:** If asked how to structure equal, exact, and percentage split calculations so new split types (like shares/ratios) can be added cleanly, ask what separation keeps validation and rounding easy to test.
- **Stored balances vs. recomputing from expense history:** If asked whether to keep running balances or recompute from the expense log, ask how editing/deleting an expense later changes that tradeoff.
- **Remainder cent fairness:** If asked who should absorb the extra penny on an indivisible equal split, ask what deterministic rule avoids surprises and how they would document it.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Debt simplification across the group):** Suppose Alice owes Bob $20 and Bob owes Carol $20. Product adds a "Simplify Group Debts" feature that minimizes the number of settlement transactions needed across the group (so Alice pays Carol $20 directly). How do you compute simplified transfers without destroying the original per-expense audit trail?
- **Wrench 2 (Editing or deleting a past expense + multiple groups):** Users can now belong to multiple independent groups (e.g., "Roommates" and "Ski Trip") and can edit or delete a previously logged expense. How do your balance tracking and settlement semantics adapt?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens when Alice pays $10.00 split equally among Alice, Bob, and Carol using floating-point division `10.0 / 3`, and later Bob pays Alice $10.00 split equally among the same three.
- **Level 2 (Constraint or property reminder):** Every expense must conserve exact cents (sum of shares equals total cents), and pairwise balances need to net out mutual debts in both directions before deciding whether a settlement is valid.
- **Level 3 (Conceptual pivot):** Do all arithmetic in integer cents with `divmod` remainder distribution, validate the entire expense before mutating any balance, and maintain a canonical net balance per unordered user pair (or net both directions consistently during settlement and reporting).
- **Level 4 (Direct rescue):** Store balances in integer cents; for each pair `(u, v)` with `u < v`, maintain a single signed net balance (positive means `u` owes `v`, negative means `v` owes `u`) or update `net[debtor][creditor] += cents` and `net[creditor][debtor] -= cents` together; validate all split inputs upfront before mutating, and check `0 < amt_cents <= net[payer][recipient]` on settlement.

## Optimal Clarifying Questions (Candidate Checklist)

- **Single group vs. multi-group scope:** "Are we modeling one shared group of ~100 users in v1, with multi-group support or group debt simplification as extensions?" -> Default: single group in v1; keep balances clean for multi-group/simplification later.
- **Supported split types and remainder pennies:** "Which split modes do we need (equal, exact, percent), and how should indivisible cent remainders like `$10 / 3` be assigned?" -> Default: equal + exact (optional percent), all arithmetic in integer cents with `divmod` remainder pennies distributed deterministically to the first `remainder` participants.
- **Netting pairwise debts vs. gross directional ledger:** "If A owes B `$30` and B owes A `$10`, should settlements and reports operate on the net `$20` debt rather than two separate gross entries?" -> Default: yes, maintain canonical net pairwise balances and reject settlements exceeding net owed.
- **Payer inclusion and duplicate expense IDs:** "Can the payer be excluded from the split (paying purely on behalf of others), and should duplicate `expense_id` retries be rejected?" -> Default: yes to both; payer's own share never creates self-debt, and seen `expense_id`s reject/dedupe cleanly.
- **Report API shape:** "Should balance queries return structured data omitting zero balances rather than only printing text?" -> Default: yes, return a structured dict/list of non-zero balances (`owes` / `owed_by` in exact cents).

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `SplitType(Enum)`: `EQUAL`, `EXACT`, `PERCENT`.
  - `User` (frozen dataclass): `user_id: str`, `name: str`.
  - `Expense` (frozen dataclass): `expense_id: str`, `payer_id: str`, `total_cents: int`, `split_type: SplitType`, `shares_cents: dict[str, int]`, `description: str = ""`.
  - `BalanceReport` (frozen dataclass): `user_id: str`, `owes: dict[str, int]` (creditor_id -> cents), `owed_by: dict[str, int]` (debtor_id -> cents).
  - `ExpenseSharingSystem`: owns `users: dict[str, User]` (`1 -> *`), `expenses: dict[str, Expense]` (`1 -> *`), `net: dict[tuple[str, str], int]` (canonical pair `(u, v)` with `u < v`: positive means `u` owes `v`, negative means `v` owes `u`); methods `add_member`, `add_expense`, `record_payment`, `get_balances`, `get_all_balances`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/splitwise/`) scatters 10 files with a global `Singleton` `SplitwiseService`, separate `Split` + `SplitStrategy` class hierarchies using binary `float` arithmetic (losing pennies on `$10 / 3`), and un-netted per-user balance sheets that allow settling gross debt that net reporting says does not exist.
  - For a 45-minute Python interview (improving on the subtle bugs noted in `lld/systems/expense_sharing.py`), use integer cents everywhere, validate the whole expense upfront before mutating, store one canonical signed net integer per unordered pair `(min(u, v), max(u, v))`, and enforce `expense_id` uniqueness.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `users: dict[str, User]`, `expenses: dict[str, Expense]`, `net: dict[tuple[str, str], int]` (delete key when value reaches `0` so zero balances never linger).
  - Key invariants: for every recorded expense, `sum(shares_cents.values()) == total_cents` (zero lost cents); for every unordered pair `(u, v)`, at most one direction has a non-zero net balance; `sum` of all signed balances across the group is always `0`; `record_payment(payer, recipient, amt)` succeeds iff `0 < amt <= net_owed(payer, recipient)`.
  - Concurrency boundary: single-threaded for v1; wrapping `add_expense` and `record_payment` in a single `Lock` makes all balance updates atomic if multi-threaded access is requested.
  - Complexity: `add_expense` O(K) in number of participants; `record_payment` O(1); `get_balances(user_id)` O(U) or O(D_user) with per-user adjacency map `net_by_user[u][v] = -net_by_user[v][u]`.
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from enum import Enum

class SplitType(Enum):
    EQUAL = "equal"
    EXACT = "exact"
    PERCENT = "percent"

@dataclass(frozen=True)
class User:
    user_id: str
    name: str

@dataclass(frozen=True)
class Expense:
    expense_id: str
    payer_id: str
    total_cents: int
    split_type: SplitType
    shares_cents: dict[str, int]
    description: str = ""

@dataclass(frozen=True)
class BalanceReport:
    user_id: str
    owes: dict[str, int]
    owed_by: dict[str, int]

class ExpenseSharingSystem:
    def __init__(self) -> None:
        self._users: dict[str, User] = {}
        self._expenses: dict[str, Expense] = {}
        # net[u][v] > 0 means u owes v; always maintains net[v][u] == -net[u][v]
        self._net: dict[str, dict[str, int]] = defaultdict(dict)

    def add_member(self, user: User) -> None:
        if user.user_id in self._users:
            raise ValueError(f"Duplicate user: {user.user_id}")
        self._users[user.user_id] = user

    def add_expense(
        self,
        expense_id: str,
        payer_id: str,
        total_cents: int,
        split_type: SplitType,
        participants: list[str] | None = None,
        exact_shares: dict[str, int] | None = None,
    ) -> Expense:
        if expense_id in self._expenses:
            raise ValueError("Duplicate expense_id")
        if payer_id not in self._users or total_cents <= 0:
            raise ValueError("Invalid payer or non-positive total")
        shares = self._compute_shares(total_cents, split_type, participants, exact_shares)
        if any(uid not in self._users or amt < 0 for uid, amt in shares.items()):
            raise ValueError("Unknown participant or negative share")
        for uid, amt in shares.items():
            if uid != payer_id and amt > 0:
                self._adjust(uid, payer_id, amt)
        exp = Expense(expense_id, payer_id, total_cents, split_type, shares)
        self._expenses[expense_id] = exp
        return exp

    def _compute_shares(
        self,
        total_cents: int,
        split_type: SplitType,
        participants: list[str] | None,
        exact_shares: dict[str, int] | None,
    ) -> dict[str, int]:
        if split_type == SplitType.EQUAL:
            if not participants or len(set(participants)) != len(participants):
                raise ValueError("Equal split needs non-empty distinct participants")
            q, rem = divmod(total_cents, len(participants))
            return {uid: q + (1 if i < rem else 0) for i, uid in enumerate(participants)}
        if split_type == SplitType.EXACT:
            if not exact_shares or sum(exact_shares.values()) != total_cents:
                raise ValueError("Exact shares must sum to total_cents")
            return dict(exact_shares)
        raise ValueError(f"Unsupported split type: {split_type}")

    def record_payment(self, payer_id: str, recipient_id: str, amount_cents: int) -> None:
        if payer_id not in self._users or recipient_id not in self._users or payer_id == recipient_id:
            raise ValueError("Invalid settlement participants")
        owed = self._net[payer_id].get(recipient_id, 0)
        if amount_cents <= 0 or amount_cents > owed:
            raise ValueError("Payment must be positive and not exceed net balance owed")
        self._adjust(payer_id, recipient_id, -amount_cents)

    def _adjust(self, debtor: str, creditor: str, delta: int) -> None:
        new_val = self._net[debtor].get(creditor, 0) + delta
        if new_val == 0:
            self._net[debtor].pop(creditor, None)
            self._net[creditor].pop(debtor, None)
        else:
            self._net[debtor][creditor] = new_val
            self._net[creditor][debtor] = -new_val

    def get_balances(self, user_id: str) -> BalanceReport:
        if user_id not in self._users:
            raise ValueError("Unknown user")
        owes = {other: amt for other, amt in self._net[user_id].items() if amt > 0}
        owed_by = {other: -amt for other, amt in self._net[user_id].items() if amt < 0}
        return BalanceReport(user_id, owes, owed_by)
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Indivisible cent conservation:** Split `1000` cents (`$10.00`) equally among `[Alice, Bob, Carol]` paid by Alice; assert shares are `334, 333, 333`, Bob owes Alice `333`, Carol owes Alice `333`, and zero pennies are lost.
  - **Mutual debt netting & overpayment guard:** Alice pays `$30` for Bob, then Bob pays `$10` for Alice; assert report shows only Bob owes Alice `$20` (and Alice owes Bob nothing), settling `$25` fails, and settling `$20` clears the entry from `get_balances`.
  - **Duplicate participant & duplicate expense ID:** Equal split with `[Alice, Alice, Bob]` raises without mutating balances; repeating `add_expense` with the same `expense_id` raises without double-charging.
  - **Payer excluded from split:** Alice pays `$40` split equally across `[Bob, Carol]`; assert Bob and Carol each owe Alice `$20`.
  - **Zero/negative & sum-mismatch validation:** Negative/zero payment, negative exact share, or exact shares summing to `999` for a `1000`-cent expense all raise cleanly without partial writes.
