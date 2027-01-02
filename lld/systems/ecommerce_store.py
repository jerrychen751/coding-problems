"""
# Designing an Online Shopping System Like Amazon

## Requirements
1. The online shopping service should allow users to browse products, add them to the shopping cart, and place orders. - DONE
2. The system should support multiple product categories and provide search functionality. - DONE
3. Users should be able to manage their profiles, view order history, and track order status. - DONE
4. The system should handle inventory management and update product availability accordingly. - DONE
5. The system should support multiple payment methods and ensure secure transactions. - DONE
6. The system should handle concurrent user requests and ensure data consistency. - DONE
7. The system should be scalable to handle a large number of products and users. - DONE
"""

"""
Inventory management / product availability, support multiple payment methods, handle concurrent requests.
Start w/ small set of supported: credit card, digital wallet, reject unsupported ones. Not a priority; configuring is reach. - DONE
Single storefront w/ global inventory; allow CRUD for inventory - DONE
Search products by name or desc, filter by category/price range

Assume payment is handled by external service which returns boolean for success value
"""

from collections.abc import Generator, Iterable
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from threading import Lock
from uuid import uuid4
from typing import Any


class OrderStatus(StrEnum):
    CONFIRMED = "confirmed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELED = "canceled"


class ProductCategory(StrEnum):
    ELECTRONICS = "electronics"
    CLOTHING = "clothing"
    BOOKS = "books"


class PaymentNetwork(StrEnum):
    VISA = "visa"
    MASTERCARD = "mastercard"


@dataclass
class Order:
    status: OrderStatus
    items: dict[str, int] # product_id -> qty
    total_price: float
    user_id: str

    id: str = field(default_factory=lambda: str(uuid4()))


@dataclass
class Product:
    name: str
    price: float # price per item
    description: str
    category: ProductCategory

    id: str = field(default_factory=lambda: str(uuid4()))
    _is_deleted: bool = field(default=False, init=False, repr=False, compare=False)


@dataclass
class PaymentCard:
    # May be credit/debit; we don't care for scope of this proj
    network: PaymentNetwork
    number: str
    expiry: str
    cvc: str

    id: str = field(default_factory=lambda: str(uuid4()))


@dataclass
class DigitalWallet:
    provider: str
    account: str

    id: str = field(default_factory=lambda: str(uuid4()))


type PaymentMethod = PaymentCard | DigitalWallet


@dataclass
class Payment:
    amount: float
    card_id: str
    order_id: str

    id: str = field(default_factory=lambda: str(uuid4()))


class User:
    def __init__(self, name: str, email: str, phone: str) -> None:
        self.id = str(uuid4())
        self.name = name
        self.email = email
        self.phone = phone
        self.payment_cards: dict[str, PaymentCard] = {}
        self._is_deleted = False

    def add_payment_card(self, card: PaymentCard) -> None:
        self.payment_cards[card.id] = card

    def remove_payment_card(self, card_id: str) -> None:
        if card_id not in self.payment_cards:
            raise ValueError(f"Payment card not found: {card_id}")
        del self.payment_cards[card_id]

    def check_payment_card(self, card_id: str) -> bool:
        return card_id in self.payment_cards
    
    def update(self, updates: dict[str, Any]) -> None:
        if "id" in updates:
            raise ValueError("Cannot update the 'id' field of a user")
        
        for attr, value in updates.items():
            if not attr.startswith("_") and hasattr(self, attr):
                setattr(self, attr, value)
            else:
                raise ValueError(f"Attempted to update an invalid field of user: {attr}")


@dataclass
class CartItem:
    product: Product
    qty: int


class ShoppingCart:
    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self.items: dict[str, CartItem] = {}

    def add_item(self, product: Product, qty: int) -> None:
        if qty <= 0:
            raise ValueError(f"Quantity must be positive, got {qty}")
        if product.id in self.items:
            self.items[product.id].qty += qty
        else:
            self.items[product.id] = CartItem(product=product, qty=qty)

    def update_item(self, product_id: str, qty: int) -> None:
        if product_id not in self.items:
            raise ValueError(f"Product not in cart: {product_id}")
        if qty < 0:
            raise ValueError(f"Quantity cannot be negative, got {qty}")
        if qty == 0:
            del self.items[product_id]
            return
        self.items[product_id].qty = qty

    def remove_item(self, product_id: str, qty: int | None = None) -> None:
        if product_id not in self.items:
            raise ValueError(f"Product not in cart: {product_id}")
        if qty is None:
            del self.items[product_id]
            return
        if qty <= 0:
            raise ValueError(f"Quantity must be positive, got {qty}")
        if self.items[product_id].qty < qty:
            raise ValueError(
                f"Cannot remove {qty} of {product_id} - only {self.items[product_id].qty} in cart"
            )
        self.items[product_id].qty -= qty
        if self.items[product_id].qty == 0:
            del self.items[product_id]

    def get_items(self) -> dict[str, CartItem]:
        return dict(self.items)

    def get_total(self) -> float:
        return sum((item.product.price * item.qty for item in self.items.values()), 0.0)

    def clear(self) -> None:
        self.items.clear()


