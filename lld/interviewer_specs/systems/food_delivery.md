# Online Food Delivery Service (Swiggy / DoorDash) - Interviewer Spec

- **Source:** lld/systems/todo_food_delivery.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Managing restaurants, their menus (items, prices, availability flags), customers, and delivery agents (availability status and location coordinates/zone).
  - Browsing/searching restaurants and menus, placing orders from a single restaurant, and tracking order status through its full lifecycle (`PLACED`, `CONFIRMED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELED`).
  - Delivery agent matching/assignment (or agent accepting an available order) and delivery fulfillment updates.
  - Pluggable payment interface supporting multiple payment methods and a mockable notification interface notifying customers, restaurants, and delivery agents on key transitions.
  - Thread-safe concurrent order placement, menu updates, and delivery agent assignment without double-assigning an agent or an order.
- **Out of scope:**
  - Real-time GPS turn-by-turn routing, map tile APIs, and ML-based ETA prediction.
  - Real payment gateways, SMS/push infrastructure, promo codes, tips, ratings/reviews, and split-restaurant multi-cart orders.
  - Batched multi-order delivery per agent in v1 (strong mid-round wrench).
  - User authentication, frontend UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design an online food delivery service like Swiggy where customers can browse restaurants, view menus, and place orders, restaurants can manage menus, prices, and item availability, and delivery agents can accept and fulfill orders. The system must track order status updates, support multiple payment methods, deliver real-time notifications to customers, restaurants, and delivery agents, and stay consistent and scalable under concurrent orders.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Restaurant & Menu Item:** Restaurant has a unique ID, name, location (e.g., `(x, y)` coordinates or zone string), open/closed flag, and menu items. Each menu item has a unique item ID, name, price (integer cents), and `is_available` boolean (menu items are made-to-order rather than finite inventory counts unless asked).
  - **Customer:** Unique customer ID, name, delivery address/coordinates, and contact info.
  - **Delivery Agent:** Unique agent ID, name, current location `(x, y)`, and status (`AVAILABLE`, `BUSY`, `OFFLINE`).
  - **Order:** Unique order ID, customer ID, restaurant ID, frozen ordered items (item ID, name snapshot, unit price at order time, quantity), total price, assigned agent ID (initially `None`), payment method/status, and order status.
- **Core Business Rules & Limits**
  - **Single-restaurant orders:** Every order contains one or more available items from exactly one open restaurant.
  - **Payment at checkout:** Payment is processed through a mockable payment interface supporting multiple methods (e.g., card, wallet, cash on delivery); if online payment fails, the order is not placed.
  - **Order lifecycle:** Valid progression is `PLACED -> CONFIRMED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`. Cancellation is allowed only while the order is `PLACED` or `CONFIRMED` (not after `PREPARING` or pickup), triggering a refund if prepaid and freeing any assigned agent.
  - **Delivery agent assignment:** One delivery agent handles at most one active order at a time in v1. The system supports auto-assigning the nearest `AVAILABLE` agent (by Euclidean distance to the restaurant) when an order is confirmed, as well as an `AVAILABLE` agent explicitly accepting an unassigned order; both enforce atomic single-assignment.
  - **Menu updates vs. active orders:** Updating a menu item's price or marking it unavailable affects only future orders; already-placed orders keep their snapshotted items and prices.
  - **Notifications:** Emit notifications via a mockable notifier interface on key events: order placed (to restaurant + customer), confirmed/preparing (to customer), agent assigned/picked up (to customer + restaurant + agent), delivered/canceled (to relevant parties).
- **Exact Boundaries & Edge Cases**
  - **Two agents accepting the same order:** If two `AVAILABLE` agents concurrently attempt to accept Order #42, exactly one succeeds (agent becomes `BUSY`, order gets that agent ID) and the other fails cleanly and remains `AVAILABLE`.
  - **One agent accepting two orders simultaneously:** An agent can win at most one order; the second attempt fails cleanly so the agent is never double-booked.
  - **Unavailable item or closed restaurant:** If any item in the order is unavailable, belongs to a different restaurant, or has quantity `<= 0`, or the restaurant is closed, reject the entire order without charging.
  - **No available delivery agents:** If no agent is currently `AVAILABLE` when assignment runs, the order remains confirmed/awaiting assignment (does not fail or cancel) and can be assigned once an agent becomes free.
  - **Illegal status transitions:** Jumping backward (e.g., `DELIVERED -> CANCELED`) or skipping required steps (e.g., marking `DELIVERED` before an agent is assigned and picked up) must fail cleanly.
  - **Notification failures:** If a notification subscriber throws an error, order state and agent state must remain consistent and uncorrupted.
