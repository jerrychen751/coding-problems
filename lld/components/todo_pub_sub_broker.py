"""
In-Memory Pub/Sub Message Broker

Design a topic-based in-memory Pub/Sub broker supporting dot-separated hierarchical
topics, single-segment (*) and multi-segment (#) wildcard subscriptions, ordered
delivery, and callback fault isolation.

Topic and Pattern Rules:

- Topics and patterns are dot-separated non-empty segments (e.g., "orders.us.created").
  Empty strings, leading/trailing dots, or consecutive dots ("a..b") raise ValueError.
- Subscription patterns may include:
  - "*": matches any single segment ("orders.*.created" matches "orders.us.created"
    but not "orders.created" or "orders.us.west.created").
  - "#": allowed ONLY as the final segment; matches zero or more remaining segments
    ("orders.#" matches "orders", "orders.created", and "orders.us.created"; "#"
    matches every valid topic). A "#" before the final segment raises ValueError.
- Published topics must be concrete (must NOT contain "*" or "#"; raises ValueError).

Public API:

- Message(topic: str, payload: object): frozen dataclass delivered to callbacks.
- PublishResult(delivered: int, failed: int): frozen dataclass returned by publish().
- PubSubBroker(): creates an empty broker.
- subscribe(pattern: str, callback: Callable[[Message], None]) -> str: validates
  pattern, registers callback, and returns a unique subscription_id.
- unsubscribe(subscription_id: str) -> bool: removes subscription_id and returns True
  if it was active; returns False otherwise.
- publish(topic: str, payload: object) -> PublishResult: validates topic, constructs
  Message(topic=topic, payload=payload), and invokes every matching subscriber's
  callback in subscription registration order. If a callback raises an exception,
  isolate it (do not abort remaining subscribers) and count it in failed; count each
  successful callback invocation in delivered. Must remain safe if a callback calls
  unsubscribe() during delivery.
- get_subscriber_count(pattern: str | None = None) -> int: returns total active
  subscriptions when pattern is None, or the count registered under that exact pattern.

Follow-up Extensions:

1. Add consumer groups where each message is delivered to at most one subscriber per
   group (round-robin).
2. Add asynchronous per-subscriber bounded queues with configurable drop-oldest or
   block overflow policies.
3. Make subscription mutations and publishes thread-safe.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    topic: str
    payload: object


@dataclass(frozen=True)
class PublishResult:
    delivered: int
    failed: int


class PubSubBroker:
    def __init__(self) -> None:
        raise NotImplementedError

    def subscribe(self, pattern: str, callback: Callable[[Message], None]) -> str:
        raise NotImplementedError

    def unsubscribe(self, subscription_id: str) -> bool:
        raise NotImplementedError

    def publish(self, topic: str, payload: object) -> PublishResult:
        raise NotImplementedError

    def get_subscriber_count(self, pattern: str | None = None) -> int:
        raise NotImplementedError
