# Behavioral Design Patterns

Behavioral patterns structure algorithms, state transitions, and communication between objects so responsibilities stay decoupled and easy to extend.

---

## Strategy

### Intent & Problem Solved

Defines a family of interchangeable algorithms behind a common interface and lets the context select or swap one at runtime. Eliminates growing `if/elif` chains inside business services when pricing, sorting, matching, or eviction rules vary.

### When to Use in Interviews

- Parking lot fee calculators (hourly, flat-rate, weekend), shipping or surge pricing rules, cache eviction policies (`LRU`, `LFU`), elevator dispatch policies, or load-balancer routing algorithms (`RoundRobin`, `LeastConnections`).
- Any LLD prompt with the phrase "we may add new pricing/matching/scoring rules later."

### When NOT to Use (Over-Engineering Trap)

- If a strategy is stateless and has only one operation, a plain Python `Callable[[Order], float]` is cleaner than defining an ABC plus four tiny classes.
- Do not introduce Strategy for a single fixed formula or a simple `if is_vip:` check that will never expand.

### Idiomatic Python Example

```python
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Order:
    weight_kg: float
    distance_km: float

class ShippingStrategy(Protocol):
    def calculate_cost(self, order: Order) -> float: ...

class FlatRateShipping:
    def __init__(self, rate: float) -> None:
        self._rate = rate
    def calculate_cost(self, order: Order) -> float:
        return self._rate

class WeightBasedShipping:
    def __init__(self, rate_per_kg: float) -> None:
        self._rate_per_kg = rate_per_kg
    def calculate_cost(self, order: Order) -> float:
        return order.weight_kg * self._rate_per_kg

class ShippingService:
    def __init__(self, strategy: ShippingStrategy) -> None:
        self._strategy = strategy
    def quote(self, order: Order) -> float:
        return self._strategy.calculate_cost(order)
```

### Related Patterns & Tradeoffs

- **Strategy** lets the caller choose an algorithm; **State** lets the object itself transition between behaviors based on internal state.
- **Tradeoff**: Keeps the context Open/Closed for new policies, while keeping callers responsible for selecting and passing the right strategy.

---

## State

### Intent & Problem Solved

Allows an object to alter its behavior when its internal state changes by delegating state-specific logic and transitions to separate state objects. Replaces sprawling `if self.state == ...` switches duplicated across every method of a stateful machine.

### When to Use in Interviews

- Vending machines (`Idle`, `HasMoney`, `Dispensing`), ATMs, order/ticket lifecycles (`Draft`, `Paid`, `Shipped`, `Cancelled`), traffic lights, elevator modes, or media players where each state permits a different subset of actions.
- Whenever you have 3+ states and 3+ operations whose behavior changes per state.

### When NOT to Use (Over-Engineering Trap)

- For a simple 2-state toggle (`Open` / `Closed`) or linear status label with no state-specific methods, an `Enum` plus a small transition dict (`VALID_TRANSITIONS: dict[Status, set[Status]]`) is far cleaner than creating a class per state.
- Watch out for circular imports or tight coupling if state classes reach deep into the context's private attributes.

### Idiomatic Python Example

```python
from typing import Protocol


class MachineState(Protocol):
    def insert_coin(self, machine: "VendingMachine", cents: int) -> None: ...
    def dispense(self, machine: "VendingMachine") -> str: ...

class IdleState:
    def insert_coin(self, machine: "VendingMachine", cents: int) -> None:
        machine.balance_cents += cents
        machine.state = HasMoneyState()
    def dispense(self, machine: "VendingMachine") -> str:
        raise RuntimeError("Insert coins before dispensing")

class HasMoneyState:
    def insert_coin(self, machine: "VendingMachine", cents: int) -> None:
        machine.balance_cents += cents
    def dispense(self, machine: "VendingMachine") -> str:
        machine.balance_cents = 0
        machine.state = IdleState()
        return "Item dispensed"

class VendingMachine:
    def __init__(self) -> None:
        self.balance_cents = 0
        self.state: MachineState = IdleState()
    def insert_coin(self, cents: int) -> None: self.state.insert_coin(self, cents)
    def dispense(self) -> str: return self.state.dispense(self)
```