- **API, Return Values & Error Contracts**
  - **Browse & search:** Search restaurants by name/cuisine/open status and view a restaurant's live menu (read-only view).
  - **Order placement & lifecycle:** `place_order` returns the created order receipt; restaurant methods (`confirm_order`, `mark_preparing`, `update_menu_item`) and agent methods (`accept_order` / `assign_agent`, `mark_picked_up`, `mark_delivered`, `set_availability`) return updated status or raise clear domain errors.
  - **Monetary precision:** Use integer cents for all menu prices and order totals.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock for deterministic order timestamps and transition history.
  - **Concurrency:** Single-process multithreaded; concurrent order placements, cancellations, restaurant menu edits, and agent acceptances must never double-assign an agent, assign two agents to one order, or leave an order stuck with a freed agent.
- **Scale & Non-Functional Targets**
  - **Target scale:** Thousands of restaurants, tens of thousands of customers and delivery agents, and bursts of concurrent orders during lunch/dinner peaks.
  - **Latency expectations:** Placing an order and updating order status should be O(items_in_order); agent matching should avoid locking the entire platform across unrelated orders.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Push auto-dispatch vs. pull agent acceptance:** If asked whether the system should automatically assign the nearest available agent or let agents claim open orders, reflect back: "What concurrency and UX tradeoffs do you see between auto-assignment and agent pull, and how would you model agent acceptance cleanly?"
- **Lock ordering between Order and Agent:** If asked how to synchronize `accept_order(agent_id, order_id)` with `cancel_order(order_id)`, ask what deadlock or race happens if one method locks order-then-agent and another locks agent-then-order.
- **Status transition design:** If asked whether to enforce lifecycle transitions via a transition table/enum checks or separate state classes, ask which fits this 6-state lifecycle cleanly without over-engineering.
- **Notification delivery:** If asked whether to trigger notifications inside or outside state locks, ask what happens to throughput and failure isolation if a notification handler is slow.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Agent rejects or cancels after assignment):** A delivery agent accepts an order, then cancels before picking up the food due to a flat tire. The agent goes `OFFLINE` and the order must cleanly re-enter the unassigned pool and notify the customer without duplicating charges or losing order state.
- **Wrench 2 (Batched deliveries - up to 2 orders per agent):** During peak dinner hours, a single delivery agent can now carry up to 2 active orders simultaneously from the same restaurant (or nearby restaurants within 1 km). What breaks in your `AVAILABLE`/`BUSY` agent status model and delivery completion flow?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens if Agent 1 tries to accept Order A at the exact same moment the customer cancels Order A, or Agent 1 and Agent 2 both try to accept Order A.
- **Level 2 (Constraint or property reminder):** Assigning a delivery agent couples two independent entities (`Order` and `DeliveryAgent`) whose states (`order.agent_id` and `agent.status`) must always stay in sync atomically.
- **Level 3 (Conceptual pivot):** Enforce a strict lock hierarchy (for example, always lock `Order` before `DeliveryAgent`, never the reverse), validate both entities' current states inside the combined critical section before mutating either, and dispatch notifications only after releasing locks.
- **Level 4 (Direct rescue):** Give each `Order` and `DeliveryAgent` a lock; in `assign_order(order_id, agent_id)`, lock the order first then the agent, verify `order.status in {CONFIRMED, PREPARING}`, `order.agent_id is None`, and `agent.status == AVAILABLE`, update both together, release locks, and fire notifications outside the lock.

## Optimal Clarifying Questions (Candidate Checklist)

