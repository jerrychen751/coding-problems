# Restaurant Management System - Interviewer Spec

- **Source:** `lld/systems/todo_restaurant_management.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Menu and ingredient inventory tracking, table reservations, order placement and kitchen status lifecycle, billing and multi-method payment handling, basic staff roster/role tracking, simple sales and low-inventory reports, and thread-safe stock/table updates.
- **Out of scope:** External payment gateway networking, physical kitchen printer drivers, shift-scheduling optimization, tax/tip jurisdiction rules, customer loyalty programs, and persistent SQL databases.

## Opening Prompt (Given Upfront)

Design an in-memory restaurant management system. Customers can browse the menu, make table reservations, and place orders. The system tracks menu items and ingredient inventory, manages order preparation, billing, and multiple payment methods (cash, credit card, mobile), stores staff records (roles, schedules, performance), produces management reports on sales and inventory, and safely handles concurrent access.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Menu & ingredients:** Each menu item has a unique ID, name, price in integer cents (`price_cents > 0`), availability flag, and a recipe mapping required ingredient IDs to positive integer quantities (defaulting to a 1:1 item-stock entry if no multi-ingredient recipe is specified).
  - **Tables & reservations:** Tables have a unique ID and seating capacity. A reservation binds a customer name/ID, party size, table ID, and half-open time slot `[start_time, end_time)` (default duration 90 minutes).
  - **Orders:** An order has a unique ID, optional table or customer reference, list of line items (menu item + quantity + unit price snapshot in cents), order status, and payment status. No tax/tip computation is required in baseline.
  - **Staff:** Staff members have an ID, name, role (e.g., `WAITER`, `CHEF`, `MANAGER`, `CASHIER`), assigned shifts/schedule entries, and basic activity counters (such as orders served or prepared).
  - **Payments:** Payments record order ID, amount, payment method (`CASH`, `CREDIT_CARD`, `MOBILE`), status, and timestamp.
- **Core Business Rules & Limits**
  - **Order lifecycle:** Orders progress through `PLACED -> PREPARING -> READY -> SERVED -> PAID` (or `CANCELLED` before preparation completes). Invalid transitions are rejected.
  - **Inventory deduction:** Placing an order checks and deducts required inventory atomically so two concurrent orders cannot oversell the last unit of an ingredient or dish. Cancelling an unstarted order restores deducted inventory.
  - **All-or-nothing order validation:** If any line item in an order lacks sufficient inventory or is unavailable, reject the entire order without partially deducting stock.
  - **Reservation conflict rule:** A table can hold at most one active reservation for any overlapping time window, and its capacity must be at least the party size.
  - **Billing & payments:** An order's total is calculated from the item prices at order time. Support full payment via cash (with change calculation if tendered exceeds total), credit card, or mobile payment; an order cannot be paid twice.
  - **Reports:** Provide a sales summary (total revenue, order count, breakdown by menu item over a time range) and an inventory report (current stock levels and items below a low-stock threshold).
- **Exact Boundaries & Edge Cases**
  - **Zero or negative quantities:** Reject non-positive item quantities, non-positive prices, non-positive party sizes, and negative restock amounts.
  - **Exact reservation boundaries:** Treat reservation slots as half-open `[start, end)`: a reservation ending at 19:00 does not conflict with one starting at 19:00.
  - **Insufficient cash or failed payment:** If tendered cash is less than the bill total (or a payment fails), the order remains unpaid and can be retried.
  - **Price changes after ordering:** Updating a menu item's price does not retroactively change the bill of already-placed orders.
  - **Cancelling after serving/payment:** Once an order is `SERVED` or `PAID`, it cannot be cancelled.
- **API, Return Values & Error Contracts**
  - **Core operations:** Menu/inventory (`add_menu_item`, `restock_ingredient`, `get_menu`), reservations (`create_reservation`, `cancel_reservation`), orders (`place_order`, `update_order_status`, `cancel_order`), payments (`pay_order`), staff (`add_staff`, `assign_shift`), and reporting (`get_sales_report`, `get_inventory_report`).
  - **Error handling:** Raise descriptive domain errors for out-of-stock orders, overlapping table reservations, invalid status transitions, duplicate payment, and unknown IDs.
  - **Read snapshots:** Queries like `get_menu()` and reports return read-only copies or DTOs so callers cannot mutate live inventory or order totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only for a single restaurant location.
  - **Time:** Accept explicit timestamps/time slots (or an injected clock) so reservation overlaps and sales report date ranges are deterministic to test.
  - **Concurrency:** Multiple waiters, kiosks, and kitchen screens operate concurrently. Inventory checks/deductions, table reservation conflict checks, and order payment transitions must be atomic and thread-safe.
- **Scale & Non-Functional Targets**
  - **Target scale:** One restaurant with ~50 tables, ~150 menu items, ~300 ingredients, ~100 staff, and a few thousand orders per day.
  - **Performance target:** Order placement, inventory updates, and reservation checks should complete in milliseconds with no deadlocks across shared ingredients.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Inventory granularity:** Tracking stock at the raw ingredient level (recipes) vs. finished menu item counts, and how to handle atomicity when one dish consumes multiple ingredients.
- **Payment method extensibility:** Modeling cash, credit card, and mobile payments cleanly so new payment types (gift cards, split tender) can be added without modifying core billing logic.
- **Order modification vs. immutable orders:** Allowing items to be added/removed from an open order vs. appending supplemental sub-orders, and how each affects kitchen state and inventory.
- **Locking scope for multi-ingredient orders:** Locking the entire inventory vs. locking individual ingredients in a canonical order to prevent deadlocks.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Split bills and partial payments:** Customers at a table want to split a single order across multiple payment methods (e.g., half cash, half credit card) or by seat. Ask how their payment model, order status transitions, and sales reporting adapt.
- **Waitlist and table combining:** A party of 8 wants a reservation when only two adjacent 4-top tables are free, or wants to join a waitlist when full. Ask what changes in table allocation and reservation conflict detection.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Suppose two waiters simultaneously submit orders that both need the last 2 units of salmon, and one order also needs steak. What happens in your code if the salmon check fails after steak was already deducted?
- **Level 2 (Constraint or property reminder):** An order touches multiple ingredients at once, and a bill depends on the price when the order was placed rather than the live menu price. Which checks need to finish before any state is mutated?
- **Level 3 (Conceptual pivot):** Use a validate-all-then-mutate transaction boundary for order placement (and reservation booking), and snapshot unit prices on each order line item while isolating payment handling behind a common interface.
- **Level 4 (Direct rescue):** Split the system into `MenuInventoryService`, `ReservationService`, `OrderService`, `PaymentService`, and `StaffService`; inside `place_order`, acquire the inventory lock, verify every required ingredient quantity first, deduct all of them together, and snapshot prices on the order before returning.

## Optimal Clarifying Questions (Candidate Checklist)

- **Inventory granularity:** "Should inventory track raw ingredients via recipes per menu item, or simple per-dish stock counts?" (Default: ingredient recipe dict per menu item so shared ingredients across dishes stay atomic.)
- **Price snapshots & currency:** "Should prices use integer cents and be snapshotted onto order line items at order time so later menu price updates never alter open bills?" (Default: yes, integer cents with zero tax/tip in baseline.)
- **Order lifecycle & cancellation:** "Is the lifecycle `PLACED -> PREPARING -> READY -> SERVED -> PAID`, with cancellation allowed only before `SERVED` and restoring inventory if unstarted?" (Default: yes.)
- **Reservation overlap boundary:** "Should table reservations use half-open `[start, end)` intervals (default 90 minutes) where `capacity >= party_size`?" (Default: yes.)
- **Payment methods & extensibility:** "Should we support `CASH` (with change), `CREDIT_CARD`, and `MOBILE` behind a clean payment processor interface, disallowing double-payment?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
RestaurantService (Coordinator)
  -> menu_items: dict[str, MenuItem(item_id, name, price_cents, available, recipe: dict[str, int])]
  -> ingredients: dict[str, int]           (ingredient_id -> stock_qty)
  -> tables: dict[str, Table(table_id, capacity)]
  -> reservations: dict[str, Reservation(res_id, table_id, customer, party_size, start, end, active)]
  -> orders: dict[str, Order(order_id, table_id, items: list[OrderLine], status, total_cents, paid)]
  -> payments: dict[str, Payment(payment_id, order_id, method, amount_cents, change_cents, created_at)]
  -> staff: dict[str, StaffMember(staff_id, name, role, shifts, orders_handled)]
  -> payment_processor: PaymentProcessor (Protocol)
  -> _inv_lock / _res_lock / _order_lock: threading.Lock
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 17-file pattern soup:** `lld/solutions/python/restaurantmanagementsystem/` introduces `Command` objects, `OrderItemStates`, `OrderObserver`, `Decorators` (toppings), and a `Singleton` `RestaurantManagementSystemFacade`. None of Command, Decorator, or per-item State subclasses are needed for a clean 45-minute solution.
- **Validate-all-then-mutate instead of rollback choreography:** Computing aggregate required ingredients across all line items of an order and validating every ingredient before deducting any unit guarantees all-or-nothing atomicity in 10 lines without undo commands.
- **Single clean `PaymentProcessor` `Protocol`:** Isolates payment method handling (`CASH`, `CREDIT_CARD`, `MOBILE`) cleanly without proliferating empty wrapper classes.

### Data Structures, Invariants & Complexity

- **Aggregate recipe demand:** `place_order` sums `recipe[ing] * qty` across all line items into one `needed: dict[str, int]` map before acquiring `_inv_lock`, validating `ingredients[ing] >= need` for all entries, and committing all deductions together.
- **Reservation overlap check:** Per-table active reservations checked for `existing.start < new_end and new_start < existing.end` (half-open `[start, end)` semantics) under `_res_lock`.
- **Key invariants:**
  - `ingredients[ing] >= 0` always; failed orders deduct zero stock.
  - Order total equals `sum(line.unit_price_cents * line.qty)` frozen at order creation time.
  - Strictly validated state transitions (`PLACED -> PREPARING -> READY -> SERVED -> PAID`; `CANCELLED` only from `PLACED`/`PREPARING`); an order can be paid at most once.
- **Complexity:** `place_order` is O(I) where I is total recipe ingredients in the order; `create_reservation` is O(R_table) for active reservations on that table; `pay_order` is O(1).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import threading
import time
from typing import Callable
import uuid


class OrderStatus(str, Enum):
    PLACED = "PLACED"
    PREPARING = "PREPARING"
    READY = "READY"
    SERVED = "SERVED"
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class PaymentMethod(str, Enum):
    CASH = "CASH"
    CREDIT_CARD = "CREDIT_CARD"
    MOBILE = "MOBILE"


@dataclass(frozen=True)
class MenuItem:
    item_id: str
    name: str
    price_cents: int
    recipe: dict[str, int]
    available: bool = True


@dataclass(frozen=True)
class OrderLine:
    item_id: str
    quantity: int
    unit_price_cents: int


@dataclass
class Order:
    order_id: str
    table_id: str | None
    lines: tuple[OrderLine, ...]
    total_cents: int
    created_at: float
    status: OrderStatus = OrderStatus.PLACED


class RestaurantService:
    _ALLOWED_NEXT: dict[OrderStatus, set[OrderStatus]] = {
        OrderStatus.PLACED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
        OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
        OrderStatus.READY: {OrderStatus.SERVED},
        OrderStatus.SERVED: {OrderStatus.PAID},
        OrderStatus.PAID: set(),
        OrderStatus.CANCELLED: set(),
    }

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._inv_lock = threading.Lock()
        self._order_lock = threading.Lock()
        self._menu: dict[str, MenuItem] = {}
        self._ingredients: dict[str, int] = {}
        self._orders: dict[str, Order] = {}

    def place_order(self, table_id: str | None, items: dict[str, int]) -> Order:
        if not items or any(qty <= 0 for qty in items.values()):
            raise ValueError("Invalid order quantities")
        with self._inv_lock:
            needed: dict[str, int] = {}
            lines: list[OrderLine] = []
            for item_id, qty in items.items():
                mi = self._menu.get(item_id)
                if mi is None or not mi.available:
                    raise ValueError(f"Item unavailable: {item_id}")
                lines.append(OrderLine(item_id, qty, mi.price_cents))
                for ing, per_unit in mi.recipe.items():
                    needed[ing] = needed.get(ing, 0) + per_unit * qty
            for ing, req in needed.items():
                if self._ingredients.get(ing, 0) < req:
                    raise ValueError(f"Insufficient ingredient: {ing}")
            for ing, req in needed.items():
                self._ingredients[ing] -= req
        total = sum(line.quantity * line.unit_price_cents for line in lines)
        order = Order(str(uuid.uuid4()), table_id, tuple(lines), total, self._clock())
        with self._order_lock:
            self._orders[order.order_id] = order
        return order

    def pay_order(self, order_id: str, method: PaymentMethod, tendered_cents: int) -> int:
        with self._order_lock:
            order = self._orders.get(order_id)
            if order is None or order.status != OrderStatus.SERVED:
                raise ValueError("Order not ready for payment")
            if tendered_cents < order.total_cents:
                raise ValueError("Insufficient payment")
            order.status = OrderStatus.PAID
            return tendered_cents - order.total_cents if method == PaymentMethod.CASH else 0
```

### Must-Pass Verification & Edge-Case Tests

- **All-or-nothing multi-ingredient deduction:** Order requests steak (in stock) and salmon (short by 1 unit) -> fails and leaves steak ingredient count completely untouched.
- **Price snapshot immutability:** Place order for a `$15.00` burger, update burger menu price to `$18.00`, then pay order -> bill remains `$15.00`.
- **Half-open reservation boundary:** Table 1 reserved `[18:00, 19:30)`; booking `[19:00, 20:30)` fails, while booking `[19:30, 21:00)` succeeds; party size > table capacity fails.
- **Payment retry & double-pay guard:** Paying with insufficient cash fails and keeps order `SERVED` so a retry with sufficient cash succeeds and returns exact change; a second payment raises `ValueError`.
- **Concurrent last-unit race:** 10 threads simultaneously order the last 2 units of salmon -> at most 2 succeed and inventory never drops below `0`.
