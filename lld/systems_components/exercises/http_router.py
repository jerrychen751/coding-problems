"""
HTTP / URL Path Router

Design a method-aware HTTP URL path router supporting static segments, named path
parameters, and trailing catch-all wildcards with deterministic precedence.

Public API:

- RouteMatch(handler: str, params: dict[str, str]): frozen dataclass returned on match.
- HttpRouter(): creates an empty router.
- add_route(method: str, pattern: str, handler: str) -> None:
  - Normalizes method to uppercase; raises ValueError if method is empty/whitespace.
  - pattern must start with "/"; raises ValueError otherwise.
  - Segment syntax:
    - Static segment: literal text (e.g., "users", "profile").
    - Parameter segment: ":name" matching any single non-empty path segment and
      capturing {name: segment_value}. Raises ValueError if name is empty (":").
    - Wildcard segment: "*name" allowed ONLY as the final segment, matching one or
      more remaining path segments joined by "/" (e.g., "/files/*filepath" matches
      "/files/a/b.txt" with {"filepath": "a/b.txt"}, and does NOT match "/files").
      Raises ValueError if "*name" is not the final segment or name is empty ("*").
  - Trailing slash normalization: "/users/" is equivalent to "/users", while root "/"
    remains "/".
  - Raises ValueError if an identical or conflicting route is already registered for
    the same HTTP method (for example, "/users/:id" and "/users/:user_id" conflict).
- match_route(method: str, path: str) -> RouteMatch | None:
  - Normalizes method to uppercase and normalizes a non-root trailing slash on path.
  - Returns None if path does not start with "/" or no route matches.
  - Precedence at each segment: static > :param > *wildcard.
  - Backtracks if a higher-precedence branch fails to match deeper segments (e.g., if
    "/users/new/details" and "/users/:id/posts" are both registered, matching
    "/users/new/posts" must resolve to "/users/:id/posts" with {"id": "new"}).

Follow-up Extensions:

1. Return 405-style allowed methods when a path matches another HTTP method.
2. Compress single-child static chains into a radix tree.
3. Attach prefix middleware chains executed in outermost-to-innermost order.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RouteMatch:
    handler: str
    params: dict[str, str]


class HttpRouter:
    def __init__(self) -> None:
        raise NotImplementedError

    def add_route(self, method: str, pattern: str, handler: str) -> None:
        raise NotImplementedError

    def match_route(self, method: str, path: str) -> RouteMatch | None:
        raise NotImplementedError
