# Online Shopping System (E-Commerce Store) - Interviewer Spec

- **Source:** lld/systems/todo_ecommerce_store.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Product catalog organized by categories, with product details (ID, name, description, category, price, available stock quantity) and search/filter by name, category, and price range.
  - User profiles, per-user shopping cart (add/update quantity/remove/view items), and checkout turning a cart into an order.
  - Inventory management: atomic stock validation and deduction at checkout, stock replenishment, and restocking on order cancellation.
  - Order lifecycle and tracking (`PENDING`, `CONFIRMED`, `SHIPPED`, `DELIVERED`, `CANCELED`) plus per-user order history.
  - Pluggable payment interface supporting multiple payment methods (e.g., credit card, digital wallet, cash-on-delivery/stubbed methods).
  - Thread-safe concurrent checkouts competing for limited stock of the same product(s).
- **Out of scope:**
  - Real payment gateways, card tokenization, tax engines, shipping carrier APIs, and warehouse routing.
  - Promo codes/coupons, flash-sale queues, product reviews/ratings, recommendations, and third-party seller onboarding.
  - User authentication/OAuth, frontend UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design an online shopping system like Amazon that allows users to browse and search products across multiple categories, manage a shopping cart, and place orders. Users can manage their profiles, view order history, and track order status. The system must manage product inventory and availability, support multiple payment methods, handle concurrent user requests consistently, and remain scalable and extensible.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Product:** Unique product ID (SKU), name, description, category (e.g., `ELECTRONICS`, `BOOKS`, `HOME`), unit price (integer cents), and available integer stock count (`>= 0`).
  - **User & Cart:** Each user has a unique user ID, name, email, shipping address, and one active shopping cart containing `(product_id, quantity)` line items.
  - **Order & Order Item:** An order has a unique order ID, user ID, frozen line items (product ID, product name snapshot, unit price at purchase time, quantity), total amount, payment method used, status (`CONFIRMED`, `SHIPPED`, `DELIVERED`, `CANCELED`), and timestamps.
  - **Payment methods:** Behind a mockable payment interface supporting at least two methods (e.g., credit card, wallet/bank transfer) that return success or failure synchronously.
- **Core Business Rules & Limits**
  - **Cart vs. inventory reservation:** Adding an item to a cart does NOT reserve or lock inventory; stock is validated and deducted atomically at checkout time (a user may still see a soft check when adding to cart, but final stock ownership happens at checkout).
  - **All-or-nothing checkout:** If a cart contains 3 products and 1 has insufficient stock at checkout, the entire checkout fails, no stock is deducted for any item, and the user is not charged.
  - **Price snapshot:** Once an order is placed, subsequent catalog price edits do not change the recorded unit prices or total on existing orders.
  - **Payment failure rollback:** If inventory is reserved/deducted and payment fails, every deducted item's stock must be restored atomically and the cart remains intact so the user can retry.
  - **Cart clearing:** On successful checkout, clear the user's cart automatically.
  - **Order status transitions and cancellation:** Valid progression is `CONFIRMED -> SHIPPED -> DELIVERED`. Users can cancel an order only while it is `CONFIRMED` (before `SHIPPED`); canceling restores all item quantities to inventory and triggers a refund via the payment interface.
- **Exact Boundaries & Edge Cases**
  - **Last-item race:** If Product X has stock `1` and two users check out concurrently for `1` unit of Product X, exactly one order succeeds (stock becomes `0`) and the other fails cleanly with out-of-stock without charging.
  - **Multi-item deadlock case:** If User A checks out `{Product 1, Product 2}` while User B simultaneously checks out `{Product 2, Product 1}`, neither deadlocks and stock counts remain exact.
  - **Zero or negative quantities/prices:** `add_to_cart` rejects `quantity <= 0`; `update_quantity` with `quantity == 0` removes the item and rejects `< 0`; setting negative stock or creating products with `price <= 0` fails cleanly.
  - **Empty cart checkout:** Attempting to place an order with an empty cart is rejected immediately.
  - **Duplicate cancellation:** Canceling an already-canceled order fails cleanly without restocking inventory a second time or double-refunding.
  - **Search matching:** Case-insensitive substring match on product name/description, exact category filter, inclusive `[min_price, max_price]` range, and optional `in_stock_only` flag; empty match returns an empty collection.
