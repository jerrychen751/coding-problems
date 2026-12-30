# Design Patterns and OOP Reference

Concise, Python-first reference for Low-Level Design (LLD) interviews. Covers all 22 Gang of Four (GoF) patterns practiced in modern object-oriented interviews (grouped into their canonical Creational, Structural, and Behavioral categories; Interpreter is omitted because it rarely appears in 45-minute LLD rounds) plus distilled Python OOP fundamentals.

## Pattern Groups at a Glance

- **Creational** ([creational.md](creational.md)): Control how objects are constructed so callers stay decoupled from concrete classes or multi-step setup (5 patterns).
- **Structural** ([structural.md](structural.md)): Compose objects and classes into larger structures while keeping interfaces clean and flexible (7 patterns).
- **Behavioral** ([behavioral.md](behavioral.md)): Manage algorithms, state transitions, and communication between objects cleanly (10 patterns).
- **OOP Fundamentals** ([oop_fundamentals.md](oop_fundamentals.md)): Core Python OOP concepts, `ABC` vs. `Protocol`, object relationships, and SOLID/KISS/YAGNI interview rules.

## When to Use vs. When NOT to Over-Engineer in a 45-Min LLD Interview

Interviewers (especially under an Amazon Invent-and-Simplify bar) evaluate whether your design is simple, extensible at the right seams, and easy to read under time pressure - not how many GoF names you can recite.

- **Start simple, extract on demand**: Build the core data model and operations first with plain classes, `@dataclass`, dicts, and functions. Introduce a pattern only when an explicit requirement or follow-up calls for pluggable behavior, complex state transitions, or decoupling.
- **Avoid reflexive Singleton**: Passing a single instance into constructors (dependency injection) is cleaner, thread-safe to reason about, and trivially testable. Never turn `ParkingLot`, `Library`, or `ElevatorSystem` into a Singleton unless the prompt explicitly demands process-wide uniqueness.
- **Skip Factory hierarchies for fixed sets**: If you have 2-4 concrete types with simple constructors, a small dict registry or a single helper function (`create_notification(kind)`) beats four `Creator` subclasses.
- **Use Python first-class functions before heavy Behavioral classes**: A `Callable` often replaces a one-method `Strategy`, `Command`, or `Observer` class cleanly. Upgrade to a `Protocol` or `ABC` when implementations carry state, need multiple methods (like `execute` + `undo`), or benefit from named types.
- **Watch for premature abstraction**: Never introduce `Abstract Factory`, `Bridge`, `Flyweight`, or `Visitor` for a single dimension of variation. Name the pattern when you genuinely apply it, explain the tradeoff, and move on to working code.

## Pattern Index

### Creational Patterns ([creational.md](creational.md))

- [Singleton](creational.md#singleton) - Ensure one shared instance exists with a single access point.
- [Factory Method](creational.md#factory-method) - Defer object instantiation to subclasses or creator functions.
- [Abstract Factory](creational.md#abstract-factory) - Create families of related, compatible objects together.
- [Builder](creational.md#builder) - Construct complex objects with many optional parts step by step.
- [Prototype](creational.md#prototype) - Create new objects by cloning a configured template instance.

### Structural Patterns ([structural.md](structural.md))

- [Adapter](structural.md#adapter) - Wrap an incompatible interface so it matches what callers expect.
- [Bridge](structural.md#bridge) - Split an abstraction from its implementation so both vary independently.
- [Composite](structural.md#composite) - Treat individual items and nested tree containers uniformly.
- [Decorator](structural.md#decorator) - Layer optional behaviors onto an object dynamically without subclass explosion.
- [Facade](structural.md#facade) - Expose one simple entry point over a multi-step subsystem.
- [Flyweight](structural.md#flyweight) - Share immutable intrinsic state across many fine-grained objects to save memory.
- [Proxy](structural.md#proxy) - Place a same-interface surrogate in front of an object for lazy loading, caching, or access control.

### Behavioral Patterns ([behavioral.md](behavioral.md))

- [Strategy](behavioral.md#strategy) - Swap interchangeable algorithms at runtime behind a common interface.
- [State](behavioral.md#state) - Delegate state-dependent behavior and transitions to per-state objects.
- [Observer](behavioral.md#observer) - Push state-change notifications from a subject to decoupled subscribers.
- [Command](behavioral.md#command) - Encapsulate an action and its arguments as an object for queueing, logging, or undo.
- [Chain of Responsibility](behavioral.md#chain-of-responsibility) - Pass a request through an ordered pipeline of handlers until one handles or rejects it.
- [Template Method](behavioral.md#template-method) - Fix an algorithm's skeleton in a base class while subclasses override specific steps.
- [Iterator](behavioral.md#iterator) - Traverse a collection sequentially without exposing its internal representation.
- [Mediator](behavioral.md#mediator) - Centralize many-to-many component interactions through one coordinator.
- [Memento](behavioral.md#memento) - Capture and restore an object's internal snapshot without breaking encapsulation.
- [Visitor](behavioral.md#visitor) - Add new operations across a fixed object hierarchy using double dispatch.

### OOP Fundamentals ([oop_fundamentals.md](oop_fundamentals.md))

- [Classes and Objects](oop_fundamentals.md#classes-and-objects) - Blueprints, `@dataclass`, and instance vs. class state.
- [Encapsulation](oop_fundamentals.md#encapsulation) - Enforcing invariants with `_internal` conventions and `@property`.
- [Abstraction](oop_fundamentals.md#abstraction) - Exposing stable contracts while hiding mechanics.
- [Inheritance vs Composition](oop_fundamentals.md#inheritance-vs-composition) - Why composition wins in most LLD designs.
- [Polymorphism](oop_fundamentals.md#polymorphism) - Overriding, duck typing, and Python alternatives to overloading.
- [Interfaces: ABC vs Protocol](oop_fundamentals.md#interfaces-abc-vs-protocol) - Nominal vs. structural subtyping in Python.
- [Class Relationships](oop_fundamentals.md#class-relationships) - Association vs. Aggregation vs. Composition.
- [SOLID, DRY, KISS, and YAGNI](oop_fundamentals.md#solid-dry-kiss-and-yagni) - Practical interview guidelines.
