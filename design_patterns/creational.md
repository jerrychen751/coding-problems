# Creational Design Patterns

Creational patterns control how objects are instantiated so application logic stays decoupled from concrete classes, complex assembly order, or repeated expensive setup.

---

## Singleton

### Intent & Problem Solved

Guarantees that a class has at most one instance in a process and provides a global access point to it. Solves accidental duplication of a truly shared resource such as a configuration registry, hardware handle, or connection pool manager.

### When to Use in Interviews

- Process-wide shared infrastructure where creating two instances would corrupt state or waste scarce resources (for example, an in-memory logger sink, a rate-limiter clock/registry, or a hardware controller).
- When the interviewer explicitly asks how you would enforce thread-safe single-instance initialization (discuss module-level instances in Python vs. double-checked locking with `threading.Lock`).

### When NOT to Use (Over-Engineering Trap)

- Do not make core domain services (`ParkingLot`, `ParkingLotManager`, `SplitwiseService`, `ElevatorController`) Singletons by default. Global state makes unit tests bleed into one another and blocks running two independent instances (such as two parking garages).
- Do not port Java's Bill Pugh holder or Enum Singleton tricks into Python. A plain Python module is already initialized once on import, and injecting one shared instance into callers is almost always simpler.

### Idiomatic Python Example

```python
import threading


class ConfigRegistry:
    _instance: "ConfigRegistry | None" = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._values: dict[str, str] = {}

    @classmethod
    def get_instance(cls) -> "ConfigRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def set_value(self, key: str, value: str) -> None:
        self._values[key] = value

    def get_value(self, key: str) -> str | None:
        return self._values.get(key)
```

### Related Patterns & Tradeoffs

- **Facade** and **Flyweight** factories are often held as a single shared instance, though passing that instance via dependency injection is cleaner than global Singleton access.
- **Tradeoff**: Easy global reach vs. hidden dependencies and harder test isolation.

---

## Factory Method

### Intent & Problem Solved

Defines an interface or helper for creating an object while letting subclasses or registered creators decide which concrete class to instantiate. Keeps callers dependent on an abstract contract instead of scattering `if/elif` constructor switches across the codebase.

### When to Use in Interviews

- Notification systems (`Email`, `SMS`, `Push`), payment gateways, document parsers, or vehicle/spot creators where new concrete types are expected during follow-up questions.
- When object construction requires small per-type setup (default headers, credentials, formatters) that callers should not know about.

### When NOT to Use (Over-Engineering Trap)

- Do not build parallel `Creator` class hierarchies (`EmailNotificationCreator`, `SmsNotificationCreator`, `PushNotificationCreator`) when a single dict registry or factory function mapping an enum/string to a class or constructor callable is enough.
- Do not add a factory when there is only one implementation and no hint of future variants.

### Idiomatic Python Example

```python
from typing import Callable, Protocol


class Notification(Protocol):
    def send(self, recipient: str, body: str) -> None: ...


class EmailNotification:
    def send(self, recipient: str, body: str) -> None:
        print(f"Email -> {recipient}: {body}")


class SmsNotification:
    def send(self, recipient: str, body: str) -> None:
        print(f"SMS -> {recipient}: {body}")


class NotificationFactory:
    def __init__(self) -> None:
        self._creators: dict[str, Callable[[], Notification]] = {
            "email": EmailNotification,
            "sms": SmsNotification,
        }

    def register(self, channel: str, creator: Callable[[], Notification]) -> None:
        self._creators[channel] = creator

    def create(self, channel: str) -> Notification:
        return self._creators[channel]()
```

### Related Patterns & Tradeoffs

- **Abstract Factory** generalizes Factory Method from one product to a coordinated family of products.
- **Tradeoff**: Centralizes creation and satisfies Open/Closed for new types, at the cost of one extra indirection layer.

---

## Abstract Factory

### Intent & Problem Solved

Provides an interface for creating families of related or dependent objects without specifying their concrete classes. Prevents callers from accidentally mixing incompatible variants (for example, pairing a dark-mode button with a light-mode checkbox, or a Stripe charge object with a PayPal refund object).

### When to Use in Interviews

- Multi-variant systems where components must match as a consistent suite: cross-platform UI kits (`MacFactory` vs. `WindowsFactory`), multi-cloud storage/queue clients (`AwsFactory` vs. `GcpFactory`), or regional payment/tax/invoice suites (`UsCheckoutFactory` vs. `EuCheckoutFactory`).
- When switching the entire product family should happen in one place at startup or configuration time.

### When NOT to Use (Over-Engineering Trap)

- Do not use Abstract Factory when you only create one product type (use Factory Method or a plain constructor instead).
- Do not introduce it if variants are independent and free to mix; Abstract Factory makes adding a *new product kind* across all existing families tedious because every concrete factory must add a new method.

### Idiomatic Python Example

