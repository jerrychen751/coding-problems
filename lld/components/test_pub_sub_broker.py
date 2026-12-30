from __future__ import annotations

import unittest

if __package__:
    try:
        from .pub_sub_broker import (  # pyright: ignore[reportMissingImports]
            Message,
            PubSubBroker,
            PublishResult,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.pub_sub_broker":
            raise
        from .todo_pub_sub_broker import (  # pyright: ignore[reportMissingImports]
            Message,
            PubSubBroker,
            PublishResult,
        )
else:
    try:
        from pub_sub_broker import (  # pyright: ignore[reportMissingImports]
            Message,
            PubSubBroker,
            PublishResult,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "pub_sub_broker":
            raise
        from todo_pub_sub_broker import (  # pyright: ignore[reportMissingImports]
            Message,
            PubSubBroker,
            PublishResult,
        )


class TestPubSubBroker(unittest.TestCase):
    def test_validation_errors(self) -> None:
        broker = PubSubBroker()
        noop = lambda _msg: None

        for bad_pattern in ("", ".", ".orders", "orders.", "orders..created", "#.orders", "a.#.b"):
            with self.assertRaises(ValueError):
                broker.subscribe(bad_pattern, noop)

        for bad_topic in ("", "orders.", "orders..created", "orders.*", "orders.#", "*"):
            with self.assertRaises(ValueError):
                broker.publish(bad_topic, {"id": 1})

    def test_exact_single_star_and_multi_hash_matching(self) -> None:
        broker = PubSubBroker()
        exact_log: list[Message] = []
        star_log: list[Message] = []
        hash_log: list[Message] = []
        all_log: list[Message] = []

        broker.subscribe("orders.us.created", exact_log.append)
        broker.subscribe("orders.*.created", star_log.append)
        broker.subscribe("orders.#", hash_log.append)
        broker.subscribe("#", all_log.append)

        self.assertEqual(broker.get_subscriber_count(), 4)
        self.assertEqual(broker.get_subscriber_count("orders.#"), 1)

        res1 = broker.publish("orders.us.created", 1)
        self.assertEqual(res1, PublishResult(delivered=4, failed=0))

        # "orders.#" matches zero trailing segments ("orders")
        res2 = broker.publish("orders", 2)
        self.assertEqual(res2, PublishResult(delivered=2, failed=0))

        # "*" matches only a single segment, not two
        res3 = broker.publish("orders.us.west.created", 3)
        self.assertEqual(res3, PublishResult(delivered=2, failed=0))

        res4 = broker.publish("billing.paid", 4)
        self.assertEqual(res4, PublishResult(delivered=1, failed=0))

        self.assertEqual([m.payload for m in exact_log], [1])
        self.assertEqual([m.payload for m in star_log], [1])
        self.assertEqual([m.payload for m in hash_log], [1, 2, 3])
        self.assertEqual([m.payload for m in all_log], [1, 2, 3, 4])

    def test_order_error_isolation_and_unsubscribe_during_delivery(self) -> None:
        broker = PubSubBroker()
        order: list[str] = []
        sub_ids: dict[str, str] = {}

        def handle_first(msg: Message) -> None:
            order.append(f"first:{msg.payload}")
            broker.unsubscribe(sub_ids["first"])

        def fail_delivery(_msg: Message) -> None:
            order.append("failing")
            raise RuntimeError("subscriber crashed")

        def handle_third(msg: Message) -> None:
            order.append(f"third:{msg.payload}")

        sub_ids["first"] = broker.subscribe("events.*", handle_first)
        sub_ids["failing"] = broker.subscribe("events.click", fail_delivery)
        sub_ids["third"] = broker.subscribe("events.#", handle_third)

        result = broker.publish("events.click", "x")
        self.assertEqual(result, PublishResult(delivered=2, failed=1))
        self.assertEqual(order, ["first:x", "failing", "third:x"])

        self.assertFalse(broker.unsubscribe(sub_ids["first"]))
        self.assertTrue(broker.unsubscribe(sub_ids["failing"]))
        self.assertEqual(broker.get_subscriber_count(), 1)

        order.clear()
        result2 = broker.publish("events.click", "y")
        self.assertEqual(result2, PublishResult(delivered=1, failed=0))
        self.assertEqual(order, ["third:y"])


if __name__ == "__main__":
    unittest.main()
