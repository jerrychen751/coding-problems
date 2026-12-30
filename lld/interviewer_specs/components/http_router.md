# HTTP / URL Path Router - Interviewer Spec

- **Source:** lld/components/todo_http_router.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Method-aware HTTP URL path router supporting static segments, named single-segment parameters (`:name`), and trailing catch-all wildcards (`*name`).
  - Deterministic precedence (`static > :param > *wildcard`) with backtracking when a higher-precedence prefix fails deeper in the path.
  - Trailing-slash normalization, method normalization, and duplicate/conflicting route rejection.
  - Operations: `add_route(method, pattern, handler)` and `match_route(method, path)`.
- **Out of scope:**
  - Query string parsing, regex segment constraints, 405 Method Not Allowed detection, radix-tree path compression, and middleware chains (save last three for follow-up wrenches).
  - HTTP server/socket handling or handler execution.

## Opening Prompt (Given Upfront)

Design and implement an in-memory HTTP URL path router that maps an HTTP method and request path to a registered handler string plus any extracted path parameters. Routes can contain static segments, named single-segment parameters, and trailing catch-all wildcards, and more specific routes should take precedence over less specific ones. Clarify syntax rules, normalization, conflicts, and matching edge cases before designing your router.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Each registered route consists of an HTTP `method: str`, a URL `pattern: str`, and a `handler: str` identifier.
  - Matching returns a frozen dataclass `RouteMatch(handler: str, params: dict[str, str])`, or `None` if no route matches.
  - Routes are isolated per HTTP method (the same path pattern can be registered for both `GET` and `POST` with different handlers).
- **Core Business Rules & Limits**
  - HTTP methods are case-insensitive and normalized to uppercase (e.g., `"get"` and `"GET"` refer to the same method).
  - Segment types in route patterns:
    - Static segment: literal text (e.g., `"users"`, `"profile"`).
    - Parameter segment: `":name"` matches any single non-empty path segment and captures `{name: segment_value}`.
    - Wildcard segment: `"*name"` is allowed ONLY as the final segment and matches one or more remaining path segments joined by `"/"` (e.g., `"/files/*filepath"` matches `"/files/a/b.txt"` with `{"filepath": "a/b.txt"}`, and does NOT match `"/files"`).
  - Trailing slash normalization: non-root trailing slashes are stripped on both registration and matching (`"/users/"` equals `"/users"`), while root `"/"` remains `"/"`.
  - Precedence at each segment level: `static > :param > *wildcard`.
  - Backtracking is required: if a higher-precedence branch matches an earlier segment but fails to match deeper segments, the router must backtrack and try lower-precedence branches (e.g., with `"/users/new/details"` and `"/users/:id/posts"` registered, matching `"/users/new/posts"` must resolve to `"/users/:id/posts"` with `{"id": "new"}`).
- **Exact Boundaries & Edge Cases**
  - `add_route` raises `ValueError` for:
    - Empty or whitespace-only `method`.
    - `pattern` not starting with `"/"`.
    - Empty parameter name (`":"`) or empty wildcard name (`"*"`).
    - Wildcard segment `"*name"` appearing anywhere other than the final segment (e.g., `"/files/*path/meta"`).
    - Registering a duplicate route or a conflicting route under the same HTTP method (for example, `"/users/:id"` and `"/users/:user_id"` conflict at the same parameter slot, or registering `"/users"` and `"/users/"` under the same method).
  - `match_route` returns `None` (does NOT raise) if `path` does not start with `"/"`, if the HTTP method has no registered routes, or if no pattern matches.
  - Wildcard does NOT match zero segments: `"/files/*filepath"` returns `None` for `"/files"` and `"/files/"`.
  - Multiple parameters in a single route (e.g., `"/users/:user_id/posts/:post_id"`) capture all parameter pairs in `params`; static-only routes (including root `"/"`) return `params={}`.
  - Backtracking must not leak partial parameter captures from a failed branch into the winning match's `params` dict.
- **API, Return Values & Error Contracts**
  - `RouteMatch(handler: str, params: dict[str, str])`: frozen dataclass.
  - `HttpRouter()`: creates an empty router.
  - `add_route(method: str, pattern: str, handler: str) -> None`: validates and registers route; raises `ValueError` on invalid input or conflict.
  - `match_route(method: str, path: str) -> RouteMatch | None`: normalizes method and trailing slash; returns `RouteMatch` or `None`.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no clock or persistence.
  - Single-threaded baseline; routes are typically registered at startup and matched many times.
- **Scale & Non-Functional Targets**
  - Route matching should scale with the number of path segments (depth), not linearly with the total number of registered routes.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Route index structure:** If asked whether to use a per-method segment trie, a compressed radix tree, or compiled regexes, bounce back: ask how each handles precedence (`static > :param > *wildcard`), conflict detection, backtracking, and lookup complexity.