### Related Patterns & Tradeoffs

- Structurally similar to **Strategy**, except states know about transitions to successor states whereas strategies are independent.
- **Tradeoff**: Isolates each state's rules cleanly and makes illegal actions obvious, at the cost of extra classes when states are trivial.

---

## Observer

### Intent & Problem Solved

Defines a one-to-many subscription mechanism so when a subject changes state, all registered observers are notified automatically. Decouples event producers from downstream consumers so new listeners can be added without modifying the publisher.

### When to Use in Interviews

- Stock/crypto price tickers, in-stock product alerts, auction bid notifications, chat/pub-sub channels, fitness tracker dashboards (`LiveDisplay`, `GoalNotifier`, `ProgressLogger`), or cache invalidation listeners.
- Anytime one event triggers multiple independent side effects (UI update, audit log, email alert).

### When NOT to Use (Over-Engineering Trap)

- Do not introduce Observer when there is only one consumer and the call is a direct, required step in the workflow; a plain method call is clearer and easier to trace.
- Beware of memory leaks (forgetting to unsubscribe), unexpected cascading notification loops, and slow observers blocking the publisher synchronously.

### Idiomatic Python Example

```python
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class FitnessUpdate:
    steps: int
    calories: int


Listener = Callable[[FitnessUpdate], None]


class FitnessTracker:
    def __init__(self) -> None:
        self._listeners: list[Listener] = []

    def subscribe(self, listener: Listener) -> None:
        self._listeners.append(listener)

    def unsubscribe(self, listener: Listener) -> None:
        self._listeners.remove(listener)

    def record_activity(self, steps: int, calories: int) -> None:
        event = FitnessUpdate(steps=steps, calories=calories)
        for listener in list(self._listeners):
            listener(event)
```

### Related Patterns & Tradeoffs

- **Observer** broadcasts one-to-many from subject to listeners; **Mediator** coordinates bidirectional many-to-many interactions among peers.
- **Tradeoff**: Loose coupling between producers and consumers, but harder to follow control flow and handle partial failures across listeners.

---

## Command

### Intent & Problem Solved

Encapsulates a request and its parameters as a standalone object. Decouples the invoker that triggers an action from the receiver that performs it, enabling undo/redo stacks, command queues, retries, macros, and audit logs.

### When to Use in Interviews

- Text editors or drawing apps with undo/redo history, smart-home remote controls, task/job schedulers, or transactional workflows that need replay or rollback.
- Whenever actions must be stored, queued, scheduled, logged, or reversed.

### When NOT to Use (Over-Engineering Trap)

- Do not wrap every method call in a `Command` class when you do not need undo, queueing, or replay. Plain method calls or `functools.partial` / lambdas are much lighter.
- If undo only needs full state restoration rather than inverse operations, **Memento** can be simpler than writing an `undo()` for every command.

### Idiomatic Python Example

```python
from typing import Protocol


class Command(Protocol):
    def execute(self) -> None: ...
    def undo(self) -> None: ...

class Light:
    def __init__(self) -> None:
        self.is_on = False

class TurnLightOnCommand:
    def __init__(self, light: Light) -> None:
        self._light = light
    def execute(self) -> None: self._light.is_on = True
    def undo(self) -> None: self._light.is_on = False

class RemoteControl:
    def __init__(self) -> None:
        self._history: list[Command] = []

    def press(self, command: Command) -> None:
        command.execute()
        self._history.append(command)

    def press_undo(self) -> None:
        if self._history:
            self._history.pop().undo()
```

### Related Patterns & Tradeoffs

- Often combined with **Memento** (save state before `execute()` for complex undo) and **Composite** (macro commands that execute a list of sub-commands).
- **Tradeoff**: Makes undo, queueing, and logging first-class, at the cost of one class per command type.

