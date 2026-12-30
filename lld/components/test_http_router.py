from __future__ import annotations

import unittest

if __package__:
    try:
        from .http_router import HttpRouter, RouteMatch  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.http_router":
            raise
        from .todo_http_router import HttpRouter, RouteMatch  # pyright: ignore[reportMissingImports]
else:
    try:
        from http_router import HttpRouter, RouteMatch  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError as exc:
        if exc.name != "http_router":
            raise
        from todo_http_router import HttpRouter, RouteMatch  # pyright: ignore[reportMissingImports]


class TestHttpRouter(unittest.TestCase):
    def test_validation_and_conflict_detection(self) -> None:
        router = HttpRouter()

        with self.assertRaises(ValueError):
            router.add_route("", "/users", "h")
        with self.assertRaises(ValueError):
            router.add_route("GET", "users", "h")
        with self.assertRaises(ValueError):
            router.add_route("GET", "/users/:", "h")
        with self.assertRaises(ValueError):
            router.add_route("GET", "/files/*", "h")
        with self.assertRaises(ValueError):
            router.add_route("GET", "/files/*path/meta", "h")

        router.add_route("get", "/users/:id", "get_user")
        with self.assertRaises(ValueError):
            router.add_route("GET", "/users/:id", "dup")
        with self.assertRaises(ValueError):
            router.add_route("GET", "/users/:uid", "param_conflict")

        # Same path under a different HTTP method is allowed
        router.add_route("POST", "/users/:id", "update_user")
        self.assertEqual(
            router.match_route("post", "/users/42"),
            RouteMatch(handler="update_user", params={"id": "42"}),
        )

    def test_root_trailing_slash_and_params(self) -> None:
        router = HttpRouter()
        router.add_route("GET", "/", "root")
        router.add_route("GET", "/users/", "list_users")
        router.add_route("GET", "/users/:user_id/posts/:post_id", "get_post")

        self.assertEqual(
            router.match_route("GET", "/"),
            RouteMatch(handler="root", params={}),
        )
        self.assertEqual(
            router.match_route("GET", "/users"),
            RouteMatch(handler="list_users", params={}),
        )
        self.assertEqual(
            router.match_route("GET", "/users/"),
            RouteMatch(handler="list_users", params={}),
        )
        self.assertEqual(
            router.match_route("GET", "/users/alice/posts/99/"),
            RouteMatch(
                handler="get_post",
                params={"user_id": "alice", "post_id": "99"},
            ),
        )
        self.assertIsNone(router.match_route("DELETE", "/users"))
        self.assertIsNone(router.match_route("GET", "users"))

    def test_precedence_and_backtracking(self) -> None:
        router = HttpRouter()
        router.add_route("GET", "/files/*filepath", "catch_all")
        router.add_route("GET", "/files/:bucket", "bucket")
        router.add_route("GET", "/files/public", "public_bucket")
        router.add_route("GET", "/users/new/details", "new_details")
        router.add_route("GET", "/users/:id/posts", "user_posts")

        self.assertEqual(
            router.match_route("GET", "/files/public"),
            RouteMatch(handler="public_bucket", params={}),
        )
        self.assertEqual(
            router.match_route("GET", "/files/private"),
            RouteMatch(handler="bucket", params={"bucket": "private"}),
        )
        self.assertEqual(
            router.match_route("GET", "/files/a/b/c.txt"),
            RouteMatch(handler="catch_all", params={"filepath": "a/b/c.txt"}),
        )
        self.assertIsNone(router.match_route("GET", "/files"))

        # Static prefix "new" has no "posts" child, so router must backtrack to ":id"
        self.assertEqual(
            router.match_route("GET", "/users/new/posts"),
            RouteMatch(handler="user_posts", params={"id": "new"}),
        )
        self.assertEqual(
            router.match_route("GET", "/users/new/details"),
            RouteMatch(handler="new_details", params={}),
        )


if __name__ == "__main__":
    unittest.main()
