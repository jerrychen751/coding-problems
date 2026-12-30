# Structural Design Patterns

Structural patterns compose classes and objects into larger structures while keeping interfaces clean, interchangeable, and resilient to change.

---

## Adapter

### Intent & Problem Solved

Translates the interface of an existing or third-party class into the interface that your application expects. Lets incompatible components work together without rewriting legacy code or leaking vendor-specific types into your domain layer.

### When to Use in Interviews

- Integrating third-party SDKs (Stripe, PayPal, Twilio, legacy payment gateways) behind your own clean `PaymentProcessor` or `NotificationSender` contract.
- Wrapping an external library or legacy API whose method names, units (cents vs. dollars), or exception types differ from your domain model.

### When NOT to Use (Over-Engineering Trap)

- Do not wrap code you own and can cleanly refactor directly; an adapter over your own fresh class is just extra indirection.
- Do not stack adapters on top of adapters. If your interface mismatches multiple providers, fix the abstraction boundary once instead of chaining wrappers.

### Idiomatic Python Example

```python
from typing import Protocol


class PaymentProcessor(Protocol):
    def charge(self, amount_cents: int, currency: str) -> str: ...


class LegacyGateway:
    def execute_transaction(self, dollars: float, currency_code: str) -> int:
        return 9001


class LegacyGatewayAdapter:
    def __init__(self, gateway: LegacyGateway) -> None:
        self._gateway = gateway

    def charge(self, amount_cents: int, currency: str) -> str:
        tx_id = self._gateway.execute_transaction(amount_cents / 100.0, currency.upper())
        return f"legacy-{tx_id}"


class CheckoutService:
    def __init__(self, processor: PaymentProcessor) -> None:
        self._processor = processor

    def pay(self, amount_cents: int, currency: str = "USD") -> str:
        return self._processor.charge(amount_cents, currency)
```

### Related Patterns & Tradeoffs

- **Adapter** changes an interface to match a target; **Decorator** keeps the same interface and adds behavior; **Proxy** keeps the same interface and controls access; **Facade** simplifies a whole subsystem.
- **Tradeoff**: Keeps vendor churn isolated in one thin wrapper, at the cost of translating models and errors at the boundary.

---

## Bridge

### Intent & Problem Solved

Decouples an abstraction from its implementation by replacing an `M x N` inheritance explosion with composition across two independent hierarchies. Lets both dimensions (for example, `Shape` x `Renderer` or `NotificationType` x `DeliveryChannel`) evolve independently.

### When to Use in Interviews

- Systems with two orthogonal axes of variation: `UrgentAlert` / `DigestAlert` sent over `Email` / `SMS` / `Slack`, `Shape` rendered via `VectorRenderer` / `RasterRenderer`, or `RemoteControl` operating `TV` / `Radio` devices.
- Whenever you notice class names becoming Cartesian products (`VectorCircle`, `RasterCircle`, `VectorRectangle`, `RasterRectangle`).

### When NOT to Use (Over-Engineering Trap)

- Do not introduce Bridge when there is only one implementation or one axis of change; a plain interface with concrete classes is enough.
- In Python, if the second axis is just a single behavior (like one render function), passing a `Strategy` or `Callable` is simpler than designing two full class hierarchies.

### Idiomatic Python Example

```python
from abc import ABC, abstractmethod
from typing import Protocol


class Renderer(Protocol):
    def render_circle(self, radius: float) -> str: ...

class VectorRenderer:
    def render_circle(self, radius: float) -> str:
        return f"SVG circle(r={radius})"

class RasterRenderer:
    def render_circle(self, radius: float) -> str:
        return f"Pixels circle(r={radius})"


class Shape(ABC):
    def __init__(self, renderer: Renderer) -> None:
        self._renderer = renderer
    @abstractmethod
    def draw(self) -> str: ...


class Circle(Shape):
    def __init__(self, renderer: Renderer, radius: float) -> None:
        super().__init__(renderer)
        self._radius = radius
    def draw(self) -> str:
        return self._renderer.render_circle(self._radius)
```

### Related Patterns & Tradeoffs

- **Bridge** is planned up front to split two orthogonal hierarchies; **Adapter** is added after the fact to fit an existing incompatible class.
- **Tradeoff**: Eliminates `M x N` subclassing (`M + N` classes instead), but adds indirection that feels heavy if only one axis ever grows.

---

## Composite

### Intent & Problem Solved

Composes objects into tree structures so callers can treat individual leaf objects and composite containers through the exact same interface. Removes `isinstance` branching when traversing or aggregating hierarchical data.

### When to Use in Interviews