- **API, Return Values & Error Contracts**
  - **Cart operations:** `add_to_cart`, `update_quantity`, `remove_from_cart`, `get_cart` returning a read-only cart summary with current live prices and subtotal.
  - **Checkout:** `place_order(user_id, payment_method, ...)` returns the confirmed `Order` receipt (ID, line items, total, status) or raises a clear domain error (empty cart, insufficient stock with offending product ID, payment failure, unknown user/product).
  - **Order tracking & history:** `get_order(order_id)` and `get_order_history(user_id)` return immutable/copy views sorted by recency; `update_order_status` enforces valid transitions only.
  - **Monetary precision:** Use integer cents for all prices and totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock for deterministic order timestamps.
  - **Concurrency:** Single-process multithreaded; concurrent checkouts, cancellations, and admin stock updates must never allow negative inventory, lost stock updates, or deadlocks.
- **Scale & Non-Functional Targets**
  - **Target scale:** Tens of thousands of products, thousands of concurrent users, hundreds of thousands of orders in memory.
  - **Latency expectations:** Inventory check/deduction per checkout should touch only the products in the cart (not scan the full catalog), and unrelated product checkouts should not block each other unnecessarily.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Inventory locking granularity:** If asked whether to lock the whole inventory service or lock per product, reflect back: "What throughput vs. deadlock tradeoffs do you see if User A buys `{P1, P2}` while User B buys `{P2, P1}`?"
- **Payment inside vs. outside inventory locks:** If asked whether to hold product locks while calling the external payment processor, ask what happens to other shoppers buying the same popular product if a payment call takes 2 seconds.
- **Order status transition enforcement:** If asked whether to validate transitions in a central method or separate status objects, ask what keeps the lifecycle clear and hard to violate for 4-5 states.
- **Cart price sync:** If asked whether the cart should store product prices at add-time or read live catalog prices at view/checkout time, ask what happens when a product price changes while sitting in a user's cart.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Promo codes and percentage/fixed discounts with usage caps):** Marketing adds single-use or globally-capped coupon codes (e.g., `SAVE20`: 20% off orders over $50, max 100 redemptions total, max 1 per user). How do you enforce redemption caps atomically under concurrency and handle refunds if the order is canceled?
- **Wrench 2 (Partial-stock backorder or split shipment):** A user buys 2 units of Product A and 1 unit of Product B, where Product A ships from Warehouse East and Product B ships from Warehouse West (each warehouse tracks separate stock). How does your inventory and order status model evolve?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens when User 1 checks out `[Product A, Product B]` at the same moment User 2 checks out `[Product B, Product A]` if each product has its own lock.
- **Level 2 (Constraint or property reminder):** Multi-item checkout must validate and reserve all items atomically without deadlocking, and if payment fails after reservation, every reserved item must be cleanly restored.
- **Level 3 (Conceptual pivot):** Sort the distinct product IDs in the cart before acquiring per-product locks (or use an atomic reserve/release step on inventory), verify all quantities before deducting any, release locks before slow payment calls, and restore stock in a compensating step if payment fails.
- **Level 4 (Direct rescue):** Give each product a lock; at checkout, snapshot the cart sorted by `product_id`, acquire locks in sorted order, verify `stock >= qty` for every item, subtract stock for all items, release locks, call the payment processor, and on payment failure re-acquire in sorted order to add the stock back before surfacing the error.

## Optimal Clarifying Questions (Candidate Checklist)

