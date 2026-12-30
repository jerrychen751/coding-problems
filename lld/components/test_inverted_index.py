from __future__ import annotations

import math
import unittest

if __package__:
    try:
        from .inverted_index import InvertedIndex  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.inverted_index":
            raise
        from .todo_inverted_index import InvertedIndex  # pyright: ignore[reportMissingImports]
else:
    try:
        from inverted_index import InvertedIndex  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "inverted_index":
            raise
        from todo_inverted_index import InvertedIndex  # pyright: ignore[reportMissingImports]


class TestInvertedIndex(unittest.TestCase):
    def test_validation_and_empty_queries(self) -> None:
        idx = InvertedIndex()
        self.assertEqual(len(idx), 0)

        with self.assertRaises(ValueError):
            idx.add_document("", "hello")
        with self.assertRaises(ValueError):
            idx.search_ranked("hello", limit=0)

        idx.add_document("d1", "hello world")
        self.assertEqual(idx.search_all("!!!"), [])
        self.assertEqual(idx.search_any("   "), [])
        self.assertEqual(idx.search_phrase("---"), [])
        self.assertEqual(idx.search_ranked("..."), [])

    def test_boolean_and_phrase_queries(self) -> None:
        idx = InvertedIndex()
        idx.add_document("d1", "Distributed systems use consistent hashing.")
        idx.add_document("d2", "Hashing makes distributed caching fast.")
        idx.add_document("d3", "Consistent hashing balances load in distributed systems.")
        idx.add_document("d4", "To be, or not to be: that is the question.")

        self.assertEqual(idx.search_all("distributed hashing"), ["d1", "d2", "d3"])
        self.assertEqual(idx.search_all("consistent systems"), ["d1", "d3"])
        self.assertEqual(idx.search_any("fast question"), ["d2", "d4"])

        self.assertEqual(idx.search_phrase("consistent hashing"), ["d1", "d3"])
        self.assertEqual(idx.search_phrase("distributed systems"), ["d1", "d3"])
        self.assertEqual(idx.search_phrase("hashing distributed"), [])
        self.assertEqual(idx.search_phrase("to be or not to be"), ["d4"])

    def test_update_and_delete_remove_stale_postings(self) -> None:
        idx = InvertedIndex()
        idx.add_document("d1", "alpha beta gamma")
        idx.add_document("d2", "beta delta")
        self.assertEqual(len(idx), 2)

        idx.add_document("d1", "delta epsilon")
        self.assertEqual(len(idx), 2)
        self.assertEqual(idx.search_any("alpha"), [])
        self.assertEqual(idx.search_phrase("alpha beta"), [])
        self.assertEqual(idx.search_all("delta"), ["d1", "d2"])
        self.assertEqual(idx.search_phrase("delta epsilon"), ["d1"])

        self.assertTrue(idx.delete_document("d1"))
        self.assertFalse(idx.delete_document("d1"))
        self.assertEqual(len(idx), 1)
        self.assertEqual(idx.search_any("epsilon"), [])
        self.assertEqual(idx.search_all("delta"), ["d2"])

    def test_tfidf_ranked_search(self) -> None:
        idx = InvertedIndex()
        idx.add_document("d1", "cache cache lru")
        idx.add_document("d2", "cache ttl eviction")
        idx.add_document("d3", "load balancer routing")

        hits = idx.search_ranked("cache lru", limit=2)
        self.assertEqual([h.doc_id for h in hits], ["d1", "d2"])

        # Verify exact TF-IDF score for d1: N=3, df(cache)=2, df(lru)=1
        idf_cache = math.log((1 + 3) / (1 + 2)) + 1.0
        idf_lru = math.log((1 + 3) / (1 + 1)) + 1.0
        expected_d1 = (2 / 3) * idf_cache + (1 / 3) * idf_lru
        expected_d2 = (1 / 3) * idf_cache
        self.assertAlmostEqual(hits[0].score, expected_d1, places=6)
        self.assertAlmostEqual(hits[1].score, expected_d2, places=6)

        # Tie-breaking by ascending doc_id
        idx_tie = InvertedIndex()
        idx_tie.add_document("b", "redis cache")
        idx_tie.add_document("a", "redis cache")
        tied_hits = idx_tie.search_ranked("redis")
        self.assertEqual([h.doc_id for h in tied_hits], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
