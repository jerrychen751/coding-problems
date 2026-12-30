# Coffee Vending Machine - Interviewer Spec

- **Source:** lld/systems/todo_coffee_vending_machine.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Configurable coffee menu (e.g., espresso, cappuccino, latte) where each drink has a price and a fixed ingredient recipe (ingredient + required quantity).
  - Displaying available menu options and prices (including reflecting whether a drink is currently makeable from remaining stock).
  - Ordering workflow: select drink, submit payment, verify ingredients and payment atomically, deduct ingredients, dispense drink, and return exact change.
  - Ingredient inventory management: refill stock, configure per-ingredient low-stock thresholds, and emit low-stock notifications through a mockable alert hook.
  - Thread-safe concurrent ordering and restocking within a single process.
- **Out of scope:**
  - Physical brewing hardware control (boilers, water temperature, grinder motors, cup sensors) and touchscreen GUI.
  - Coin/bill denomination change-making vaults (treat payment and change as integer cents unless asked; coin inventory makes a great mid-round wrench).
  - Drink customization/add-ons like oat milk, extra shot, or cup sizes (keep as a mid-round wrench).
  - Card/NFC payment gateways, loyalty points, analytics, and database persistence.

## Opening Prompt (Given Upfront)

Design a coffee vending machine that supports multiple coffee types (such as espresso, cappuccino, and latte), each with a price and an ingredient recipe. The machine should display its menu, let users select a coffee and pay, dispense the coffee and return change if needed, track ingredient inventory with low-stock notifications, and handle concurrent requests safely.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Ingredients:** Named consumables (e.g., `water_ml`, `coffee_beans_g`, `milk_ml`, `sugar_g`) tracked as non-negative integer quantities in a consistent unit per ingredient.
  - **Coffee recipe:** Each menu item has a unique name/ID, price (in integer cents), and required integer quantities for one or more ingredients.
  - **Inventory thresholds:** Each ingredient has a non-negative integer `low_stock_threshold` and `max_capacity` (`0 <= low_stock_threshold <= max_capacity`).
  - **Low-stock notification:** Emitted via a pluggable alert callback/notifier whenever an ingredient's stock crosses or drops to/below its threshold.
- **Core Business Rules & Limits**
  - **Single-order dispensing:** Each request orders one coffee at a time (or a quantity if the candidate wants, though single-drink per order is sufficient for v1).
  - **Payment rule:** Payment must be at least the drink's price (`payment_cents >= price_cents`); exact change (`payment_cents - price_cents`) is returned on success. If payment is insufficient, reject the order, deduct no ingredients, and refund the full payment.
  - **Atomic ingredient deduction:** Before deducting anything, verify every ingredient in the recipe has enough stock. If any single ingredient is short, deduct nothing, dispense nothing, and refund the full payment.
  - **Low-stock alert trigger:** Emit a low-stock alert once when an ingredient crosses from `> low_stock_threshold` down to `<= low_stock_threshold`, and reset its alerted flag once refilled strictly above `low_stock_threshold`.
  - **Restocking:** Admin/operator can add stock for any ingredient (rejecting negative amounts and capping or rejecting above `max_capacity` if capacity is modeled).
- **Exact Boundaries & Edge Cases**
  - **Exact stock match:** If remaining milk is 100 ml and a latte needs 100 ml, the latte succeeds, milk becomes 0 ml, and a low-stock alert triggers.
  - **Exact payment match:** If `payment_cents == price_cents`, dispense succeeds with `change_cents == 0`.
  - **Unknown drink or disabled recipe:** Ordering an unrecognized drink returns a clear error without touching inventory or accepting payment.
  - **Negative or zero payment / refill:** Reject negative payment or non-positive refill quantities cleanly.
  - **Concurrent last-cup race:** If only enough coffee beans remain for 1 espresso and two threads order simultaneously, exactly one succeeds and receives espresso + change, and the other fails with out-of-stock and receives its full payment back.
  - **Dispense failure:** If dispensing fails mid-step (e.g., simulated hardware error), neither charge the user nor lose track of inventory inconsistency (refund payment cleanly).
- **API, Return Values & Error Contracts**
  - **Menu display:** Return the list of coffees with name, price, and whether currently available given live stock (read-only view so callers cannot mutate recipes).
  - **Order / dispense result:** Return a structured dispense result containing the drink dispensed and `change_cents` (or raise/return a clear error distinguishing unknown drink, insufficient payment, and insufficient ingredients).
  - **Refill and admin operations:** Support adding/updating recipes, refilling ingredients, and reading current inventory snapshot.
  - **Monetary precision:** Use integer cents for prices, payments, and change.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** No brewing wall-clock sleeps required; dispensing executes synchronously in tests.
  - **Concurrency:** Single-process multithreaded; inventory check + deduction + dispensing order must be atomic so two concurrent orders never drive an ingredient negative.
