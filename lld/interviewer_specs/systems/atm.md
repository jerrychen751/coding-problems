# ATM System - Interviewer Spec

- **Source:** lld/systems/todo_atm.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Card insertion, PIN authentication against a bank backend interface, session lifecycle, and card ejection.
  - Core operations: balance inquiry, cash withdrawal (with denomination dispensing and ATM cash inventory tracking), and cash deposit.
  - Bank backend abstraction (with an in-memory stub implementation) to validate credentials and apply account debits/credits.
  - Concurrency safety across simultaneous transactions hitting the same bank account (e.g., multiple ATMs or threads) and single-session enforcement on one ATM.
- **Out of scope:**
  - Physical hardware drivers (card reader motors, receipt printers, bill validator sensors) and touchscreen GUI.
  - Network protocols (ISO-8583), encryption/HSM cryptography, and inter-bank clearing networks.
  - Check deposits, bill pay, PIN changes, and multi-currency dispensing.
  - Database persistence and external audit/fraud pipelines.

## Opening Prompt (Given Upfront)

Design an ATM system that supports balance inquiry, cash withdrawal, and cash deposit. Users authenticate with a card and PIN, the ATM interacts with a bank backend to validate accounts and execute transactions, and the ATM includes a cash dispenser to dispense bills. The system must handle concurrent access safely, maintain data consistency, and expose a clean user interaction flow.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Card and account:** Each card has a card number, PIN, and links to a single primary checking/savings account at the bank (multi-account selection per card is out of scope unless asked).
  - **Cash dispenser denominations:** The ATM stocks discrete bill denominations (e.g., $100, $50, $20, $10) with explicit bill counts per denomination.
  - **ATM session:** One physical ATM serves one active user session at a time (idle -> card inserted -> authenticated -> operation -> idle); multiple ATMs may talk to the same bank backend concurrently.
  - **Transactions:** Every withdrawal and deposit produces a transaction record with ID, type, amount, timestamp, and outcome.
- **Core Business Rules & Limits**
  - **Authentication and lockout:** A user gets up to 3 consecutive wrong PIN attempts before the card is locked and ejected; a successful PIN resets the failure counter.
  - **Withdrawal limits:** Withdrawal amount must be positive, a multiple of the smallest supported bill ($10), within the user's account balance, within the per-transaction limit ($1,000), and fulfillable by the ATM's current bill inventory.
  - **Cash dispensing rule:** Dispense exact requested amount using available bills, preferring larger denominations first when possible; if exact change cannot be formed with remaining bills, reject the withdrawal without debiting the account.
  - **Cash deposit:** Deposits accept a denomination breakdown (counts of valid bills), credit the user's bank account, and store those bills in a separate deposit bin rather than the dispense cassette so dispensed bills stay pre-validated.
  - **Session cancellation:** The user can cancel and eject the card at any point before a transaction commits.
- **Exact Boundaries & Edge Cases**
  - **Exact balance withdrawal:** Withdrawing the exact account balance (leaving $0) is allowed if within the $1,000 per-transaction cap and dispensable.
  - **ATM out of cash:** If the ATM cannot assemble the requested amount (even if total cash in the machine exceeds the requested amount, e.g., asking for $30 when only $20 bills remain), fail cleanly with an insufficient-cash error and leave both account balance and cassette counts unchanged.
  - **Zero or negative amounts:** Reject non-positive withdrawal or deposit amounts immediately.
  - **Operations out of order:** Attempting withdrawal, deposit, or balance inquiry without an inserted and authenticated card must be rejected.
  - **Bank debit vs. dispenser failure:** If cash dispensing fails after reserving or debiting funds, the bank account must be rolled back/credited so no money vanishes.
  - **Duplicate card insertion:** Inserting a card while another session is active on the same ATM must be rejected.