- In-memory file systems (`File` and `Directory` both implementing `get_size()` and `list_entries()`), UI component trees (`Button` inside `Panel`), org charts (`Employee` and `Manager` computing total headcount/salary), and nested menu/order bundles or search filter expressions (`AndFilter`, `OrFilter`, `LeafFilter`).
- Any domain with recursive part-whole hierarchies where an operation rolls up or propagates down the tree.

### When NOT to Use (Over-Engineering Trap)

- Do not force leaf and container classes into one interface if their operations barely overlap (avoid adding `add_child()` to `File` just to raise `NotImplementedError` - keep child-management methods on the composite only).
- Skip Composite for flat collections or shallow two-level groupings (`Department -> Employees` with no nesting), where a plain list field is clearer.

### Idiomatic Python Example

```python
from dataclasses import dataclass, field
from typing import Protocol


class FileSystemNode(Protocol):
    name: str
    def get_size_bytes(self) -> int: ...


@dataclass
class FileNode:
    name: str
    size_bytes: int

    def get_size_bytes(self) -> int:
        return self.size_bytes


@dataclass
class DirectoryNode:
    name: str
    children: list[FileSystemNode] = field(default_factory=list)

    def add_child(self, node: FileSystemNode) -> None:
        self.children.append(node)

    def get_size_bytes(self) -> int:
        return sum(child.get_size_bytes() for child in self.children)
```

### Related Patterns & Tradeoffs

- Often paired with **Iterator** (to walk the tree) and **Visitor** (to add new tree operations like export or lint without bloating node classes).
- **Tradeoff**: Simplifies recursive client code, but makes it harder to restrict which child types a composite may hold without runtime checks.

---

## Decorator

### Intent & Problem Solved

Wraps an object with another object sharing the same interface to stack optional responsibilities dynamically at runtime. Avoids an exponential explosion of subclasses for every combination of add-ons.

### When to Use in Interviews

- Coffee/pizza/pricing add-ons (`Milk`, `EspressoShot`, `Discount`), composable text or stream wrappers (`CompressedStream`, `EncryptedStream`, `BufferedStream`), or cross-cutting service wrappers (logging, retry, metrics, rate-limiting around a client).
- When features can be combined in arbitrary orders or repeated (for example, double espresso or nested bold + italic formatting).

### When NOT to Use (Over-Engineering Trap)

- Do not build a chain of Decorator classes when a simple list of modifiers, a dataclass of boolean flags, or a Python function decorator (`@functools.wraps`) expresses the requirement with less ceremony.
- Avoid deep decorator stacks when order-of-operations matters implicitly and becomes hard to debug or inspect.

### Idiomatic Python Example

```python
from typing import Protocol


class TextView(Protocol):
    def render(self) -> str: ...


class PlainText:
    def __init__(self, text: str) -> None:
        self._text = text

    def render(self) -> str:
        return self._text


class BoldDecorator:
    def __init__(self, inner: TextView) -> None:
        self._inner = inner

    def render(self) -> str:
        return f"<b>{self._inner.render()}</b>"


class ItalicDecorator:
    def __init__(self, inner: TextView) -> None:
        self._inner = inner

    def render(self) -> str:
        return f"<i>{self._inner.render()}</i>"
```

### Related Patterns & Tradeoffs

- **Decorator** adds behavior while keeping the interface identical; **Proxy** controls access to the wrapped object; **Strategy** swaps an internal algorithm rather than wrapping the outer object.
- **Tradeoff**: Clean composition of combinable features, but many thin wrapper objects can obscure stack traces and object identity checks.

---

## Facade

### Intent & Problem Solved

Provides a single simplified entry point that coordinates a complex subsystem of multiple classes. Shields callers from low-level orchestration details while still allowing power users to reach subsystem classes directly if needed.

### When to Use in Interviews

- Top-level application services that orchestrate several collaborators in sequence: `BookingFacade` (reserve seat -> charge payment -> issue ticket -> notify user), `DeploymentFacade` (pull repo -> build -> run tests -> deploy), or `OrderFacade`.
- Useful as the clean public API boundary of your LLD design so the driver/tests call 3-5 clear methods instead of wiring 6 internal services manually.

### When NOT to Use (Over-Engineering Trap)

- Do not let a Facade turn into a "God Object" that contains all business logic itself. The Facade should delegate work to focused domain services, not replace them.
- Do not add a thin pass-through Facade over a single simple class that already has a clean API.

### Idiomatic Python Example

