from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

if __package__:
    try:
        from .wal_kv_store import WALKeyValueStore  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.wal_kv_store":
            raise
        from .todo_wal_kv_store import WALKeyValueStore  # pyright: ignore[reportMissingImports]
else:
    try:
        from wal_kv_store import WALKeyValueStore  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "wal_kv_store":
            raise
        from todo_wal_kv_store import WALKeyValueStore  # pyright: ignore[reportMissingImports]


class TestWALKeyValueStore(unittest.TestCase):
    def test_persistence_across_reopen_and_special_characters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            wal_path = Path(tmp_dir) / "nested" / "store.wal"

            with WALKeyValueStore(wal_path) as store:
                store.set("simple", "value")
                store.set("empty", "")
                store.set("multi\nline\tkey", "line1\n\"quoted\"\t\\slash")
                store.set("temp", "to-delete")
                self.assertTrue(store.delete("temp"))
                self.assertFalse(store.delete("temp"))
                self.assertEqual(len(store), 3)

            with WALKeyValueStore(wal_path) as reopened:
                self.assertEqual(len(reopened), 3)
                self.assertEqual(reopened.get("simple"), "value")
                self.assertEqual(reopened.get("empty"), "")
                self.assertEqual(
                    reopened.get("multi\nline\tkey"),
                    "line1\n\"quoted\"\t\\slash",
                )
                self.assertIsNone(reopened.get("temp"))

    def test_recovers_past_truncated_trailing_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            wal_path = Path(tmp_dir) / "crash.wal"

            with WALKeyValueStore(wal_path) as store:
                store.set("k1", "v1")
                store.set("k2", "v2")

            # Simulate a process crash mid-write by appending an incomplete record
            with wal_path.open("ab") as fh:
                fh.write(b'{"op": "set", "key": "k3", "val')

            with WALKeyValueStore(wal_path) as recovered:
                self.assertEqual(recovered.get("k1"), "v1")
                self.assertEqual(recovered.get("k2"), "v2")
                self.assertIsNone(recovered.get("k3"))
                self.assertEqual(len(recovered), 2)

                # Store must remain writable after recovering from a torn tail
                recovered.set("k3", "v3_clean")

            with WALKeyValueStore(wal_path) as reopened:
                self.assertEqual(reopened.get("k1"), "v1")
                self.assertEqual(reopened.get("k2"), "v2")
                self.assertEqual(reopened.get("k3"), "v3_clean")

    def test_compaction_shrinks_wal_and_preserves_live_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            wal_path = Path(tmp_dir) / "compact.wal"

            with WALKeyValueStore(wal_path) as store:
                for i in range(200):
                    store.set("hot_key", f"payload-{i}-" + ("x" * 40))
                for i in range(50):
                    store.set(f"ephemeral-{i}", "y" * 50)
                    store.delete(f"ephemeral-{i}")
                store.set("keep", "alive")

                size_before = wal_path.stat().st_size
                store.compact()
                size_after = wal_path.stat().st_size

                self.assertLess(size_after, size_before // 4)
                self.assertEqual(len(store), 2)

                # Writes after compaction must persist normally
                store.set("post_compact", "ok")

            with WALKeyValueStore(wal_path) as reopened:
                self.assertEqual(len(reopened), 3)
                self.assertEqual(
                    reopened.get("hot_key"),
                    "payload-199-" + ("x" * 40),
                )
                self.assertEqual(reopened.get("keep"), "alive")
                self.assertEqual(reopened.get("post_compact"), "ok")
                self.assertIsNone(reopened.get("ephemeral-0"))


if __name__ == "__main__":
    unittest.main()