---

## Chain of Responsibility

### Intent & Problem Solved

Passes a request sequentially along a chain of handlers, where each handler either processes/short-circuits the request or forwards it to the next handler. Decouples the sender from knowing which specific handler(s) will act on the request.

### When to Use in Interviews

- HTTP/API middleware pipelines (`Auth` -> `RateLimit` -> `Validation` -> `Handler`), logging frameworks (`DEBUG` -> `INFO` -> `ERROR` sinks), ATM bill dispensers (`$100` -> `$50` -> `$20` -> `$10`), or multi-tier approval workflows (`Manager` -> `Director` -> `VP`).
- When validation or processing stages must be reordered, toggled, or extended without touching the caller.

### When NOT to Use (Over-Engineering Trap)

- If every step must always run in a fixed order with no short-circuiting or dynamic routing, a plain sequential function list (`for step in steps: step(req)`) is simpler than linked `set_next()` handler pointers.
- Always define what happens when a request falls off the end of the chain unhandled (explicit default or error).

### Idiomatic Python Example

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    user: str | None
    role: str

class Handler(ABC):
    def __init__(self, next_handler: "Handler | None" = None) -> None:
        self._next = next_handler

    def handle(self, req: Request) -> str:
        result = self._process(req)
        if result is not None:
            return result
        return self._next.handle(req) if self._next else "OK"

    @abstractmethod
    def _process(self, req: Request) -> str | None: ...

class AuthHandler(Handler):
    def _process(self, req: Request) -> str | None:
        return "401 Unauthorized" if req.user is None else None

class AdminOnlyHandler(Handler):
    def _process(self, req: Request) -> str | None:
        return "403 Forbidden" if req.role != "admin" else None
```

### Related Patterns & Tradeoffs

- **Chain of Responsibility** lets any handler stop or pass along a request; **Decorator** wraps an object so every layer runs around the same call.
- **Tradeoff**: Easy to reorder and extend stages, but debugging long chains requires tracing which link short-circuited.

---

## Template Method

### Intent & Problem Solved

Defines the invariant skeleton of an algorithm in a base class and delegates variable steps to subclasses via abstract hooks. Prevents code duplication across workflows that share the same overall sequence with small per-variant differences.

### When to Use in Interviews

- Report exporters (`fetch -> format -> write` for CSV, PDF, JSON), data ETL pipelines (`extract -> transform -> load`), game turn loops, or build/test runners where step order must be enforced by the framework.
- When you want to guarantee that setup, validation, or cleanup steps always run in the exact same order.

### When NOT to Use (Over-Engineering Trap)

- Template Method relies on inheritance, which locks variants into a static class hierarchy. If steps need to be swapped at runtime or combined independently, inject callables or use **Strategy** instead.
- Do not split a 10-line function into an abstract base class with 5 tiny hooks if only one line differs between formats.

### Idiomatic Python Example

```python
from abc import ABC, abstractmethod


class ReportExporter(ABC):
    def export(self, rows: list[dict[str, str]]) -> str:
        header = self._build_header()
        body = self._format_rows(rows)
        return f"{header}\n{body}"

    def _build_header(self) -> str:
        return "REPORT"

    @abstractmethod
    def _format_rows(self, rows: list[dict[str, str]]) -> str: ...


class CsvReportExporter(ReportExporter):
    def _format_rows(self, rows: list[dict[str, str]]) -> str:
        return "\n".join(",".join(row.values()) for row in rows)


class MarkdownReportExporter(ReportExporter):
    def _format_rows(self, rows: list[dict[str, str]]) -> str:
        return "\n".join(f"- {' | '.join(row.values())}" for row in rows)
