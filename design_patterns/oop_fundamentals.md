# Python OOP Fundamentals for LLD Interviews

Distilled object-oriented programming concepts tailored to idiomatic, typed Python (3.10+) for 45-minute Low-Level Design interviews.

---

## Classes and Objects

A **class** defines a data schema and the operations that maintain its invariants; an **object** is a concrete instance of that class.

- Prefer `@dataclass` for data-heavy domain entities (`Spot`, `Ticket`, `Order`, `User`) to eliminate repetitive `__init__`, `__repr__`, and `__eq__` boilerplate.
- Use `@dataclass(frozen=True)` for immutable value objects (keys, events, money amounts, snapshots) so they are hashable and safe to share.
- Never share a mutable default (`list`, `dict`, `set`) as a class attribute or default argument; use `field(default_factory=list)`.
- Distinguish **class attributes** (shared constants across all instances) from **instance attributes** (per-object state).

```python
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Money:
    cents: int
    currency: str = "USD"


@dataclass
class Order:
    order_id: str
    items: list[str] = field(default_factory=list)
    total: Money = field(default_factory=lambda: Money(0))
```

---

## Encapsulation

Encapsulation bundles state with the methods that validate and mutate it, hiding internal representation so invariants cannot be broken from outside.

- **Python naming conventions** (Python relies on convention, not compiler-enforced `private`):
  - `attr`: public API.
  - `_attr`: internal implementation detail (do not access from outside the class).
  - `__attr`: name-mangled to `_ClassName__attr` to prevent accidental collisions in subclasses (rarely needed in interviews).
- **Avoid Java-style getters/setters** (`get_balance()` / `set_balance()`) when no validation or invariant exists. Start with a plain attribute or `@property` so you can add validation later without breaking callers.
- **Protect invariants through domain methods**: expose `deposit(amount)` and `withdraw(amount)` instead of letting callers mutate `account.balance -= amount` directly.

```python
class BankAccount:
    def __init__(self, initial_cents: int = 0) -> None:
        if initial_cents < 0:
            raise ValueError("Initial balance cannot be negative")
        self._balance_cents = initial_cents

    @property
    def balance_cents(self) -> int:
        return self._balance_cents

    def withdraw(self, amount_cents: int) -> None:
        if amount_cents <= 0 or amount_cents > self._balance_cents:
            raise ValueError("Invalid withdrawal amount")
        self._balance_cents -= amount_cents
```

---

## Abstraction

Abstraction exposes *what* a component does behind a minimal, stable contract while hiding *how* it works internally.

- Callers should depend on capabilities (`storage.save(key, data)`, `notifier.send(user, msg)`) rather than concrete storage engines, lock mechanics, or HTTP clients.
- Use `abc.ABC` when multiple subclasses share both a contract and common base implementation; use `typing.Protocol` when you only need a behavioral contract.
- Keep public surfaces narrow: every extra public method is a commitment you must maintain and defend during follow-up questions.

---

## Inheritance vs Composition

- **Inheritance ("is-a")**: A subclass extends a parent class and inherits its interface and implementation. Good for genuine taxonomic specialization or sharing a small skeleton (**Template Method**).
- **Composition ("has-a")**: A class holds references to collaborator objects and delegates work to them.
- **Why composition wins in LLD interviews**:
  - Inheritance couples subclasses tightly to parent internals (the fragile base class problem) and locks behavior at class-definition time.
  - Composition lets you swap behaviors at runtime (**Strategy**, **State**), combine orthogonal features without `M x N` subclass explosions (**Bridge**, **Decorator**), and test each piece in isolation.
  - Rule of thumb: keep inheritance hierarchies at most 2 levels deep (`Base -> Concrete`). If you feel tempted to create a 3rd level or mix two axes, switch to composition.

```python
from typing import Protocol


class Engine(Protocol):
    def start(self) -> str: ...


class ElectricEngine:
    def start(self) -> str:
        return "silent electric start"


class Car:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def start(self) -> str:
        return self._engine.start()
```

---

## Polymorphism

Polymorphism lets one call site work across multiple concrete types through a shared interface.

- **Runtime polymorphism (method overriding & duck typing)**: Different classes implement the same method (`spot.can_fit(vehicle)`, `strategy.calculate_cost(order)`), and Python dispatches to the concrete object's method at runtime.
- **No Java/C++ method overloading**: Defining two methods with the same name in a Python class simply overwrites the first. Instead, use:
  - Default and keyword arguments (`def search(self, query: str, limit: int = 20) -> list[str]`),
  - Distinct, explicit method names (`find_by_id`, `find_by_email`), or
  - `functools.singledispatch` when dispatching strictly on the first argument's type.