- **Single-restaurant orders & menu availability:** "Is each order restricted to items from one open restaurant, and are menu items modeled as available/unavailable flags rather than finite stock counts?" -> Default: single open restaurant per order; boolean `is_available` per menu item; freeze prices on the order.
- **Order lifecycle and cancellation cutoff:** "What exact states does an order pass through, and until which state can a customer cancel for a refund?" -> Default: `PLACED -> CONFIRMED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`; cancel allowed only in `PLACED` or `CONFIRMED`.
- **Agent matching & concurrency:** "Does an agent handle at most one active order at a time, and should assignment support both nearest-agent dispatch and explicit agent pull without double-booking?" -> Default: max 1 active order per agent; atomic single-assignment under consistent lock ordering.
- **No available drivers behavior:** "If zero agents are `AVAILABLE` when an order is confirmed, should the order fail or wait unassigned?" -> Default: stay confirmed/unassigned until an agent becomes available.
- **Payment and notifications:** "Should payment methods and multi-party notifications (customer, restaurant, agent) sit behind injectable interfaces with notifier fault isolation?" -> Default: yes, payment validated before placing order; notifications fire outside state locks inside `try/except`.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `OrderStatus(Enum)`: `PLACED`, `CONFIRMED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELED`; `AgentStatus(Enum)`: `AVAILABLE`, `BUSY`, `OFFLINE`.
  - `Location` (frozen dataclass): `x: float`, `y: float` with `distance_to(other) -> float`.
  - `MenuItem`: `item_id: str`, `name: str`, `price_cents: int`, `is_available: bool = True`.
  - `Restaurant`: `restaurant_id: str`, `name: str`, `location: Location`, `is_open: bool = True`, `menu: dict[str, MenuItem]` (`1 -> *`), `lock: Lock`.
  - `Customer`: `customer_id: str`, `name: str`, `location: Location`.
  - `DeliveryAgent`: `agent_id: str`, `name: str`, `location: Location`, `status: AgentStatus = AVAILABLE`, `current_order_id: str | None = None`, `lock: Lock`.
  - `OrderItem` (frozen dataclass): `item_id: str`, `name_snapshot: str`, `unit_price_cents: int`, `quantity: int`.
  - `Order`: `order_id: str`, `customer_id: str`, `restaurant_id: str`, `items: tuple[OrderItem, ...]`, `total_cents: int`, `payment_method: str`, `status: OrderStatus = PLACED`, `agent_id: str | None = None`, `lock: Lock`.
  - `PaymentGateway(Protocol)` & `Notifier(Protocol)`: injectable billing and notification hooks.
  - `FoodDeliveryService`: owns `restaurants`, `customers`, `agents`, `orders` (`1 -> *`), references `payment`, `notifier`, `clock`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/fooddeliveryservice/`) spreads 16 files with a global `Singleton` `FoodDeliveryService`, couples `Customer`/`Restaurant`/`DeliveryAgent` directly to `OrderObserver` inheritance, adds 3 `RestaurantSearchStrategy` classes for simple list filters, and lacks strict `Order -> DeliveryAgent` lock ordering when `accept_order` races with `cancel_order`.
  - For a 45-minute Python interview, drop the Singleton, search-strategy boilerplate, and entity-as-observer inheritance; use a single transition table, injectable `PaymentGateway` and `Notifier`, and strict `order.lock -> agent.lock` ordering.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `restaurants`, `customers`, `agents`, `orders` dicts keyed by ID; `VALID_TRANSITIONS` dict enforcing legal status edges.
  - Key invariants: `order.agent_id == agent.agent_id` iff `agent.current_order_id == order.order_id and agent.status == BUSY`; canceling an order with an assigned agent frees that agent atomically; `OUT_FOR_DELIVERY` and `DELIVERED` require an assigned agent; menu edits never mutate existing order prices.
  - Concurrency boundary: strict two-tier lock order (`order.lock` before `agent.lock`) across `assign_agent`, `mark_delivered`, and `cancel_order` eliminates AB-BA deadlocks. Notifications always run after releasing locks.
  - Complexity: `place_order` O(I) in ordered items; `accept_order` O(1); `auto_assign_nearest` O(A) over agents; `mark_delivered`/`cancel_order` O(1).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from math import hypot
from threading import Lock
from typing import Protocol

class OrderStatus(Enum):
    PLACED = "placed"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELED = "canceled"

class AgentStatus(Enum):
    AVAILABLE = "available"
    BUSY = "busy"
    OFFLINE = "offline"

@dataclass(frozen=True)
class Location:
    x: float
    y: float
    def distance_to(self, other: Location) -> float:
        return hypot(self.x - other.x, self.y - other.y)

@dataclass
class DeliveryAgent:
    agent_id: str
    location: Location
    status: AgentStatus = AgentStatus.AVAILABLE
    current_order_id: str | None = None
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass
class Order:
    order_id: str
    customer_id: str
    restaurant_id: str
    total_cents: int
    payment_method: str
    status: OrderStatus = OrderStatus.PLACED
    agent_id: str | None = None
    lock: Lock = field(default_factory=Lock, repr=False)

class PaymentGateway(Protocol):
    def charge(self, customer_id: str, method: str, cents: int) -> bool: ...
    def refund(self, customer_id: str, method: str, cents: int) -> bool: ...

class Notifier(Protocol):
    def notify(self, recipient_id: str, message: str) -> None: ...

class FoodDeliveryService:
    def __init__(self, payment: PaymentGateway, notifier: Notifier) -> None:
        self._payment = payment
        self._notifier = notifier
        self._agents: dict[str, DeliveryAgent] = {}
        self._orders: dict[str, Order] = {}

    def assign_agent(self, order_id: str, agent_id: str) -> None:
        order, agent = self._orders[order_id], self._agents[agent_id]
        # Always lock Order before DeliveryAgent to prevent AB-BA deadlocks with cancel_order
        with order.lock:
            with agent.lock:
                if order.status not in (OrderStatus.CONFIRMED, OrderStatus.PREPARING):
                    raise ValueError("Order not assignable in current status")
                if order.agent_id is not None:
                    raise ValueError("Order already has an assigned agent")
                if agent.status != AgentStatus.AVAILABLE:
                    raise ValueError("Agent not available")
                order.agent_id = agent_id
                agent.status = AgentStatus.BUSY
                agent.current_order_id = order_id
        self._safe_notify(order.customer_id, f"Agent {agent_id} assigned to {order_id}")

    def mark_delivered(self, order_id: str, agent_id: str) -> None:
        order, agent = self._orders[order_id], self._agents[agent_id]
        with order.lock:
            with agent.lock:
                if order.status != OrderStatus.OUT_FOR_DELIVERY or order.agent_id != agent_id:
                    raise ValueError("Order cannot be marked delivered")
                order.status = OrderStatus.DELIVERED
                agent.status = AgentStatus.AVAILABLE
                agent.current_order_id = None
        self._safe_notify(order.customer_id, f"Order {order_id} delivered")

    def cancel_order(self, order_id: str) -> None:
        order = self._orders[order_id]
        with order.lock:
            if order.status not in (OrderStatus.PLACED, OrderStatus.CONFIRMED):
                raise ValueError("Order cannot be canceled after preparation starts")
            order.status = OrderStatus.CANCELED
            assigned = order.agent_id
            order.agent_id = None
            if assigned is not None:
                agent = self._agents[assigned]
                with agent.lock:
                    agent.status = AgentStatus.AVAILABLE
                    agent.current_order_id = None
        self._payment.refund(order.customer_id, order.payment_method, order.total_cents)

    def _safe_notify(self, recipient_id: str, msg: str) -> None:
        try:
            self._notifier.notify(recipient_id, msg)
        except Exception:
            pass
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Two-agent race on one order:** Agents A1 and A2 concurrently call `assign_agent(O1, ...)`; assert exactly 1 becomes `BUSY` with `O1` and the other stays `AVAILABLE`.
  - **One-agent race on two orders:** Agent A1 concurrently tries to accept `O1` and `O2`; assert A1 wins at most 1 order and the other remains unassigned.
  - **Concurrent cancel vs. assign deadlock & consistency check:** Run `cancel_order(O1)` and `assign_agent(O1, A1)` concurrently; assert zero deadlocks and never end up with a `CANCELED` order holding a `BUSY` agent.
  - **Menu snapshot & closed-restaurant guard:** Placing an order with an unavailable item or closed restaurant fails without charging; changing menu prices after order placement leaves existing `Order` totals untouched.
  - **Lifecycle enforcement & notifier isolation:** Jumping `CONFIRMED -> DELIVERED` or canceling `PREPARING` fails; a throwing `Notifier` never rolls back delivery state.