- **Parameter conflict semantics:** If asked whether `"/users/:id/posts"` and `"/users/:uid/comments"` should conflict because the parameter name differs at the same segment depth, bounce back and ask what tradeoffs exist between a single param child per node vs. allowing multiple param names (noting that `"/users/:id"` and `"/users/:uid"` with the same structure definitely conflict).
- **Normalizing consecutive slashes or query strings:** If asked about `"//"` or `"?foo=bar"`, confirm query strings are out of scope for the baseline and ask how they would cleanly split and normalize `"/"` vs. `"/users/"`.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (405 Method Not Allowed & Radix Compression):** "When `match_route('DELETE', '/users/42')` fails because `/users/:id` exists for `GET` and `POST`, callers want a 405-style list of allowed methods. Separately, how would you compress long static chains like `/api/v1/internal/health` into a radix tree?"
- **Wrench 2 (Prefix middleware chains):** "We want `add_middleware(prefix, middleware_fn)` so matching `/api/v1/users/42` returns middleware attached to `/`, `/api`, and `/api/v1` in outermost-to-innermost order. How do you attach and collect middleware cleanly alongside backtracking?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace matching `GET /users/new/posts` when both `GET /users/new/details` and `GET /users/:id/posts` are registered. Does a greedy choice at segment `new` miss the valid match?"
- **Level 2 (Constraint/Property):** "At any segment position, you may have up to three kinds of transitions (exact static match, parameter match, catch-all wildcard), and trying them in strict priority order requires unwinding captured params if a deeper subtree fails."
- **Level 3 (Conceptual Pivot):** "Index routes per HTTP method in a segment tree where each node tracks static children, a single parameter child (making `:id` vs `:uid` conflict detection immediate), and a terminal wildcard child; use recursive DFS trying static -> param -> wildcard."
- **Level 4 (Direct Rescue):** "Store `dict[str, _Node]` keyed by uppercase method. Each `_Node` holds `static: dict[str, _Node]`, `param_name: str | None`, `param_child: _Node | None`, `wildcard_name: str | None`, `wildcard_handler: str | None`, and `handler: str | None`. Split normalized paths into segments (`'/' -> []`), reject conflicting handlers or mismatched `param_name`/`wildcard_name` on `add_route`, and run recursive DFS in `match_route` returning a fresh `params` dict only when a branch succeeds."

## Optimal Clarifying Questions (Candidate Checklist)

- **Segment precedence and backtracking:** "At each path segment, does `static > :param > *wildcard` hold, and must we backtrack when a higher-precedence static branch fails deeper down?" (Default: yes, try static -> param -> wildcard with backtracking.)
- **Wildcard matching rules:** "Is `*name` allowed only as the final segment, and does it require at least one segment rather than matching zero segments?" (Default: yes, final segment only and matches one or more segments joined by `"/"`.)
- **Normalization rules:** "Are HTTP methods case-insensitive, and should non-root trailing slashes (`"/users/"`) normalize to `"/users"` on both registration and matching?" (Default: yes, uppercase methods and strip non-root trailing `"/"`.)
- **Conflict detection:** "Should duplicate routes or differing parameter names at the same level (like `"/users/:id"` vs. `"/users/:uid"`) under the same method raise `ValueError`?" (Default: yes, while identical paths under different HTTP methods remain independent.)
- **Invalid path behavior on `match_route` vs. `add_route`:** "Should malformed inputs raise `ValueError` on `add_route`, while `match_route` returns `None` for non-slash paths or unknown methods?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
RouteMatch (frozen dataclass)
  - handler: str
  - params: dict[str, str]

_TrieNode (internal node)
  - static: dict[str, _TrieNode]
  - param_name: str | None
  - param_child: _TrieNode | None
  - wildcard_name: str | None
  - wildcard_handler: str | None
  - handler: str | None