- **Cart reservation timing:** "Does adding an item to the cart hold inventory, or is stock validated and deducted atomically only at checkout?" -> Default: validated and deducted atomically at checkout (all-or-nothing across all cart items).
- **Price snapshot vs. live catalog updates:** "Should cart views show current live catalog prices while placed orders freeze the unit prices paid at checkout?" -> Default: yes, live prices in cart, frozen price snapshots on `OrderItem`.
- **Payment failure rollback and cart preservation:** "If inventory is reserved and payment fails, should stock be restored and the user's cart kept intact for retry?" -> Default: yes, restore all reserved stock and keep the cart untouched until payment succeeds.
- **Order lifecycle and cancellation cutoff:** "What are the valid order status transitions, and until which state can a customer cancel for a refund and restock?" -> Default: `CONFIRMED -> SHIPPED -> DELIVERED`; cancellation allowed only in `CONFIRMED`.
- **Multi-item concurrency and deadlock risk:** "Can two users simultaneously check out overlapping carts like `{P1, P2}` and `{P2, P1}` without deadlocking or overselling?" -> Default: yes, sorted per-product lock acquisition with payment outside the locks.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `OrderStatus(Enum)`: `CONFIRMED`, `SHIPPED`, `DELIVERED`, `CANCELED`; `ProductCategory(Enum)`: `ELECTRONICS`, `BOOKS`, `HOME`, `APPAREL`.
  - `Product`: `product_id: str`, `name: str`, `description: str`, `category: ProductCategory`, `price_cents: int`, `stock: int`, `lock: Lock`.
  - `User`: `user_id: str`, `name: str`, `email: str`, `shipping_address: str`, `cart: dict[str, int]` (product_id -> qty), `order_ids: list[str]`, `lock: Lock`.
  - `OrderItem` (frozen dataclass): `product_id: str`, `name_snapshot: str`, `unit_price_cents: int`, `quantity: int`.
  - `Order`: `order_id: str`, `user_id: str`, `items: tuple[OrderItem, ...]` (`1 -> *` composition), `total_cents: int`, `payment_method: str`, `status: OrderStatus`, `created_at: datetime`, `lock: Lock`.
  - `PaymentProcessor(Protocol)`: `charge(user_id, method, amount_cents) -> bool`, `refund(user_id, method, amount_cents) -> bool`.
  - `EcommerceStore`: owns `products: dict[str, Product]` (`1 -> *`), `users: dict[str, User]` (`1 -> *`), `orders: dict[str, Order]` (`1 -> *`), references `payment: PaymentProcessor`, `clock: Callable[[], datetime]`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/onlineshoppingservice/`) explodes into 22 Java-style files with a global `Singleton` `OnlineShoppingSystem`, speculative `ProductDecorator`/`GiftWrapDecorator`, 5 `OrderState` subclasses, `OrderObserver`/`Subject` inheritance, separate `OrderService`/`InventoryService`/`PaymentService`/`SearchService` wrappers, and redundant `Payment` + `PaymentStrategy` interfaces.
  - For a 45-minute Python interview, drop the Singleton, decorators, state classes, observer hierarchy, and pass-through services. One `EcommerceStore` coordinating `Product`, `User`, `Order`, a 1-table status transition map, and an injectable `PaymentProcessor` delivers all real engineering signal cleanly.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `products: dict[str, Product]`, `users: dict[str, User]`, `orders: dict[str, Order]`, `user.cart: dict[str, int]`, and `ALLOWED_TRANSITIONS = {CONFIRMED: {SHIPPED, CANCELED}, SHIPPED: {DELIVERED}}`.
  - Key invariants: every `product.stock >= 0`; multi-item checkout is all-or-nothing; `order.items` unit prices never change after placement; canceling a `CONFIRMED` order restocks once and transitions to `CANCELED` (preventing double-restock/double-refund).
  - Concurrency boundary: per-product locks acquired in sorted `product_id` order inside `ExitStack` during atomic stock reservation and compensating restock; payment executes outside product locks so slow gateways never stall other shoppers.
  - Complexity: `place_order` O(K log K) for K distinct cart items (dominated by sorting `product_id`s); `cancel_order` O(K log K); `add_to_cart` O(1); `search_products` O(P).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

class OrderStatus(Enum):
    CONFIRMED = "confirmed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELED = "canceled"

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.CONFIRMED: {OrderStatus.SHIPPED, OrderStatus.CANCELED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
}

@dataclass
class Product:
    product_id: str
    name: str
    category: str
    price_cents: int
    stock: int
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass(frozen=True)
class OrderItem:
    product_id: str
    name_snapshot: str
    unit_price_cents: int
    quantity: int

@dataclass
class Order:
    order_id: str
    user_id: str
    items: tuple[OrderItem, ...]
    total_cents: int
    payment_method: str
    created_at: datetime
    status: OrderStatus = OrderStatus.CONFIRMED
    lock: Lock = field(default_factory=Lock, repr=False)

class PaymentProcessor(Protocol):
    def charge(self, user_id: str, method: str, amount_cents: int) -> bool: ...
    def refund(self, user_id: str, method: str, amount_cents: int) -> bool: ...

class EcommerceStore:
    def __init__(self, payment: PaymentProcessor, clock: Callable[[], datetime]) -> None:
        self._payment = payment
        self._clock = clock
        self._products: dict[str, Product] = {}
        self._carts: dict[str, dict[str, int]] = {}
        self._orders: dict[str, Order] = {}
        self._seq = 0

    def place_order(self, user_id: str, payment_method: str) -> Order:
        cart = self._carts.get(user_id)
        if not cart:
            raise ValueError("Cart is empty")
        ordered_ids = sorted(cart.keys())
        snapshot_items: list[OrderItem] = []
        with ExitStack() as stack:
            for pid in ordered_ids:
                stack.enter_context(self._products[pid].lock)
            for pid in ordered_ids:
                p = self._products[pid]
                qty = cart[pid]
                if p.stock < qty:
                    raise ValueError(f"Insufficient stock for {pid}")
            for pid in ordered_ids:
                p = self._products[pid]
                qty = cart[pid]
                p.stock -= qty
                snapshot_items.append(OrderItem(pid, p.name, p.price_cents, qty))
        total = sum(i.unit_price_cents * i.quantity for i in snapshot_items)
        if not self._payment.charge(user_id, payment_method, total):
            self._restock(snapshot_items)
            raise RuntimeError("Payment failed")
        self._seq += 1
        order = Order(f"ORD-{self._seq}", user_id, tuple(snapshot_items), total, payment_method, self._clock())
        self._orders[order.order_id] = order
        cart.clear()
        return order

    def cancel_order(self, order_id: str) -> Order:
        order = self._orders[order_id]
        with order.lock:
            if OrderStatus.CANCELED not in ALLOWED_TRANSITIONS.get(order.status, set()):
                raise ValueError(f"Cannot cancel order in {order.status.value} state")
            order.status = OrderStatus.CANCELED
        self._restock(order.items)
        self._payment.refund(order.user_id, order.payment_method, order.total_cents)
        return order

    def _restock(self, items: tuple[OrderItem, ...] | list[OrderItem]) -> None:
        with ExitStack() as stack:
            for item in sorted(items, key=lambda i: i.product_id):
                stack.enter_context(self._products[item.product_id].lock)
            for item in items:
                self._products[item.product_id].stock += item.quantity
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Last-item race:** Product X has `stock = 1`; 8 users check out concurrently for 1 unit of X; assert exactly 1 order succeeds, `stock == 0`, and 7 fail without charging.
  - **Multi-item AB-BA deadlock check:** User A checks out `{P1, P2}` while User B checks out `{P2, P1}` across 50 concurrent iterations; assert zero deadlocks and exact final stock counts.
  - **Payment failure rollback & cart retention:** Mock `PaymentProcessor.charge` to return `False`; assert all deducted products revert to original stock and the user's cart still holds its items.
  - **Price snapshot immutability:** Place an order when `P1` costs `$20`, update catalog price to `$30`, and assert the placed order's `unit_price_cents` and `total_cents` remain `$20`.
  - **Order lifecycle & duplicate cancel:** Cancel a `CONFIRMED` order (restocks and refunds once); repeat cancel (fails); transition another order to `SHIPPED` then attempt cancel (rejected).