- **API, Return Values & Error Contracts**
  - **User flow operations:** Support inserting a card, entering a PIN, checking balance, withdrawing cash (returning dispensed bill breakdown and updated balance), depositing cash (returning updated balance), and ejecting the card.
  - **Error semantics:** Fail cleanly with explicit errors distinguishing invalid PIN, locked card, insufficient account funds, insufficient ATM cash/denominations, invalid amount, and invalid ATM state.
  - **Monetary precision:** Use integer currency units (whole dollars or cents) to avoid floating-point rounding bugs.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only for both ATM cassette state and stubbed bank backend.
  - **Time handling:** Accept an injectable clock or timestamp source for transaction records if needed.
  - **Concurrency:** Multiple ATM instances can hit the same bank account simultaneously; account debit/credit must be atomic so two concurrent withdrawals cannot overdraft an account, and a single ATM must serialize concurrent calls on itself.
- **Scale & Non-Functional Targets**
  - **Target scale:** Dozens of ATMs sharing one bank service, thousands of accounts, and hundreds of bills per denomination per ATM.
  - **Latency expectations:** Authentication, denomination calculation, and balance updates should complete instantaneously in memory.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **ATM lifecycle transitions:** If asked whether to model ATM states as an enum with checks or separate state objects, reflect back: "What tradeoffs do you see in readability and extensibility for this scope, and which do you recommend?"
- **Dispensing algorithm (greedy vs. exact change):** If asked whether greedy largest-first is sufficient or whether to handle tricky denomination sets (like $50 + $20 for $60), ask what failure case greedy has and whether they want to handle it cleanly.
- **Atomicity between ATM and Bank:** If asked whether to check ATM cash before debiting the bank or vice versa, ask what happens if either side fails mid-withdrawal and how they keep both consistent.
- **Deposit bin vs. recycler:** If asked whether deposited bills immediately replenish the dispenser, ask what operational and engineering tradeoffs they see.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Tricky denomination shortage):** The ATM currently has one $50 bill and three $20 bills (no $10s), and a user requests $60. Does their dispenser succeed with three $20s or falsely reject after trying $50 first?
- **Wrench 2 (Daily withdrawal limit across ATMs):** The bank now enforces a $2,000 rolling-day withdrawal limit per account across all ATMs (not just per transaction). Where does that limit live, and how does it stay consistent under concurrent withdrawals from two ATMs?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens if the bank debits $100 first, then the ATM discovers it only has $20 bills and cannot make $50, or fails to dispense.
- **Level 2 (Constraint or property reminder):** Two separate resources must agree on a withdrawal: the user's bank account balance and the ATM's physical bill counts; neither should end up mutated if the other cannot fulfill the request.
- **Level 3 (Conceptual pivot):** Separate validating/computing the exact bill breakdown from committing the bank debit and deducting the cassette, and add a compensating credit if dispensing fails after debit.
- **Level 4 (Direct rescue):** First compute the bill breakdown under the ATM lock without mutating counts (using bounded backtracking or exact check if greedy fails), debit the account atomically under an account lock in the bank service, then deduct the bills from the cassette and refund the bank account if dispensing raises an error.

## Optimal Clarifying Questions (Candidate Checklist)