```python
from typing import Protocol


class Sole(Protocol):
    def describe(self) -> str: ...
class Lace(Protocol):
    def describe(self) -> str: ...
class ShoeFactory(Protocol):
    def create_sole(self) -> Sole: ...
    def create_lace(self) -> Lace: ...

class SportsSole:
    def describe(self) -> str: return "bumpy grip sole"
class SportsLace:
    def describe(self) -> str: return "flat tape lace"
class FormalSole:
    def describe(self) -> str: return "flat leather sole"
class FormalLace:
    def describe(self) -> str: return "waxed round lace"

class SportsShoeFactory:
    def create_sole(self) -> Sole: return SportsSole()
    def create_lace(self) -> Lace: return SportsLace()
class FormalShoeFactory:
    def create_sole(self) -> Sole: return FormalSole()
    def create_lace(self) -> Lace: return FormalLace()
```

### Related Patterns & Tradeoffs

- Often built out of several **Factory Methods** grouped on one factory object; **Builder** instead constructs one complex object step by step.
- **Tradeoff**: Easy to add a new family, hard to add a new product type to every existing family.

---

## Builder

### Intent & Problem Solved

Separates the step-by-step construction of a complex object from its final immutable representation. Replaces telescoping constructors and long positional argument lists when an object has many optional parameters or cross-field validation rules.

### When to Use in Interviews

- Constructing rich value objects with optional fields and validation at build time: `HttpRequest`, SQL/search `Query`, `MealOrder`, `PizzaOrder`, or `ReportConfig`.
- When the finished object should be immutable (`@dataclass(frozen=True)`) while assembly happens incrementally across multiple steps or conditional branches.

### When NOT to Use (Over-Engineering Trap)

- Python already has keyword arguments and default values on `@dataclass`. If a class has 3-6 simple optional fields with no multi-step assembly or cross-field validation, a `@dataclass` with defaults is far cleaner than a separate `Builder` class.
- Do not add a GoF `Director` class unless you genuinely have reusable multi-step build recipes shared across multiple callers.

### Idiomatic Python Example

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class HttpRequest:
    url: str
    method: str
    headers: dict[str, str]
    body: str | None


class HttpRequestBuilder:
    def __init__(self, url: str) -> None:
        self._url, self._method = url, "GET"
        self._headers: dict[str, str] = {}
        self._body: str | None = None

    def set_method(self, method: str) -> "HttpRequestBuilder":
        self._method = method.upper()
        return self
    def add_header(self, key: str, value: str) -> "HttpRequestBuilder":
        self._headers[key] = value
        return self
    def set_body(self, body: str) -> "HttpRequestBuilder":
        self._body = body
        return self
    def build(self) -> HttpRequest:
        if self._method == "GET" and self._body is not None:
            raise ValueError("GET requests cannot carry a body")
        return HttpRequest(self._url, self._method, dict(self._headers), self._body)
```

### Related Patterns & Tradeoffs

- **Abstract Factory** returns a family of objects immediately; **Builder** accumulates state and validates once in `build()`.
- **Tradeoff**: Keeps the final object immutable and readable at call sites, but duplicates field definitions between the product and builder.

---

## Prototype

### Intent & Problem Solved

Creates new objects by cloning an existing configured instance (a prototype) rather than constructing from scratch. Useful when initialization is expensive, depends on runtime configuration, or requires copying an object through an abstract interface without knowing its concrete class.

### When to Use in Interviews

- Game entity spawners (`EnemyRegistry` cloning pre-configured enemy templates with tweaked position/health), document/slide template duplication, or CAD/diagram editors supporting copy-paste of polymorphic shapes.
- When cloning avoids repeating costly I/O, parsing, or nested structure setup.

### When NOT to Use (Over-Engineering Trap)

- Do not write a custom `Prototype` ABC and `clone()` method for simple dataclasses when Python's `dataclasses.replace(obj, ...)` or `copy.deepcopy(obj)` already solves it in one line.
- Watch out for shallow vs. deep copy bugs: cloning objects with mutable nested collections (`list`, `dict`) or live external handles (sockets, locks, file descriptors) requires explicit care.

### Idiomatic Python Example

```python
import copy
from dataclasses import dataclass, field


@dataclass
class Enemy:
    kind: str
    health: int
    speed: float
    loot: list[str] = field(default_factory=list)

    def clone(self) -> "Enemy":
        return copy.deepcopy(self)


class EnemyRegistry:
    def __init__(self) -> None:
        self._prototypes: dict[str, Enemy] = {}

    def register(self, key: str, prototype: Enemy) -> None:
        self._prototypes[key] = prototype

    def spawn(self, key: str) -> Enemy:
        if key not in self._prototypes:
            raise KeyError(f"Unknown enemy prototype: {key}")
        return self._prototypes[key].clone()
```

### Related Patterns & Tradeoffs

- **Factory Method** relies on subclassing or constructors to create instances; **Prototype** relies on cloning registered instances. Often paired with **Memento** or **Composite** when duplicating subtrees.
- **Tradeoff**: Avoids subclassing for preset configurations, but requires clear shallow-vs-deep ownership semantics for every attribute.