HttpRouter
  - _roots: dict[str, _TrieNode]   (UPPERCASE HTTP method -> root _TrieNode)
  --------------------------------
  + add_route(method, pattern, handler) -> None
  + match_route(method, path) -> RouteMatch | None
  - _split_path(path) -> list[str]
  - _dfs(node, segments, idx, params) -> RouteMatch | None
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- A per-method segment trie with a single `param_child` slot per node makes `:id` vs. `:uid` conflict detection immediate and keeps DFS backtracking clean in ~65 lines.
- Avoid compiling full-route regex lists (which scan O(R) routes and get precedence wrong) and skip radix-tree edge compression, middleware pipelines, and 405 reporting until the follow-up wrenches.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_roots: dict[str, _TrieNode]` keyed by uppercase HTTP method; each `_TrieNode` separates static children, one optional parameter child (`param_name`, `param_child`), one terminal wildcard (`wildcard_name`, `wildcard_handler`), and an exact terminal `handler`.
- **Invariants:** Non-root trailing `"/"` is stripped before splitting (`"/" -> []`); wildcards never appear before the last segment; `add_route` never partially mutates the trie on invalid patterns (validate all segments before inserting); failed DFS branches undo any captured parameter before backtracking.
- **Thread safety:** Single-threaded baseline; once routes are registered at startup, `match_route` is read-only and safe across reader threads.
- **Complexity:** `add_route` is O(L) in segment count; `match_route` is O(L) on unambiguous routes (bounded by DFS backtracking across param/wildcard fallbacks at depth L); space is O(total segments across registered routes).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RouteMatch:
    handler: str
    params: dict[str, str]


@dataclass
class _TrieNode:
    static: dict[str, _TrieNode] = field(default_factory=dict)
    param_name: str | None = None
    param_child: _TrieNode | None = None
    wildcard_name: str | None = None
    wildcard_handler: str | None = None
    handler: str | None = None


class HttpRouter:
    def __init__(self) -> None:
        self._roots: dict[str, _TrieNode] = {}

    @staticmethod
    def _split_path(path: str) -> list[str]:
        normalized = path[:-1] if len(path) > 1 and path.endswith("/") else path
        return [] if normalized == "/" else normalized[1:].split("/")

    def add_route(self, method: str, pattern: str, handler: str) -> None:
        norm_method = method.strip().upper()
        if not norm_method or not pattern.startswith("/"):
            raise ValueError("method must be non-empty and pattern must start with '/'")
        segments = self._split_path(pattern)
        for i, seg in enumerate(segments):
            if seg.startswith(":") and len(seg) == 1:
                raise ValueError("parameter name cannot be empty")
            if seg.startswith("*"):
                if len(seg) == 1 or i != len(segments) - 1:
                    raise ValueError("wildcard must be non-empty and final segment")
        node = self._roots.setdefault(norm_method, _TrieNode())
        for seg in segments:
            if seg.startswith("*"):
                if node.wildcard_handler is not None:
                    raise ValueError("conflicting wildcard route")
                node.wildcard_name, node.wildcard_handler = seg[1:], handler
                return
            if seg.startswith(":"):
                name = seg[1:]
                if node.param_child is None:
                    node.param_name, node.param_child = name, _TrieNode()
                elif node.param_name != name:
                    raise ValueError("conflicting parameter name")
                node = node.param_child
            else:
                node = node.static.setdefault(seg, _TrieNode())
        if node.handler is not None:
            raise ValueError("duplicate route")
        node.handler = handler

    def match_route(self, method: str, path: str) -> RouteMatch | None:
        if not path.startswith("/"):
            return None
        root = self._roots.get(method.strip().upper())
        if root is None:
            return None
        return self._dfs(root, self._split_path(path), 0, {})

    def _dfs(
        self, node: _TrieNode, segments: list[str], idx: int, params: dict[str, str]
    ) -> RouteMatch | None:
        if idx == len(segments):
            return None if node.handler is None else RouteMatch(node.handler, dict(params))
        seg = segments[idx]
        if seg in node.static:
            found = self._dfs(node.static[seg], segments, idx + 1, params)
            if found is not None:
                return found
        if node.param_child is not None and node.param_name is not None:
            params[node.param_name] = seg
            found = self._dfs(node.param_child, segments, idx + 1, params)
            del params[node.param_name]
            if found is not None:
                return found
        if node.wildcard_handler is not None and node.wildcard_name is not None:
            captured = dict(params)
            captured[node.wildcard_name] = "/".join(segments[idx:])
            return RouteMatch(node.wildcard_handler, captured)
        return None
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_http_router`.
- **Validation and conflict detection:** Empty method, non-`/` pattern, empty `:` or `*`, mid-path wildcard `"/files/*path/meta"`, duplicate route, and `:id` vs `:uid` conflict all raise `ValueError`; same path under `GET` and `POST` both succeed.
- **Root, trailing slash, and multi-params:** `"/"`, `"/users/"` vs `"/users"`, and `"/users/:user_id/posts/:post_id"` match with exact extracted params; missing methods or non-`/` paths return `None`.
- **Strict precedence:** `"/files/public"` beats `"/files/:bucket"`, which beats `"/files/*filepath"`.
- **Wildcard non-empty rule:** `"/files/*filepath"` matches `"/files/a/b/c.txt"` (`{"filepath": "a/b/c.txt"}`) and returns `None` for `"/files"`.
- **Backtracking without param leakage:** With `"/users/new/details"` and `"/users/:id/posts"`, matching `"/users/new/posts"` backtracks from static `"new"` to `":id"` and returns `{"id": "new"}`.