```

### Related Patterns & Tradeoffs

- **Template Method** uses inheritance to vary steps inside a fixed algorithm; **Strategy** uses composition to swap the entire algorithm at runtime.
- **Tradeoff**: Enforces step ordering cleanly, but rigid inheritance hierarchies become awkward if subclasses need to opt out of base steps.

---

## Iterator

### Intent & Problem Solved

Provides sequential traversal over a collection's elements without exposing its underlying storage structure (list, tree, graph, paginated API). Allows multiple independent traversals or different traversal orders over the same data.

### When to Use in Interviews

- Custom data structures (`TreeIterator` for in-order/BFS traversal, `NestedListIterator`, `ZigzagIterator`), music playlists (sequential vs. shuffled playback), or paginated feed/cursor readers where callers should iterate cleanly with `for item in collection`.
- Anytime you need lazy, memory-efficient streaming over large or computed sequences.

### When NOT to Use (Over-Engineering Trap)

- Never port Java's `hasNext()` / `next()` `Iterator` and `IterableCollection` abstract base classes into Python unless the prompt specifically asks for a `has_next()` / `next()` API (like LeetCode's PeekingIterator).
- In idiomatic Python, implementing `__iter__` with a generator (`yield`) gives you the entire Iterator pattern in 3-5 lines with built-in `for`, `next()`, and `itertools` support.

### Idiomatic Python Example

```python
from collections.abc import Iterator


class Playlist:
    def __init__(self, tracks: list[str]) -> None:
        self._tracks = list(tracks)

    def add_track(self, title: str) -> None:
        self._tracks.append(title)

    def __iter__(self) -> Iterator[str]:
        for track in self._tracks:
            yield track

    def iter_reversed(self) -> Iterator[str]:
        for track in reversed(self._tracks):
            yield track
```

### Related Patterns & Tradeoffs

- Frequently paired with **Composite** (walking nested trees) and **Factory Method** (creating different iterator orders from one collection).
- **Tradeoff**: Hides internal storage and supports lazy streaming, but watch out for mutating the underlying collection mid-iteration.

---

## Mediator

### Intent & Problem Solved

Encapsulates complex many-to-many interactions among a group of objects inside a central mediator object. Instead of components holding references to one another in an `N x N` mesh, each component talks only to the mediator.

### When to Use in Interviews

- Chat rooms (`ChatRoom` routing messages among `User` participants), air traffic control towers coordinating `Aircraft`, auction houses, or interactive UI forms where changing a `TextField` updates a `Button` and a `StatusLabel`.
- Whenever peer objects would otherwise have circular references to each other.

### When NOT to Use (Over-Engineering Trap)

- Do not add a Mediator for simple one-to-one or one-way parent-child delegation; direct calls are clearer.
- Guard against the Mediator becoming a massive "God Object" - keep domain logic inside components and keep only cross-component coordination inside the mediator.

### Idiomatic Python Example

```python
from typing import Protocol


class ChatMediator(Protocol):
    def send_message(self, sender: str, body: str) -> None: ...


class Participant:
    def __init__(self, name: str, room: ChatMediator) -> None:
        self.name = name
        self._room = room
        self.inbox: list[str] = []
    def send(self, body: str) -> None:
        self._room.send_message(self.name, body)
    def receive(self, sender: str, body: str) -> None:
        self.inbox.append(f"{sender}: {body}")


class ChatRoom:
    def __init__(self) -> None:
        self._members: dict[str, Participant] = {}
    def join(self, member: Participant) -> None:
        self._members[member.name] = member
    def send_message(self, sender: str, body: str) -> None:
        for name, member in self._members.items():
            if name != sender:
                member.receive(sender, body)