- **Multi-ATM concurrency vs. single-ATM sessions:** "Can multiple physical ATMs hit the same bank account concurrently, while each ATM serves one user session at a time?" -> Default: yes, one session per ATM, multiple ATMs sharing one thread-safe bank service.
- **Denominations and exact-change handling:** "What bill denominations are stocked, and if greedy largest-first cannot form the amount (e.g., $60 from one $50 and three $20s), should we find an exact alternative breakdown?" -> Default: `$100, $50, $20, $10` with exact bounded search so valid breakdowns succeed.
- **Withdrawal limits and PIN lockout:** "Are there per-transaction caps and a failed-PIN lockout threshold?" -> Default: `$1,000` per-transaction cap, multiple of `$10`, card locks and ejects after 3 consecutive wrong PINs.
- **Deposit bin vs. cash recycler:** "Do deposited bills immediately replenish the withdrawal cassette or go into a separate deposit bin?" -> Default: separate deposit bin to keep dispensed inventory pre-validated.
- **Failure rollback between bank and dispenser:** "If the bank debits funds and the physical dispenser jams or fails, should the ATM issue a compensating credit?" -> Default: yes, plan bills first, debit bank, dispense, and credit back on dispenser error.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `ATMState(Enum)`: `IDLE`, `CARD_INSERTED`, `AUTHENTICATED`; `TxType(Enum)`: `WITHDRAWAL`, `DEPOSIT`.
  - `Card`: `card_number: str`, `pin: str`, `account_id: str`, `failed_attempts: int = 0`, `locked: bool = False`.
  - `Account`: `account_id: str`, `balance: int` (whole dollars), `lock: Lock`.
  - `Transaction`: `tx_id: str`, `account_id: str`, `tx_type: TxType`, `amount: int`, `timestamp: datetime`, `success: bool`.
  - `BankService`: owns `accounts: dict[str, Account]` (`1 -> *`), `cards: dict[str, Card]` (`1 -> *`), `transactions: list[Transaction]`; methods `authenticate(card_number, pin) -> str`, `get_balance(account_id) -> int`, `debit(account_id, amount) -> int`, `credit(account_id, amount) -> int`.
  - `CashDispenser`: `cassette: dict[int, int]` (denom -> count), `deposit_bin: dict[int, int]`; methods `plan_withdrawal(amount) -> dict[int, int] | None`, `dispense(plan) -> dict[int, int]`, `accept_deposit(bills) -> int`.
  - `ATM`: references `bank: BankService`, owns `dispenser: CashDispenser` (`1 -> 1`), `state: ATMState`, `active_card: str | None`, `active_account_id: str | None`, `max_tx_amount: int = 1000`, `_lock: Lock`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/atm/`) uses 11 files, forces `ATM` to be a global `Singleton` (making multi-ATM concurrency tests impossible), builds a 4-class Chain of Responsibility (`DispenseChain`, `NoteDispenser100`, `NoteDispenser50`, `NoteDispenser20`) that breaks on non-canonical cases like `$60` from `{50: 1, 20: 3}`, and adds 4 `ATMState` classes for a 3-state flow.
  - For a 45-minute Python interview, drop the Singleton, replace `DispenseChain` with a 15-line exact planner on `dict[int, int]`, and model `ATMState` as an enum checked by guard clauses inside `ATM`.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `BankService.accounts: dict[str, Account]` with per-account `Lock`; `CashDispenser.cassette: dict[int, int]` sorted descending by denomination; `ATM._lock: Lock` serializing calls on one physical machine.
  - Key invariants: `account.balance >= 0` always; every `cassette[d] >= 0`; `sum(d * c for d, c in dispensed.items()) == requested_amount`; locked cards cannot authenticate; no operation runs outside `AUTHENTICATED` state; money is never lost if bank debit or dispenser fails.
  - Concurrency boundary: each `ATM` holds `self._lock` during a single operation, and `BankService` holds `account.lock` during debit/credit/auth. Lock order is always `ATM._lock -> Account.lock`, so multi-ATM withdrawals against one account never deadlock or overdraft.
  - Complexity: `authenticate`, `get_balance`, `deposit` O(1); `plan_withdrawal` O(D * amount/min_denom) worst case or fast backtracking over 4 denominations (microseconds for `<= $1,000`).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock

class ATMState(Enum):
    IDLE = "idle"
    CARD_INSERTED = "card_inserted"
    AUTHENTICATED = "authenticated"

@dataclass
class Account:
    account_id: str
    balance: int
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass
class Card:
    card_number: str
    pin: str
    account_id: str
    failed_attempts: int = 0
    locked: bool = False

class BankService:
    def __init__(self) -> None:
        self.accounts: dict[str, Account] = {}
        self.cards: dict[str, Card] = {}
        self._card_lock = Lock()

    def authenticate(self, card_number: str, pin: str) -> str:
        with self._card_lock:
            card = self.cards.get(card_number)
            if card is None or card.locked:
                raise ValueError("Card invalid or locked")
            if card.pin != pin:
                card.failed_attempts += 1
                if card.failed_attempts >= 3:
                    card.locked = True
                raise ValueError("Invalid PIN")
            card.failed_attempts = 0
            return card.account_id

    def debit(self, account_id: str, amount: int) -> int:
        acct = self.accounts[account_id]
        with acct.lock:
            if amount <= 0 or acct.balance < amount:
                raise ValueError("Insufficient funds")
            acct.balance -= amount
            return acct.balance

    def credit(self, account_id: str, amount: int) -> int:
        acct = self.accounts[account_id]
        with acct.lock:
            if amount <= 0:
                raise ValueError("Invalid amount")
            acct.balance += amount
            return acct.balance

class CashDispenser:
    def __init__(self, cassette: dict[int, int]) -> None:
        self.cassette = dict(cassette)
        self.deposit_bin: dict[int, int] = {}

    def plan_withdrawal(self, amount: int) -> dict[int, int] | None:
        denoms = sorted(self.cassette.keys(), reverse=True)
        def backtrack(idx: int, rem: int, chosen: dict[int, int]) -> dict[int, int] | None:
            if rem == 0:
                return dict(chosen)
            if idx == len(denoms):
                return None
            d = denoms[idx]
            max_take = min(rem // d, self.cassette[d])
            for take in range(max_take, -1, -1):
                if take:
                    chosen[d] = take
                res = backtrack(idx + 1, rem - take * d, chosen)
                if res is not None:
                    return res
                chosen.pop(d, None)
            return None
        return backtrack(0, amount, {})

    def dispense(self, plan: dict[int, int]) -> dict[int, int]:
        for d, cnt in plan.items():
            if self.cassette.get(d, 0) < cnt:
                raise RuntimeError("Cassette depleted")
        for d, cnt in plan.items():
            self.cassette[d] -= cnt
        return dict(plan)

class ATM:
    def __init__(self, bank: BankService, dispenser: CashDispenser, max_tx: int = 1000) -> None:
        self._bank = bank
        self._dispenser = dispenser
        self._max_tx = max_tx
        self._state = ATMState.IDLE
        self._card: str | None = None
        self._account_id: str | None = None
        self._lock = Lock()

    def withdraw(self, amount: int) -> tuple[dict[int, int], int]:
        with self._lock:
            if self._state != ATMState.AUTHENTICATED or self._account_id is None:
                raise RuntimeError("Not authenticated")
            if amount <= 0 or amount > self._max_tx or amount % 10 != 0:
                raise ValueError("Invalid withdrawal amount")
            plan = self._dispenser.plan_withdrawal(amount)
            if plan is None:
                raise ValueError("ATM cannot dispense exact amount")
            new_balance = self._bank.debit(self._account_id, amount)
            try:
                bills = self._dispenser.dispense(plan)
            except Exception:
                self._bank.credit(self._account_id, amount)
                raise
            return bills, new_balance
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Non-greedy denomination test:** Stock `{50: 1, 20: 3, 10: 0}` and withdraw `$60`; assert `{20: 3}` is dispensed and balance decreases by `$60`.
  - **Two-ATM overdraft race:** Account starts with `$500`; two separate `ATM` instances withdraw `$400` simultaneously against the same `BankService`; assert exactly 1 succeeds and final balance is `$100`.
  - **PIN lockout & ejection:** Enter 3 wrong PINs sequentially; assert the card locks and ejects, and a 4th attempt with the correct PIN is rejected.
  - **Compensating rollback on dispenser failure:** Inject a dispenser that raises on `dispense()`; assert bank account balance is fully restored after the failure.
  - **Invalid state transitions:** Calling `withdraw()` before `insert_card()` or before `authenticate()`, or inserting a second card during an active session, raises cleanly without state corruption.