- **Scale & Non-Functional Targets**
  - **Target scale:** 5-20 coffee recipes, 5-20 ingredients, and dozens of concurrent simulated customer/restocker threads.
  - **Latency expectations:** Menu checks and orders execute in microseconds; low-stock notification callbacks should not block or corrupt inventory state if a notifier throws an exception.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **State modeling vs. single dispense call:** If asked whether to model an interactive multi-step machine lifecycle (idle -> drink selected -> paid -> dispensing) or a single atomic `order(drink, payment)` API, reflect back: "What tradeoffs do you see between a stateful multi-step session and a single transactional call under concurrent requests?"
- **Notification execution:** If asked whether low-stock alerts should fire synchronously during dispense or asynchronously, ask what happens if the alert handler is slow or raises an error while the inventory lock is held.
- **Recipe extensibility:** If asked how to structure recipes so new drinks can be added at runtime without editing code, ask whether drinks should be data-configured objects or subclasses and what tradeoffs each brings.
- **Locking granularity:** If asked whether to lock per-ingredient or lock the whole inventory/machine, ask about deadlock risks when two drinks share ingredients (like water and milk) in different orders.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Customizable add-ons and cup sizes):** Product now wants size multipliers (`SMALL`, `MEDIUM`, `LARGE` scaling recipe ingredients and price) plus optional add-ons (extra espresso shot, oat milk swap, caramel syrup) that also consume inventory. How cleanly does your recipe and pricing model absorb this?
- **Wrench 2 (Finite coin/bill change dispenser):** The machine no longer has infinite change; it holds finite counts of coins/bills ($5, $1, 25c, 10c, 5c). If a customer pays $5 for a $2.50 latte and the machine cannot make $2.50 in change, it must reject the order before deducting ingredients and return the customer's exact tender.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if Espresso requires coffee beans + water, a Latte requires milk + coffee beans, and two threads reserve ingredients one by one without coordinating across the full recipe?
- **Level 2 (Constraint or property reminder):** Checking ingredient availability and deducting all ingredients for a recipe must happen as one atomic all-or-nothing step, and low-stock notifications should not roll back or deadlock a completed dispense.
- **Level 3 (Conceptual pivot):** Separate inventory validation/deduction from payment/change calculation and alert delivery: validate payment first, acquire the inventory lock once to check all recipe ingredients before deducting any, capture any newly low ingredients, release the lock, and then trigger alerts.
- **Level 4 (Direct rescue):** Guard the inventory object with a single lock; inside a `reserve_for_recipe(recipe)` method, check every `(ingredient, qty)` first, return false/raise if any is short, otherwise subtract all quantities and return the newly-crossed low-stock ingredient names so alerts fire outside the lock.

## Optimal Clarifying Questions (Candidate Checklist)