---

## Interfaces: ABC vs Protocol

Python supports two idiomatic ways to define an interface. Know when to pick each and state your choice clearly in an interview:

- **`abc.ABC` + `@abstractmethod` (nominal subtyping)**:
  - Subclasses must explicitly inherit from the base class (`class StripeGateway(PaymentGateway)`).
  - Enforced at **runtime**: instantiating a subclass that forgot an `@abstractmethod` raises `TypeError` immediately.
  - Best when subclasses share common helper methods, shared fields, or a fixed workflow (**Template Method**), or when you want runtime enforcement of the contract.
- **`typing.Protocol` (structural subtyping / typed duck typing)**:
  - Any class implementing the required methods satisfies the protocol without inheriting from it.
  - Checked statically by type checkers (pyright/mypy); zero runtime inheritance coupling (add `@runtime_checkable` only if you genuinely need `isinstance` checks).
  - Best for pure behavioral contracts (**Strategy**, **Adapter**, **Repository**, **Clock**) and wrapping third-party classes you cannot subclass.

```python
from abc import ABC, abstractmethod
from typing import Protocol


class Clock(Protocol):
    def now_ms(self) -> int: ...


class RetryableJob(ABC):
    def run_with_retry(self, attempts: int) -> None:
        for _ in range(attempts):
            if self.execute():
                return

    @abstractmethod
    def execute(self) -> bool: ...
```

---

## Class Relationships

Interviewers often probe object ownership and lifecycles in class diagrams. Keep the three "non-inheritance" relationships crisp:

- **Association ("uses-a" / "knows-a")**: Two independent objects reference or interact with each other, with no ownership implied. Can be 1-to-1, 1-to-many, or many-to-many (`Teacher` <-> `Student`, `Driver` <-> `Trip`).
- **Aggregation ("has-a", weak ownership)**: A container references child objects, but those children exist independently and survive if the container is destroyed (`University` has `Professor`s; `Playlist` has `Song`s). Usually injected from outside.
- **Composition ("owns-a", strong lifecycle ownership)**: The parent creates and exclusively owns its parts; when the parent is deleted, its parts have no independent meaning (`Order` owns `OrderLineItem`s; `House` owns `Room`s).

```python
from dataclasses import dataclass, field


@dataclass
class Professor:
    name: str


@dataclass
class Department:
    name: str
    # Aggregation: professors exist independently and are passed in.
    professors: list[Professor] = field(default_factory=list)


@dataclass(frozen=True)
class Room:
    label: str


class House:
    def __init__(self, room_labels: list[str]) -> None:
        # Composition: rooms are created by and tied to this house.
        self._rooms = [Room(label) for label in room_labels]
```

---

## SOLID, DRY, KISS, and YAGNI

Use these as practical sanity checks during a 45-minute LLD round, not dogma:

- **S - Single Responsibility Principle (SRP)**: Give each class one clear job (for example, keep `ParkingLot` focused on spot allocation, `FeeCalculator` on pricing, and `Ticket` on session data). Do not split a cohesive 40-line class into 6 micro-classes just to chase SRP.
- **O - Open/Closed Principle (OCP)**: Make the *expected axes of change* extensible without rewriting core logic (swap a new `PricingStrategy` or register a new `Notification` channel). Do not abstract axes the prompt never hinted would change.
- **L - Liskov Substitution Principle (LSP)**: Every subclass must honor the parent's contract without surprising callers (never make `Square` break `Rectangle.set_width()`, and never override a parent method to raise `NotImplementedError` unless the base contract explicitly allows it).
- **I - Interface Segregation Principle (ISP)**: Keep protocols small and focused (1-3 methods). Prefer separate `Readable` and `Writable` protocols over one bloated 12-method interface.
- **D - Dependency Inversion Principle (DIP)**: High-level services (`BookingService`) should accept abstractions (`PaymentProcessor`, `Clock`) via constructor injection rather than hardcoding concrete dependencies (`StripeClient()`, `time.time()`). Makes testing effortless.
- **DRY (Don't Repeat Yourself)**: Deduplicate core business rules and invariants so a rule change happens in one place. Tolerate minor duplication across unrelated modules until a real shared abstraction emerges.
- **KISS (Keep It Simple, Stupid)**: Favor plain dicts, dataclasses, functions, and flat control flow over clever metaprogramming or deep inheritance trees.
- **YAGNI (You Aren't Gonna Need It)**: Implement what the prompt asks for plus clean seams for likely follow-ups. Mention future extensions verbally (sharding, persistence, distributed locks) instead of coding speculative frameworks you were never asked for.
