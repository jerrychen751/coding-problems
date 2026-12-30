from __future__ import annotations

import argparse
from pathlib import Path
import sys
import unittest

EXERCISES: tuple[str, ...] = (
    "lru_cache",
    "lfu_cache",
    "ttl_cache",
    "token_bucket_rate_limiter",
    "sliding_window_rate_limiter",
    "load_balancer",
    "consistent_hash_ring",
    "http_router",
    "circuit_breaker",
    "idempotency_store",
    "pub_sub_broker",
    "delayed_task_scheduler",
    "visibility_task_queue",
    "transactional_kv_store",
    "wal_kv_store",
    "inverted_index",
    "bounded_blocking_queue",
    "thread_pool",
    "lease_lock_manager",
    "dag_task_executor",
)


def ensure_repo_on_path() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    repo_root_str = str(repo_root)
    if repo_root_str not in sys.path:
        sys.path.insert(0, repo_root_str)
    return repo_root


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run unittest suites for systems component exercises."
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all available exercise slugs.",
    )
    parser.add_argument(
        "slugs",
        nargs="*",
        help="Exercise slugs to test (omit to run all suites).",
    )
    return parser.parse_args(argv)


def load_suite(slugs: list[str]) -> unittest.TestSuite:
    loader = unittest.TestLoader()
    if not slugs:
        tests_dir = Path(__file__).resolve().parent
        return loader.discover(
            start_dir=str(tests_dir),
            pattern="test_*.py",
            top_level_dir=str(Path(__file__).resolve().parents[2]),
        )

    suite = unittest.TestSuite()
    for slug in slugs:
        module_name = f"lld.components.test_{slug}"
        suite.addTests(loader.loadTestsFromName(module_name))
    return suite


def main(argv: list[str] | None = None) -> int:
    ensure_repo_on_path()
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if args.list:
        for slug in EXERCISES:
            print(slug)
        return 0

    slugs: list[str] = list(args.slugs)
    unknown = [slug for slug in slugs if slug not in EXERCISES]
    if unknown:
        print(f"Unknown exercise slug(s): {', '.join(unknown)}", file=sys.stderr)
        print("Run with --list to see available slugs.", file=sys.stderr)
        return 2

    suite = load_suite(slugs)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
