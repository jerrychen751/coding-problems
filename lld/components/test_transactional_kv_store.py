from __future__ import annotations

import unittest

if __package__:
    try:
        from .transactional_kv_store import (  # pyright: ignore[reportMissingImports]
            NoActiveTransactionError,
            TransactionalKVStore,
        )
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.transactional_kv_store":
            raise
        from .todo_transactional_kv_store import (  # pyright: ignore[reportMissingImports]
            NoActiveTransactionError,
            TransactionalKVStore,
        )
else:
    try:
        from transactional_kv_store import (  # pyright: ignore[reportMissingImports]
            NoActiveTransactionError,
            TransactionalKVStore,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "transactional_kv_store":
            raise
        from todo_transactional_kv_store import (  # pyright: ignore[reportMissingImports]
            NoActiveTransactionError,
            TransactionalKVStore,
        )


class TestTransactionalKVStore(unittest.TestCase):
    def test_base_operations_and_no_active_transaction_errors(self) -> None:
        store = TransactionalKVStore[int]()
        self.assertEqual(store.get_transaction_depth(), 0)
        self.assertIsNone(store.get("a"))
        self.assertFalse(store.delete("a"))

        with self.assertRaises(NoActiveTransactionError):
            store.commit()
        with self.assertRaises(NoActiveTransactionError):
            store.rollback()

        store.set("a", 1)
        self.assertEqual(store.get("a"), 1)
        self.assertTrue(store.delete("a"))
        self.assertIsNone(store.get("a"))
        self.assertFalse(store.delete("a"))

    def test_single_transaction_commit_and_rollback(self) -> None:
        store = TransactionalKVStore[str]()
        store.set("a", "base_a")
        store.set("b", "base_b")

        store.begin()
        self.assertEqual(store.get_transaction_depth(), 1)
        store.set("a", "tx_a")
        self.assertTrue(store.delete("b"))
        self.assertFalse(store.delete("b"))
        store.set("c", "tx_c")

        self.assertEqual(store.get("a"), "tx_a")
        self.assertIsNone(store.get("b"))
        self.assertEqual(store.get("c"), "tx_c")

        store.rollback()
        self.assertEqual(store.get_transaction_depth(), 0)
        self.assertEqual(store.get("a"), "base_a")
        self.assertEqual(store.get("b"), "base_b")
        self.assertIsNone(store.get("c"))

        store.begin()
        store.set("a", "committed_a")
        self.assertTrue(store.delete("b"))
        store.commit()
        self.assertEqual(store.get("a"), "committed_a")
        self.assertIsNone(store.get("b"))

    def test_nested_transactions_inner_commit_and_outer_rollback(self) -> None:
        store = TransactionalKVStore[int]()
        store.set("x", 1)
        store.set("y", 2)

        store.begin()  # depth 1
        store.set("x", 10)
        store.set("z", 30)

        store.begin()  # depth 2
        self.assertEqual(store.get_transaction_depth(), 2)
        self.assertTrue(store.delete("x"))
        self.assertTrue(store.delete("z"))
        self.assertIsNone(store.get("x"))
        self.assertIsNone(store.get("z"))
        store.set("w", 40)
        store.commit()  # merges into depth 1 only

        self.assertEqual(store.get_transaction_depth(), 1)
        self.assertIsNone(store.get("x"))
        self.assertIsNone(store.get("z"))
        self.assertEqual(store.get("w"), 40)

        # Outer rollback must undo the inner committed changes too
        store.rollback()
        self.assertEqual(store.get_transaction_depth(), 0)
        self.assertEqual(store.get("x"), 1)
        self.assertEqual(store.get("y"), 2)
        self.assertIsNone(store.get("z"))
        self.assertIsNone(store.get("w"))

    def test_nested_inner_rollback_preserves_outer_state(self) -> None:
        store = TransactionalKVStore[int]()
        store.set("k", 1)

        store.begin()
        store.set("k", 2)

        store.begin()
        self.assertTrue(store.delete("k"))
        self.assertIsNone(store.get("k"))
        store.rollback()

        self.assertEqual(store.get("k"), 2)
        store.commit()
        self.assertEqual(store.get("k"), 2)


if __name__ == "__main__":
    unittest.main()