```

### Related Patterns & Tradeoffs

- **Mediator** centralizes peer-to-peer coordination (often using **Observer** internally to notify peers); **Facade** simplifies a subsystem from the outside without peers talking back through it.
- **Tradeoff**: Eliminates tangled peer-to-peer coupling, but concentrates coordination complexity into one mediator class.

---

## Memento

### Intent & Problem Solved

Captures and externalizes an object's internal state as an opaque snapshot so the object can be restored to that state later without exposing its private fields to the caretaker.

### When to Use in Interviews

- Text editors or document builders needing checkpoint/undo/redo (`TextEditor` saving immutable `EditorSnapshot` objects onto an `UndoManager` stack), game save states, or transactional rollback of an in-memory configuration object.
- When reversing an operation by computing an inverse (as in **Command**) is messy or error-prone, so storing snapshots is cleaner.

### When NOT to Use (Over-Engineering Trap)

- Do not store full deep snapshots on every tiny edit of a huge object (like a 100 MB canvas or multi-megabyte document); memory explodes fast - use incremental **Command** deltas or cap history depth (`collections.deque(maxlen=50)`).
- In Python, a frozen `@dataclass` snapshot is enough; avoid heavyweight nested inner classes just to mimic Java's private-constructor Memento idiom.

### Idiomatic Python Example

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class EditorSnapshot:
    content: str
    cursor: int


class TextEditor:
    def __init__(self) -> None:
        self._content = ""
        self._cursor = 0

    def type_text(self, text: str) -> None:
        self._content += text
        self._cursor += len(text)

    def create_snapshot(self) -> EditorSnapshot:
        return EditorSnapshot(self._content, self._cursor)

    def restore(self, snapshot: EditorSnapshot) -> None:
        self._content, self._cursor = snapshot.content, snapshot.cursor


class UndoHistory:
    def __init__(self) -> None:
        self._stack: list[EditorSnapshot] = []
    def push(self, snapshot: EditorSnapshot) -> None: self._stack.append(snapshot)
    def pop(self) -> EditorSnapshot | None: return self._stack.pop() if self._stack else None
```

### Related Patterns & Tradeoffs

- Often paired with **Command** (commands save a Memento before mutating state so `undo()` restores it cleanly).
- **Tradeoff**: Simple and reliable rollback without leaking internals, at the cost of memory proportional to snapshot size x history length.

---

## Visitor

### Intent & Problem Solved

Separates new operations from the object structure they operate on by using double dispatch (`element.accept(visitor)` -> `visitor.visit_x(element)`). Lets you add new operations across a stable set of element classes without modifying those element classes.

### When to Use in Interviews

- AST / expression evaluators (`EvaluateVisitor`, `PrettyPrintVisitor`, `TypeCheckVisitor`), document or file-system exporters (`JsonExportVisitor`, `HtmlExportVisitor`, `SizeAuditVisitor`), or shopping-cart pricing/tax calculators across distinct item types (`Book`, `Electronics`, `Grocery`).
- Only when the element class hierarchy is **stable** and you frequently add **new operations** over it.

### When NOT to Use (Over-Engineering Trap)

- Visitor is one of the highest-ceremony GoF patterns and is rarely worth writing in a 45-minute Python LLD interview. Adding a new element class forces you to update *every* visitor class.
- In modern Python (3.10+), structural `match/case` or `functools.singledispatch` handles external operations over a closed set of dataclasses with half the boilerplate and no double-dispatch ceremony.

### Idiomatic Python Example

```python
from dataclasses import dataclass
from typing import Protocol


class CartVisitor(Protocol):
    def visit_book(self, item: "Book") -> float: ...
    def visit_electronics(self, item: "Electronics") -> float: ...


@dataclass(frozen=True)
class Book:
    title: str
    price: float
    def accept(self, visitor: CartVisitor) -> float: return visitor.visit_book(self)


@dataclass(frozen=True)
class Electronics:
    name: str
    price: float
    def accept(self, visitor: CartVisitor) -> float: return visitor.visit_electronics(self)


class TaxVisitor:
    def visit_book(self, item: Book) -> float: return 0.0
    def visit_electronics(self, item: Electronics) -> float: return round(item.price * 0.1, 2)
```

### Related Patterns & Tradeoffs

- Frequently traverses **Composite** trees (ASTs, documents, file systems) to keep node classes focused on structure rather than accumulating unrelated export/lint methods.
- **Tradeoff**: Easy to add a new operation (one new Visitor class), painful to add a new element type (edits every Visitor).