@dataclass
class _ProductStock:
    qty: int


class EcommerceSystem:
    def __init__(self) -> None:
        self.payment_processor = PaymentProcessor()

        self.users: dict[str, User] = {}
        self._users_lock = Lock() # top-level lock for user management

        self.product_catalog: dict[str, Product] = {}
        self._product_inventory: dict[str, _ProductStock] = {}
        self._product_catalog_lock = Lock() # top-level lock for catalog management
        self._product_locks: dict[str, Lock] = {} # per-product locks for fine-grained locking

        self.orders: dict[str, Order] = {}
        self._orders_lock = Lock() # top-level lock for order management

        self.user_order_history: dict[str, list[Order]] = {} # list is in sequence for earliest order made to latest/most recent order
        self.user_shopping_cart: dict[str, ShoppingCart] = {} # maps user_id -> ShoppingCart
        self._user_locks: dict[str, Lock] = {} # per-user locks for fine-grained locking; users gain lock upon registration
    
    # User Management and Profile Info
    def create_user(self, user: User) -> None:
        with self._users_lock:
            if user.id in self.users:
                raise ValueError(f"User already exists: {user.id}")
            user._is_deleted = False
            self.users[user.id] = user
            self.user_order_history[user.id] = []
            self.user_shopping_cart[user.id] = ShoppingCart(user.id)
            self._user_locks[user.id] = Lock()

    def update_user(self, user_id: str, updates: dict[str, Any]) -> None:
        with self._locked_user(user_id) as (user, _, _):
            user.update(updates)

    def delete_user(self, user_id: str) -> None:
        with self._users_lock:
            user = self.users.get(user_id)
            if user is None:
                return # idempotent for non-existent users
            user_lock = self._user_locks[user_id]

        with user_lock:
            if user._is_deleted:
                return
            user._is_deleted = True
            with self._users_lock:
                del self.users[user_id]
                del self.user_order_history[user_id]
                del self.user_shopping_cart[user_id]
                del self._user_locks[user_id]

    @contextmanager # code before `yield` runs when entering `with` block, code after `yield` runs when exiting `with` block
    def _locked_user(self, user_id: str) -> Generator[tuple[User, ShoppingCart, list[Order]]]:
        with self._users_lock:
            user = self.users.get(user_id)
            if user is None:
                raise ValueError(f"User not found: {user_id}")
            cart = self.user_shopping_cart[user_id]
            order_history = self.user_order_history[user_id]
            user_lock = self._user_locks[user_id]

        with user_lock:
            if user._is_deleted:
                raise ValueError(f"User not found: {user_id}")
            yield user, cart, order_history # when we call with self._locked_user(), the contextmanager decorator runs up to this statement, provides the values, yet doesn't return from the function until outside of the with block meaning that for the entire duration the granular user lock is held

    @contextmanager
    def _locked_order(self, order_id: str) -> Generator[Order]:
        with self._orders_lock:
            if order_id not in self.orders:
                raise ValueError(f"Order not found: {order_id}")
            order = self.orders[order_id]
            yield order

    def get_order_history(self, user_id: str) -> list[Order]:
        with self._locked_user(user_id) as (_, _, order_history):
            return list(order_history)
    
    def get_order_status(self, user_id: str, order_id: str) -> OrderStatus:
        with self._locked_user(user_id):
            with self._locked_order(order_id) as order:
                if user_id != order.user_id:
                    raise ValueError(f"User {user_id} not permitted to check status of order {order_id}")
                return order.status

    def cancel_order(self, user_id: str, order_id: str) -> None:
        with self._locked_user(user_id):
            with self._locked_order(order_id) as order:
                if user_id != order.user_id:
                    raise ValueError(f"User {user_id} not permitted to cancel order {order_id}")
                order.status = OrderStatus.CANCELED

    def update_order_status(self, order_id: str, status: OrderStatus) -> None:
        # Admin performs this action, so we don't need user_id
        with self._locked_order(order_id) as order:
            order.status = status

    # User Cart Management
    def add_to_cart(self, user_id: str, product_id: str, qty: int) -> None:
        with self._locked_user(user_id) as (_, cart, _):
            if qty <= 0:
                raise ValueError(f"Quantity must be positive, got {qty}")
            existing_qty = cart.items[product_id].qty if product_id in cart.items else 0
            total_requested = existing_qty + qty
            with self._locked_product(product_id) as (product, stock):
                if stock.qty < total_requested:
                    raise ValueError(
                        f"Insufficient items in stock for {product_id} - there are only {stock.qty} left, but {total_requested} were requested"
                    )
            cart.add_item(product, qty)

    def update_cart_item(self, user_id: str, product_id: str, qty: int) -> None:
        with self._locked_user(user_id) as (_, cart, _):
            if qty < 0:
                raise ValueError(f"Quantity cannot be negative, got {qty}")
            if qty > 0:
                with self._locked_product(product_id) as (_, stock):
                    if stock.qty < qty:
                        raise ValueError(
                            f"Insufficient items in stock for {product_id} - there are only {stock.qty} left, but {qty} were requested"
                        )
            cart.update_item(product_id, qty)

    def remove_from_cart(self, user_id: str, product_id: str, qty: int | None = None) -> None:
        with self._locked_user(user_id) as (_, cart, _):
            cart.remove_item(product_id, qty)

    def get_cart(self, user_id: str) -> ShoppingCart:
        with self._locked_user(user_id) as (_, cart, _):
            return cart

    def get_cart_total(self, user_id: str) -> float:
        with self._locked_user(user_id) as (_, cart, _):
            return cart.get_total()

    # Catalog Management
    def add_product(self, product: Product, qty: int = 0) -> None:
        if qty < 0:
            raise ValueError(f"Quantity cannot be negative, got {qty}")
        with self._product_catalog_lock:
            if product.id in self.product_catalog:
                raise ValueError(f"Product already exists: {product.id}")
            product._is_deleted = False
            self.product_catalog[product.id] = product
            self._product_inventory[product.id] = _ProductStock(qty)
            self._product_locks[product.id] = Lock()

    def remove_product(self, product_id: str) -> None:
        with self._product_catalog_lock:
            product = self.product_catalog.get(product_id)
            if product is None:
                raise ValueError(f"Product not found: {product_id}")
            product_lock = self._product_locks[product_id]

        with product_lock:
            if product._is_deleted:
                raise ValueError(f"Product not found: {product_id}")
            product._is_deleted = True
            with self._product_catalog_lock:
                del self.product_catalog[product_id]
                del self._product_inventory[product_id]
                del self._product_locks[product_id]

    @contextmanager
    def _locked_product(self, product_id: str) -> Generator[tuple[Product, _ProductStock]]:
        with self._product_catalog_lock:
            product = self.product_catalog.get(product_id)
            if product is None:
                raise ValueError(f"Product not found: {product_id}")
            stock = self._product_inventory[product_id]
            product_lock = self._product_locks[product_id]

        with product_lock:
            if product._is_deleted:
                raise ValueError(f"Product not found: {product_id}")
            yield product, stock

    @contextmanager
    def _locked_products(
        self, product_ids: Iterable[str]
    ) -> Generator[dict[str, tuple[Product, _ProductStock]]]:
        sorted_ids = sorted(set(product_ids))
        with self._product_catalog_lock:
            entries: list[tuple[str, Product, _ProductStock, Lock]] = []
            for product_id in sorted_ids:
                product = self.product_catalog.get(product_id)
                if product is None:
                    raise ValueError(f"Product not found: {product_id}")
                entries.append(
                    (product_id, product, self._product_inventory[product_id], self._product_locks[product_id])
                )

        # With ExitStack(), we can enter a variable number of locks (multiple locks need to be simultaneously held yet acquired sequentially)
        # If any of the products are deleted, execution leaves the with block which triggers __exit__() methods (releasing locks)
        with ExitStack() as stack:
            locked: dict[str, tuple[Product, _ProductStock]] = {}
            for product_id, product, stock, product_lock in entries:
                stack.enter_context(product_lock)
                if product._is_deleted:
                    raise ValueError(f"Product not found: {product_id}")
                locked[product_id] = (product, stock)
            yield locked

    def update_product(self, product_id: str, updates: dict[str, Any]) -> None:
        # Assume that updated values are valid
        with self._locked_product(product_id) as (product, _):
            for attr in updates:
                if attr == "id" or attr.startswith("_") or not hasattr(product, attr):
                    raise ValueError(f"Attempted to update an invalid field of product: {attr}")
            for attr, value in updates.items():
                setattr(product, attr, value)

    # Inventory Management
    def get_stock(self, product_id: str) -> int:
        with self._locked_product(product_id) as (_, stock):
            return stock.qty

    def restock_product(self, product_id: str, delta: int) -> None:
        if delta <= 0:
            raise ValueError(f"Restock quantity must be positive, got {delta}")
        with self._locked_product(product_id) as (_, stock):
            stock.qty += delta

    def set_stock(self, product_id: str, qty: int) -> None:
        if qty < 0:
            raise ValueError(f"Quantity cannot be negative, got {qty}")
        with self._locked_product(product_id) as (_, stock):
            stock.qty = qty

    def deduct_stock(self, items: dict[str, int]) -> None:
        for qty in items.values():
            if qty <= 0:
                raise ValueError(f"Quantity must be positive, got {qty}")
        with self._locked_products(items.keys()) as locked:
            for product_id, qty in items.items():
                _, stock = locked[product_id]
                if stock.qty < qty:
                    raise ValueError(
                        f"Insufficient items in stock for {product_id} - there are only {stock.qty} left, but {qty} were requested"
                    )
            for product_id, qty in items.items():
                _, stock = locked[product_id]
                stock.qty -= qty

    def restore_stock(self, items: dict[str, int]) -> None:
        for qty in items.values():
            if qty <= 0:
                raise ValueError(f"Quantity must be positive, got {qty}")
        with self._locked_products(items.keys()) as locked:
            for product_id, qty in items.items():
                _, stock = locked[product_id]
                stock.qty += qty
    
    # User Purchases
    def purchase_cart(self, user_id: str, payment_method: PaymentMethod) -> None:
        """Assume that the user buys the entire cart and not some selection."""
        # Guard checks
        with self._locked_user(user_id) as (_, cart, order_history):
            cart_items = cart.get_items()
            if not cart_items:
                raise ValueError("Cannot checkout cart without any items")

            items = {product_id: cart_item.qty for product_id, cart_item in cart_items.items()}

            # 1. Atomically check, price, and reserve stock, then release product locks
            with self._locked_products(items.keys()) as locked:
                for product_id, qty in items.items():
                    product, stock = locked[product_id]
                    if stock.qty < qty:
                        raise ValueError(
                            f"Insufficient items in stock for {product.name} - there are only {stock.qty} left, but {qty} were requested"
                        )
                total_price = sum((locked[product_id][0].price * qty for product_id, qty in items.items()), 0.0)
                for product_id, qty in items.items():
                    _, stock = locked[product_id]
                    stock.qty -= qty

            # 2. Pay outside product locks; restore reserved stock if payment fails or errors
            try:
                payment_ok = self.payment_processor.process_payment(payment_method)
            except Exception:
                self.restore_stock(items)
                raise

            if not payment_ok:
                self.restore_stock(items)
                raise ValueError("Payment failed")

            # 3. Payment succeeded - clear cart and record order
            cart.clear()
            order = Order(OrderStatus.CONFIRMED, items, total_price, user_id)
            order_history.append(order)
            with self._orders_lock:
                self.orders[order.id] = order

    # User Browsing
    def browse_products(
        self,
        query_text: str,
        category: ProductCategory | None = None,
        price_min: float | None = None,
        price_max: float | None = None
    ) -> list[tuple[Product, int]]:
        with self._product_catalog_lock:
            snapshot = [
                (product, self._product_inventory[product_id], self._product_locks[product_id])
                for product_id, product in self.product_catalog.items()
            ]

        query_lower = query_text.lower()
        results: list[tuple[Product, int]] = []
        for product, stock, product_lock in snapshot:
            with product_lock:
                if product._is_deleted:
                    continue
                if query_lower not in product.name.lower() and query_lower not in product.description.lower():
                    continue
                if category is not None and product.category != category:
                    continue
                if price_min is not None and product.price < price_min:
                    continue
                if price_max is not None and product.price > price_max:
                    continue
                results.append((product, stock.qty))
        return results


class PaymentProcessor:
    def process_payment(self, payment_method: PaymentMethod) -> bool:
        return True


"""
Learnings:
    - Fine-grained locking per-item for improved scalability and reduced contention when allowing concurrent access.
    - Use @contextmanager to write helper functions which yield items under lock
    - Use ExitStack to manage entering/exiting multiple locks safely.

Improve Upon:
    - General Approach:
        - Improve the clarifying questions to cut down on scope.
        - Discuss tradeoffs of simple implementation vs. more complex code but more scalable in long term. Pick something feasible.
    - OOP Principles:
        - Dependency injection for components like payment processors.
        - Encapsulation issue with `setattr`. For a list of settings use an allowlist instead to control which we can accept.
    - Correctness:
        - Use explicit dictionary of allowed state transitions for managing order status.
        - Once an order is placed the product should be frozen into a snapshot instead of referencing the live product object. The one in the cart can be the live object.
"""