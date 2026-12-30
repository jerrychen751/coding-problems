# Vending Machine - Interviewer Spec

- **Source:** `lld/systems/todo_vending_machine.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Product inventory with slot/product codes, prices, and stock counts; accepting coins and bills of valid denominations; full transaction lifecycle (select product -> insert money -> dispense + exact change return, or cancel with full refund); exact change-inventory tracking and insufficient-change protection; admin operations for restocking products, loading/collecting cash; and concurrency safety.
- **Out of scope:** Credit card/NFC network gateways, temperature sensors, physical motor/dispense hardware drivers, multi-item shopping carts (good mid-round wrench), promotional coupons, and persistent databases.

## Opening Prompt (Given Upfront)

Design an in-memory vending machine. The machine stocks multiple products with distinct prices and quantities, accepts coins and notes of supported denominations, dispenses the selected product and returns change when needed, supports admin restocking and money collection, handles edge cases like insufficient funds or out-of-stock items, and ensures data consistency under concurrent access.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Currency & denominations:** Single currency (USD) stored in exact integer cents. Support standard denominations, e.g., coins (`1, 5, 10, 25, 100` cents) and notes (`100, 500, 1000, 2000` cents). Reject unsupported denominations.
  - **Products & slots:** Each product/slot is identified by a unique `slot_code` (or `product_id`, e.g., `"A1"`) holding product name, unit `price_cents` (`> 0`), and non-negative integer `quantity`.
  - **Cash inventory:** Track exact counts per denomination inside the machine's cash box (and separately track money inserted during the current uncommitted transaction).
  - **Transaction model:** One item per transaction in baseline. Either order of interaction is valid (`select -> insert -> dispense` or `insert -> select -> dispense`), just enforce clear state transitions and support `cancel()` before dispensing.
- **Core Business Rules & Limits**
  - **Transaction lifecycle:** States cover `IDLE` -> product selected / money inserted -> `DISPENSING` -> back to `IDLE` (with `cancel()` returning all inserted money anytime before dispensing completes).
  - **Dispense & exact change rule:** When the user completes a purchase:
    - Product must exist and have `quantity >= 1`.
    - Inserted amount must be `>= price_cents`.
    - The machine must verify it can make exact change (`inserted - price_cents`) using the combined candidate pool (existing cash box + customer-inserted denominations) BEFORE committing the dispense, while keeping inserted denominations segregated until commit so `cancel()` always refunds the exact inserted money.
    - If exact change cannot be made, reject the purchase, keep inventory intact, and refund the customer's inserted money (or let them cancel/provide exact change).
  - **Atomicity of dispense:** Deducting 1 unit of product, adding inserted denominations to the cash box, deducting returned change denominations, and resetting current transaction balance must happen atomically.
  - **Admin operations:**
    - `restock(slot_code, quantity)` adds units (or registers a new slot/product).
    - `load_change(denominations)` adds coins/notes for making change.
    - `collect_cash()` withdraws cash (all cash or surplus above a float) only when no customer transaction is mid-flight, or safely serialized with transactions.
- **Exact Boundaries & Edge Cases**
  - **Out of stock:** Selecting or purchasing an item with `quantity == 0` fails cleanly without keeping the customer's money.
  - **Insufficient funds:** Attempting to dispense when `inserted < price_cents` fails cleanly, keeping the transaction open so the customer can insert more money or cancel.
  - **Cannot make exact change:** E.g., item costs `$0.75`, customer inserts `$1.00`, and the machine only has `$1.00` notes and no coins - purchase must fail cleanly without losing inventory or short-changing the customer.
  - **Cancel with zero balance:** Cancelling when no money is inserted returns empty change cleanly.
  - **Invalid inputs:** Reject non-positive prices, negative restock quantities, unsupported denominations, or admin cash collection while a transaction is active (or serialize cleanly).
  - **Overpayment / exact payment:** If `inserted == price_cents`, dispense with empty change; if `inserted > price_cents`, return exact denominations summing to `inserted - price_cents`.
- **API, Return Values & Error Contracts**
  - **Core customer operations:** `select_product(slot_code)`, `insert_money(denomination, count=1)`, `dispense()` -> `(Product, change_denominations)`, `cancel()` -> `refund_denominations`, `get_inventory()`.
  - **Core admin operations:** `add_product(...)`, `restock(slot_code, quantity)`, `load_cash(denominations)`, `collect_cash()` -> `collected_denominations`, `get_cash_balance()`.
  - **Error handling:** Raise explicit domain errors for out of stock, insufficient funds, unable to make exact change, invalid state transition, unknown slot, or unsupported denomination.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process model.
  - **Time:** No wall-clock timers required in baseline.
  - **Concurrency:** Although a physical vending machine serves one customer at a time at the keypad, concurrent threads (e.g., overlapping customer requests or an admin restock/cash collection arriving mid-transaction) must never corrupt inventory counts, double-dispense the last item, or lose inserted cash.
- **Scale & Non-Functional Targets**
  - **Target scale:** ~50 product slots, ~10 currency denominations.
  - **Correctness focus:** Clean state machine discipline, exact integer-cent math, atomic dispense + change calculation, and complete handling of failure/refund paths.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **State representation:** Representing machine states (`IDLE`, `HAS_MONEY` / `PRODUCT_SELECTED`, `DISPENSING`, `MAINTENANCE`) via explicit per-state behavior classes vs. guarded state transitions inside the machine controller.
- **Change-making algorithm:** Greedy largest-denomination-first (exact for canonical US coin/note sets when supply is unlimited, yet can fail when a denomination is depleted!) vs. bounded dynamic programming / backtracking when coin counts are limited.
- **Using customer-inserted cash for change:** Treating the customer's inserted coins as part of the change pool vs. keeping them segregated until dispense commits (note: if segregated, a `$5` bill cannot make change for itself, whereas a customer inserting a `$1` + quarter for a `$1.05` item might affect coin availability).
- **Concurrency model:** Serializing all operations on the machine with a single lock vs. blocking admin `collect_cash` while a customer session is open (maintenance mode).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Greedy change trap with depleted denominations:** Suppose the machine has three `20`-cent coins (or three dimes) and one `50`-cent coin (or one quarter) and zero nickels, and needs to return `60` cents (or `30` cents). Greedy picks `50` (or `25`) and gets stuck, even though `20 + 20 + 20` (or `10 + 10 + 10`) succeeds! Ask how they detect and fix this.
- **Multi-item cart + cashless card payment:** Allow customers to select multiple items in one session and pay either with cash (returning change) or a card payment processor (no change needed, exact charge). Ask how their state model, inventory reservation, and payment handling extend cleanly.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Suppose a customer inserts `$1.00` for a `$0.65` soda, and the machine's cash box only contains `$5.00` bills and no coins. Walk through what happens step by step in your `dispense()` method.
- **Level 2 (Constraint or property reminder):** Dispensing mutates three things together - product stock, inserted balance, and cash-box denomination counts - and a failure in change calculation must leave both stock and the customer's money untouched. Which checks must succeed before any mutation runs?
- **Level 3 (Conceptual pivot):** Validate stock, funds, and exact denomination-level change availability up front before mutating any state, keep inserted cash separate from the committed cash box until dispense succeeds (so `cancel()` always returns exact inserted money), and guard machine transitions cleanly.
- **Level 4 (Direct rescue):** Split into `Inventory` (slots with price/qty), `CashRegister` (denomination counts + exact bounded change solver), and `VendingMachine` (explicit state enum/states, current selected slot + inserted denomination map, serialized under a lock); inside `dispense()`, verify stock >= 1, funds >= price, and `compute_change(inserted - price)` before atomically decrementing stock, merging inserted cash, deducting change, and resetting transaction state.

## Optimal Clarifying Questions (Candidate Checklist)

- **Denominations & integer cents:** "Should all prices and cash use integer cents with a fixed set of supported US coins/notes (`1, 5, 10, 25, 100, 500, 1000, 2000`), rejecting unsupported denominations?" (Default: yes.)
- **Interaction order & cancellation:** "Should we support selecting a product, inserting money, dispensing one item per transaction, and calling `cancel()` anytime before dispense to get exact inserted denominations back?" (Default: yes.)
- **Exact change guarantee & bounded coin counts:** "Must `dispense()` verify it can make exact change from actual denomination counts BEFORE deducting product stock, failing atomically if change is impossible?" (Default: yes, using bounded change calculation rather than assuming infinite coins.)
- **Admin maintenance vs. active transactions:** "Should admin `restock`, `load_cash`, and `collect_cash` be serialized cleanly and reject `collect_cash` while a customer transaction has inserted money?" (Default: yes.)
- **Concurrency model:** "Is a single machine-level lock appropriate since a physical vending machine serves one customer session at a time while preventing admin/customer races?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
VendingMachine (1)
  -> _slots: dict[str, ProductSlot(slot_code, name, price_cents, quantity)]
  -> _cash_box: dict[int, int]         (committed denomination_cents -> count)
  -> _inserted: dict[int, int]         (uncommitted current-session denomination_cents -> count)
  -> _selected_slot: str | None
  -> _state: MachineState (IDLE | ACTIVE_TX)
  -> _lock: threading.Lock

CashRegister (helper or methods) -> compute_change(target_cents, available_counts) -> dict[int, int] | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Avoid AlgoMaster's Singleton + 4-class State boilerplate unless requested:** `lld/solutions/python/vendingmachine/` splits `IdleState`, `ReadyState`, `DispenseState`, `ReturnChangeState`, `Coin`, `Item`, `Inventory`, and a `Singleton` `VendingMachine` across 8 files - and STILL forgets bounded exact-change making (it simply returns `float` change without checking whether the machine has the coins!).
- **Segregated `_inserted` map makes `cancel()` trivial and exact:** Keeping customer-inserted coins/notes separate from `_cash_box` until `dispense()` commits guarantees `cancel()` returns exact inserted denominations without touching the float, while `dispense()` solves change against the merged candidate pool `{d: _cash_box[d] + _inserted[d]}` before committing atomically.
- **Bounded DP / memoized backtracking for exact change:** Greedy fails when a denomination runs out (e.g., needing `30c` with one `25c` coin and three `10c` coins and zero `5c` coins!). A 15-line bounded DP over `<= 10` denominations solves every case exactly in microseconds.

### Data Structures, Invariants & Complexity

- **Bounded exact-change solver:** Standard 0/1 / bounded coin-change DP (or recursive DFS over sorted denominations with memoization on `(idx, remaining)`), returning the exact `{denom: count}` map or `None` if impossible.
- **Key invariants:**
  - Every `slot.quantity >= 0`, every `cash_box[d] >= 0`, and every denomination `d` is in `VALID_DENOMINATIONS`.
  - Failed `dispense()` (out of stock, insufficient funds, or cannot make exact change) leaves `_slots`, `_cash_box`, and `_inserted` completely unchanged.
  - `collect_cash()` is forbidden whenever `_inserted` is non-empty.
- **Complexity:** `select_product`, `insert_money`, `cancel`, `restock` are O(1); `dispense` is O(D * change_cents / gcd) where D <= 10 denominations (microseconds for realistic change amounts).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
import threading

VALID_DENOMINATIONS: frozenset[int] = frozenset({1, 5, 10, 25, 100, 500, 1000, 2000})


@dataclass
class ProductSlot:
    slot_code: str
    name: str
    price_cents: int
    quantity: int


def make_exact_change(target: int, counts: dict[int, int]) -> dict[int, int] | None:
    if target == 0:
        return {}
    denoms = sorted((d for d, c in counts.items() if c > 0 and d <= target), reverse=True)
    memo: dict[tuple[int, int], bool] = {}

    def dfs(idx: int, rem: int, chosen: dict[int, int]) -> bool:
        if rem == 0:
            return True
        if idx == len(denoms) or (idx, rem) in memo:
            return False
        d = denoms[idx]
        max_take = min(counts[d], rem // d)
        for take in range(max_take, -1, -1):
            if take:
                chosen[d] = take
            if dfs(idx + 1, rem - take * d, chosen):
                return True
            chosen.pop(d, None)
        memo[(idx, rem)] = False
        return False

    result: dict[int, int] = {}
    return result if dfs(0, target, result) else None


class VendingMachine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._slots: dict[str, ProductSlot] = {}
        self._cash_box: dict[int, int] = {d: 0 for d in VALID_DENOMINATIONS}
        self._inserted: dict[int, int] = {}
        self._selected: str | None = None

    def insert_money(self, denom_cents: int, count: int = 1) -> int:
        if denom_cents not in VALID_DENOMINATIONS or count <= 0:
            raise ValueError("Unsupported denomination or non-positive count")
        with self._lock:
            self._inserted[denom_cents] = self._inserted.get(denom_cents, 0) + count
            return sum(d * c for d, c in self._inserted.items())

    def dispense(self) -> tuple[str, dict[int, int]]:
        with self._lock:
            if self._selected is None or self._selected not in self._slots:
                raise ValueError("No valid product selected")
            slot = self._slots[self._selected]
            if slot.quantity <= 0:
                raise ValueError("Product out of stock")
            paid = sum(d * c for d, c in self._inserted.items())
            if paid < slot.price_cents:
                raise ValueError("Insufficient funds")
            pool = {d: self._cash_box[d] + self._inserted.get(d, 0) for d in VALID_DENOMINATIONS}
            change = make_exact_change(paid - slot.price_cents, pool)
            if change is None:
                raise ValueError("Cannot make exact change")
            slot.quantity -= 1
            for d, c in self._inserted.items():
                self._cash_box[d] += c
            for d, c in change.items():
                self._cash_box[d] -= c
            self._inserted.clear()
            self._selected = None
            return slot.name, change

    def cancel(self) -> dict[int, int]:
        with self._lock:
            refund = dict(self._inserted)
            self._inserted.clear()
            self._selected = None
            return refund
```

### Must-Pass Verification & Edge-Case Tests

- **Greedy-trap exact change:** Cash box has `{25: 1, 10: 3}` (no nickels), item costs `$0.70`, customer inserts `$1.00` (needs `30c` change) -> `make_exact_change` returns `{10: 3}` instead of greedily failing after picking `25`.
- **Impossible change rolls back cleanly:** Item costs `$0.75`, customer inserts `$1.00`, cash box has zero coins -> `dispense()` raises `ValueError`, product quantity stays unchanged, and `cancel()` returns `{100: 1}`.
- **Insufficient funds allows topping up:** Selecting `$1.50` item and inserting `$1.00` -> `dispense()` fails while preserving `$1.00` balance; inserting `$0.50` then `dispense()` succeeds with `{}` change.
- **Out-of-stock & invalid denomination rejection:** Inserting `3`-cent coin or dispensing a `quantity == 0` slot raises `ValueError` without keeping money or going negative.
- **Admin cash collection guard:** Calling `collect_cash()` while customer has inserted `$1.00` raises `ValueError`; after transaction finishes/cancels, `collect_cash()` drains committed cash box cleanly.