```python
class VersionControl:
    def pull_branch(self, branch: str) -> None:
        print(f"Pulled {branch}")

class BuildSystem:
    def compile_project(self) -> str:
        return "build/app.tar.gz"

class TestSuite:
    def run_all(self) -> bool:
        return True

class DeployTarget:
    def publish(self, artifact: str) -> None:
        print(f"Published {artifact}")


class DeploymentFacade:
    def __init__(self, vcs: VersionControl, builder: BuildSystem, tests: TestSuite, target: DeployTarget) -> None:
        self._vcs, self._builder, self._tests, self._target = vcs, builder, tests, target

    def deploy_branch(self, branch: str) -> bool:
        self._vcs.pull_branch(branch)
        artifact = self._builder.compile_project()
        if not self._tests.run_all():
            return False
        self._target.publish(artifact)
        return True
```

### Related Patterns & Tradeoffs

- **Facade** defines a new simplified interface over multiple classes; **Adapter** translates one existing interface to another; **Mediator** coordinates peer-to-peer interactions between components rather than providing a one-way entry point.
- **Tradeoff**: Keeps client code concise and decoupled from internal wiring, but risks growing bloated if unrelated workflows accumulate on one facade.

---

## Flyweight

### Intent & Problem Solved

Reduces memory usage when an application creates huge numbers of similar objects by sharing immutable intrinsic state across instances and passing unique extrinsic state at call time.

### When to Use in Interviews

- Text editors or document renderers holding millions of characters (sharing `GlyphStyle(font, size, color)` while each cell stores only `(char, x, y)`), map/game engines rendering thousands of trees/tiles sharing mesh and texture data, or chess/board pieces sharing immutable sprite metadata.
- Whenever the interviewer asks a scaling follow-up like "What if the document has 10 million characters and memory blows up?"

### When NOT to Use (Over-Engineering Trap)

- Do not introduce Flyweight prematurely when object counts are small (hundreds or low thousands). Prematurely splitting objects into intrinsic and extrinsic halves makes code harder to read for negligible RAM savings.
- Never store mutable state inside a shared flyweight; mutating a shared instance corrupts every caller referencing it.

### Idiomatic Python Example

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class CharacterStyle:
    font: str
    size: int
    color: str


class StyleFactory:
    def __init__(self) -> None:
        self._cache: dict[tuple[str, int, str], CharacterStyle] = {}

    def get_style(self, font: str, size: int, color: str) -> CharacterStyle:
        key = (font, size, color)
        if key not in self._cache:
            self._cache[key] = CharacterStyle(font, size, color)
        return self._cache[key]


@dataclass(frozen=True)
class RenderedChar:
    symbol: str
    row: int
    col: int
    style: CharacterStyle
```

### Related Patterns & Tradeoffs

- Often paired with a **Factory** cache (`StyleFactory`) to guarantee shared instances and with **Composite** trees where leaf nodes share flyweights.
- **Tradeoff**: Cuts memory dramatically for massive object counts, at the cost of extra lookup indirection and passing extrinsic state explicitly.

---

## Proxy

### Intent & Problem Solved

Provides a surrogate or placeholder implementing the same interface as a real subject to control access to it. Adds lazy initialization (virtual proxy), permission checks (protection proxy), response caching (caching proxy), or remote call marshaling without changing client code.

### When to Use in Interviews

- Image/video galleries loading high-resolution assets only when displayed (`ImageProxy`), role-based access checks in front of a service (`ProtectedDocumentService`), or read-through caching around a slow repository (`CachedUserRepository`).
- When you want to add access control, lazy loading, or caching transparently to existing callers of an interface.

### When NOT to Use (Over-Engineering Trap)

- Do not write a Proxy class solely to cache a pure function when Python's `@functools.lru_cache` solves it in one decorator line.
- Do not hide heavy network or disk failures silently inside a proxy without documenting latency and failure semantics for callers.

### Idiomatic Python Example

```python
from typing import Protocol


class Image(Protocol):
    def display(self) -> str: ...


class HighResImage:
    def __init__(self, path: str) -> None:
        self._path = path
        self._pixels = f"<loaded bytes from {path}>"

    def display(self) -> str:
        return self._pixels


class LazyImageProxy:
    def __init__(self, path: str) -> None:
        self._path = path
        self._real_image: HighResImage | None = None

    def display(self) -> str:
        if self._real_image is None:
            self._real_image = HighResImage(self._path)
        return self._real_image.display()
```

### Related Patterns & Tradeoffs

- **Proxy** and **Decorator** look structurally similar: Proxy usually manages the lifecycle or access policy of a specific service (often creating it lazily), whereas Decorator layers user-chosen behaviors composed by the caller.
- **Tradeoff**: Keeps lazy loading, caching, and authorization cleanly separated from domain logic, at the cost of extra wrapper classes and potential surprise latency on first access.