- **Atomic order API vs. multi-step physical session:** "Should ordering be a single transactional `order(drink_name, payment_cents)` call or a stateful insert-coin -> select -> dispense flow?" -> Default: single transactional `order()` call for clean concurrency.
- **Currency and change-making scope:** "Should payment and change use exact integer cents without finite coin vaults in v1?" -> Default: integer cents with unlimited change; finite coin inventory is a follow-up wrench.
- **Low-stock alert deduplication:** "Should low-stock alerts fire on every subsequent drink while low, or once on crossing `<= threshold` until refilled above it?" -> Default: edge-triggered once per crossing, reset on refill above threshold.
- **Recipe configuration vs. hardcoded drinks:** "Should drinks be configurable data recipes added at runtime rather than fixed subclasses?" -> Default: data-driven `DrinkRecipe` map so new drinks need zero code changes.
- **Notifier failure isolation:** "If the alert callback raises an error or is slow, should the drink still dispense cleanly?" -> Default: yes, fire alerts outside the inventory lock inside `try/except`.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `IngredientStock`: `name: str`, `quantity: int`, `low_threshold: int`, `max_capacity: int`, `alerted: bool = False`.
  - `DrinkRecipe` (frozen dataclass): `name: str`, `price_cents: int`, `ingredients: dict[str, int]`.
  - `DispenseResult` (frozen dataclass): `drink_name: str`, `change_cents: int`.
  - `AlertNotifier(Protocol)`: `notify_low_stock(ingredient: str, remaining: int) -> None`.
  - `Inventory`: owns `stocks: dict[str, IngredientStock]` (`1 -> *`) and `_lock: Lock`; methods `can_make(recipe) -> bool`, `reserve(recipe) -> list[tuple[str, int]]`, `refill(name, qty) -> int`, `snapshot() -> dict[str, int]`.
  - `CoffeeVendingMachine`: owns `recipes: dict[str, DrinkRecipe]` (`1 -> *`), `inventory: Inventory` (`1 -> 1`), references `notifier: AlertNotifier`; methods `get_menu()`, `add_recipe(recipe)`, `order(drink_name, payment_cents) -> DispenseResult`, `refill(ingredient, qty)`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/coffeevendingmachine/`) spreads 9 files across two global `Singleton`s (`CoffeeVendingMachine` and `Inventory`), a `CoffeeFactory`, three hardcoded `Coffee` subclasses (`Espresso`, `Cappuccino`, `Latte`), a speculative `CoffeeDecorator` hierarchy, and 4 `VendingMachineState` classes.
  - For a 45-minute Python interview, drop both Singletons, `CoffeeFactory`, `Coffee` subclasses, `Decorator`, and `State` classes. Modeling drinks as data-driven `DrinkRecipe` records and guarding multi-ingredient deduction under one `Inventory` lock is shorter, deadlock-free, and trivially extensible.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `recipes: dict[str, DrinkRecipe]`, `inventory.stocks: dict[str, IngredientStock]`.
  - Key invariants: every ingredient satisfies `0 <= quantity <= max_capacity`; recipe deduction is strictly all-or-nothing (if milk is short, coffee beans and water remain untouched); `payment_cents >= price_cents` before any stock deduction; alerts fire outside the lock and never roll back a dispense.
  - Concurrency boundary: a single `Inventory._lock` serializes all multi-ingredient check-and-deduct and refill operations, completely preventing cross-ingredient deadlocks (e.g., Espresso locking beans->water while Latte locks milk->beans).
  - Complexity: `order` O(I) in recipe ingredients; `get_menu` O(R * I_avg); `refill` O(1).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass
from threading import Lock
from typing import Protocol

@dataclass(frozen=True)
class DrinkRecipe:
    name: str
    price_cents: int
    ingredients: dict[str, int]

@dataclass
class IngredientStock:
    name: str
    quantity: int
    low_threshold: int
    max_capacity: int
    alerted: bool = False

@dataclass(frozen=True)
class DispenseResult:
    drink_name: str
    change_cents: int

class AlertNotifier(Protocol):
    def notify_low_stock(self, ingredient: str, remaining: int) -> None: ...

class Inventory:
    def __init__(self, stocks: list[IngredientStock]) -> None:
        self._stocks = {s.name: s for s in stocks}
        self._lock = Lock()

    def reserve(self, recipe: DrinkRecipe) -> list[tuple[str, int]]:
        with self._lock:
            for name, need in recipe.ingredients.items():
                stock = self._stocks.get(name)
                if stock is None or stock.quantity < need:
                    raise ValueError(f"Insufficient ingredient: {name}")
            newly_low: list[tuple[str, int]] = []
            for name, need in recipe.ingredients.items():
                stock = self._stocks[name]
                stock.quantity -= need
                if stock.quantity <= stock.low_threshold and not stock.alerted:
                    stock.alerted = True
                    newly_low.append((name, stock.quantity))
            return newly_low

    def refill(self, name: str, qty: int) -> int:
        if qty <= 0:
            raise ValueError("Refill quantity must be positive")
        with self._lock:
            stock = self._stocks[name]
            if stock.quantity + qty > stock.max_capacity:
                raise ValueError("Exceeds max capacity")
            stock.quantity += qty
            if stock.quantity > stock.low_threshold:
                stock.alerted = False
            return stock.quantity

class CoffeeVendingMachine:
    def __init__(self, inventory: Inventory, notifier: AlertNotifier) -> None:
        self._inventory = inventory
        self._notifier = notifier
        self._recipes: dict[str, DrinkRecipe] = {}

    def order(self, drink_name: str, payment_cents: int) -> DispenseResult:
        recipe = self._recipes.get(drink_name)
        if recipe is None:
            raise ValueError("Unknown drink")
        if payment_cents < recipe.price_cents:
            raise ValueError("Insufficient payment")
        alerts = self._inventory.reserve(recipe)
        for ing, rem in alerts:
            try:
                self._notifier.notify_low_stock(ing, rem)
            except Exception:
                pass
        return DispenseResult(recipe.name, payment_cents - recipe.price_cents)
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **All-or-nothing shortage:** Latte needs 100 ml milk + 20 g beans; stock has 50 ml milk + 100 g beans; assert `order("latte", 500)` raises and beans remain exactly 100 g.
  - **Concurrent last-cup race:** Stock holds beans for exactly 1 espresso; 8 threads call `order("espresso", 300)` concurrently; assert exactly 1 succeeds and beans finish at `0` (never negative).
  - **Edge-triggered low-stock alert & refill reset:** Dispense across `low_threshold` (fires once), dispense again while still low (no duplicate alert), refill above `low_threshold`, then dispense back to `<= threshold` (fires again).
  - **Exact payment & exact stock boundaries:** Paying exact `price_cents` returns `change_cents == 0`; using the exact last unit of an ingredient leaves `0` and succeeds.
  - **Faulty notifier isolation:** Pass a notifier that raises `RuntimeError`; assert `order()` still returns `DispenseResult` with deducted stock intact.
