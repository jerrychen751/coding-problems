# Session Load Balancer - Interviewer Spec

- **Source:** `lld/systems/session_load_balancer.py`
- **Round Type & Target Bar:** LLD / OOP + Data Structures (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Fixed set of servers configured at construction, `add_session(session_id)`, `remove_session(session_id)`, `get_sessions()`, strict balance invariant (session counts of any two servers differ by at most 1 after every call), minimal single-session rebalancing on removal when needed, and O(1) time optimization follow-up.
- **Out of scope:** Dynamic server addition/removal (kept for mid-round wrench), network routing or session serialization, session TTL/expiration, weighted server capacities, and persistent storage.

## Opening Prompt (Given Upfront)

Design a `ServerManager` that manages user sessions across a fixed cluster of servers. Implement:
- `ServerManager(servers: list[str])` initialized with unique server IDs, each starting empty.
- `add_session(session_id)` assigning the session to a server holding the fewest sessions, raising `ValueError` if the session already exists.
- `remove_session(session_id)` ending the session and freeing its place, raising `ValueError` if the session does not exist.
- `get_sessions()` returning a mapping from each active session ID to its assigned server ID.

After every call, the session counts of any two servers must differ by at most 1. If a removal breaks that rule, move one session from a server with the most sessions to the server that lost one. Follow-up: can `add_session` and `remove_session` each run in O(1) time?

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Servers:** Servers are identified by unique non-empty strings passed at construction. The server list is non-empty and never changes after construction.
  - **Sessions:** Each active session is identified by a unique non-empty string `session_id` and belongs to exactly one server at a time.
  - **Session payload:** Only the `session_id` to `server_id` assignment matters; no extra session metadata is needed.
- **Core Business Rules & Limits**
  - **Balance invariant:** After every `add_session` and `remove_session`, `max_load - min_load <= 1` across all servers in the cluster.
  - **Tie-breaking on add:** When multiple servers share the minimum session count, any of those least-loaded servers may be chosen.
  - **Rebalancing on remove:** Only migrate a session when removing `session_id` would otherwise make `max_load - min_load == 2`. In that case, move exactly one session from any server holding `max_load` sessions to the server that just dropped to `min_load` (never move more than one session).
  - **Session choice during migration:** Any active session currently on a maximally loaded server may be moved; no FIFO or deterministic ordering is required.
  - **Reusing a removed session ID:** Once `remove_session(sid)` succeeds, `sid` is no longer active and may be added again in a later `add_session(sid)` call.
- **Exact Boundaries & Edge Cases**
  - **Single server cluster:** With 1 server, all sessions go to that server, and removals never trigger rebalancing.
  - **Zero active sessions:** `get_sessions()` returns an empty mapping; removing any session raises `ValueError`.
  - **Invalid constructor input:** Reject an empty `servers` list or duplicate server IDs in `servers` with `ValueError`.
  - **Duplicate add / missing remove:** `add_session` with an active `session_id` raises `ValueError` without altering state; `remove_session` with an inactive or unknown `session_id` raises `ValueError` without altering state.
  - **Removing the only session on a server when others have 1:** If loads are `(1, 1, 1)` and a session is removed leaving `(1, 1, 0)`, `max - min == 1`, so no session should move.
- **API, Return Values & Error Contracts**
  - **Signatures:** `ServerManager(servers: list[str])`, `add_session(session_id: str) -> None` (or returning the assigned `server_id` if clearly stated; default `None`), `remove_session(session_id: str) -> None`, `get_sessions() -> dict[str, str]`.
  - **Return isolation:** `get_sessions()` must return a copy (or read-only view) so caller mutations do not corrupt internal manager state.
  - **Error contract:** Raise `ValueError` on duplicate `add_session`, nonexistent `remove_session`, or invalid constructor arguments.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time:** No wall-clock or expiration semantics.
  - **Concurrency:** Single-threaded baseline is fine first; be prepared to discuss how to make operations thread-safe if called concurrently.
- **Scale & Non-Functional Targets**
  - **Cluster & session scale:** Up to 100,000 servers and 1,000,000 active sessions.
  - **Complexity target:** Aim for O(1) average time per `add_session` and `remove_session`, O(S + N) space where S is active sessions and N is servers, and O(S) for `get_sessions()`.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Tracking min/max loaded servers:** Scanning all servers vs. maintaining load buckets vs. maintaining a partitioned server list around the current floor load, and how each behaves on remove + rebalance.
- **Choosing which session to migrate:** Arbitrary O(1) pick vs. deterministic ordering (e.g., oldest/newest), and what extra bookkeeping deterministic ordering costs.
- **Handling `get_sessions()` safely:** Returning a defensive copy in O(S) vs. returning a live mapping, and the tradeoff between safety and read cost.
- **Thread safety:** Coarse lock around all mutating calls vs. whether finer locking is even viable given the global `max - min <= 1` invariant.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Dynamic server scaling (`add_server` / `remove_server`):** Allow adding a new empty server or draining and removing an existing server while re-establishing `max_load - min_load <= 1` with the minimum number of session migrations. Ask what breaks in their O(1) invariant and how many migrations are required.
- **Pinned / sticky sessions:** Some sessions are marked `pinned=True` and must never be migrated during rebalancing (though they still count toward server load). Ask how they pick a movable session and what happens if all maximally loaded servers hold only pinned sessions.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** How many distinct load values can exist across all servers at any point while the invariant holds?
- **Level 2 (Constraint or property reminder):** Because every server has load either `k` or `k + 1`, when a removal drops a server from `k` to `k - 1` while another server still has `k + 1`, you only ever need to find one server with load `k + 1` and move one session from it. Why does your current lookup take more than O(1)?
- **Level 3 (Conceptual pivot):** Group servers by their current session count (there are at most two non-empty load levels at rest, and transiently three during a removal) and keep each server's own sessions directly accessible so you can pop one session without scanning.
- **Level 4 (Direct rescue):** Maintain four O(1) mappings: `session -> server`, `server -> set of sessions`, `server -> load` (or implicit via the set length), and `load -> set of servers` (with at most 2-3 keys); on `add_session` pop from the min-load key, and on `remove_session` if 3 load keys appear, pop one server from `max_load`, move one of its sessions to the `min_load` server, and place both in the middle load key.

## Optimal Clarifying Questions (Candidate Checklist)

- **Tie-breaking & migration choice:** "When multiple servers share the minimum load on `add_session`, or multiple sessions live on a maximally loaded server during rebalancing, can we pick any valid one?" (Default: yes, arbitrary tie-breaking enables O(1) set pops.)
- **Minimal migration rule:** "Should `remove_session` migrate a session ONLY when `max_load - min_load` would become `2`, and move at most one session?" (Default: yes, never migrate when `max - min <= 1`.)
- **Session ID reuse & invalid inputs:** "Can a removed `session_id` be re-added later, and should empty/duplicate `servers` in `__init__` or duplicate `add_session`/unknown `remove_session` raise `ValueError`?" (Default: yes to all.)
- **Return isolation on `get_sessions()`:** "Should `get_sessions()` return a defensive copy so caller edits cannot corrupt internal state?" (Default: yes, `dict(self._session_to_server)`.)
- **Scale & target complexity:** "Should we aim directly for O(1) average time on `add_session` and `remove_session` for up to 100k servers and 1M sessions?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ServerManager (1)
  -> _session_to_server: dict[str, str]          (session_id -> server_id)
  -> _server_to_sessions: dict[str, set[str]]    (server_id -> active session_ids)
  -> _load_to_servers: dict[int, set[str]]       (load_count -> server_ids; at most 2 keys at rest)
  -> _min_load: int                              (tracked floor load; max_load is _min_load or _min_load + 1)
  -> _lock: threading.Lock                       (optional for thread-safe variant)
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Skip heaps and balanced BSTs:** A min-heap + max-heap with lazy deletion takes O(log N) and adds complex stale-entry cleanup. Because the balance invariant guarantees at most 2 distinct load values `{k, k + 1}` at rest (and transiently `{k - 1, k, k + 1}` during removal), a tiny `dict[int, set[str]]` with `<= 3` keys gives true O(1) time in ~45 lines!
- **Improve on `lld/systems/session_load_balancer.py` subtle bugs:** In the repo's practice draft (`lld/systems/session_load_balancer.py`), two small bugs should be fixed in the ground truth: (1) `get_sessions()` returns `self.session_to_server` directly instead of a defensive copy, (2) `__init__` does not reject empty or duplicate `servers`, and (3) `remove_session` removes `session_id` from `server_to_sessions[server_id]` at the end instead of computing `old_load = len(server_to_sessions[server_id])` directly in O(1) without looping over buckets.
- **No unnecessary wrapper classes:** Servers and sessions have no extra metadata or behavior beyond IDs, so plain strings inside cohesive dicts keep memory overhead minimal for 1M sessions.

### Data Structures, Invariants & Complexity

- **Four O(1) state invariants (after every public call):**
  - `_session_to_server[sid] == srv` iff `sid in _server_to_sessions[srv]`.
  - Every server `srv` appears in `_load_to_servers[len(_server_to_sessions[srv])]` and nowhere else.
  - Every key in `_load_to_servers` maps to a non-empty `set[str]`.
  - `max(_load_to_servers) - min(_load_to_servers) <= 1` (at most 2 keys at rest).
- **Rebalancing algebra on `remove_session`:** Suppose `srv` drops from `old_load` to `old_load - 1`. If `old_load + 1` still exists in `_load_to_servers`, we have spread `2`: pop one `donor` from `old_load + 1`, pop one `moved_sid` from `_server_to_sessions[donor]`, move `moved_sid` to `srv`, and place both `donor` and `srv` in bucket `old_load`. Spread returns to `<= 1` with exactly one session migration!
- **Complexity:** `add_session` O(1) average; `remove_session` O(1) average; `get_sessions` O(S) copy; Space O(N + S).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
import threading


class ServerManager:
    def __init__(self, servers: list[str]) -> None:
        if not servers or len(set(servers)) != len(servers) or any(not s for s in servers):
            raise ValueError("servers must be a non-empty list of unique non-empty IDs")
        self._lock = threading.Lock()
        self._session_to_server: dict[str, str] = {}
        self._server_to_sessions: dict[str, set[str]] = {s: set() for s in servers}
        self._load_to_servers: dict[int, set[str]] = {0: set(servers)}

    def add_session(self, session_id: str) -> None:
        if not session_id:
            raise ValueError("session_id must be non-empty")
        with self._lock:
            if session_id in self._session_to_server:
                raise ValueError(f"Session already exists: {session_id}")
            min_load = min(self._load_to_servers)
            server_id = self._load_to_servers[min_load].pop()
            if not self._load_to_servers[min_load]:
                del self._load_to_servers[min_load]
            self._load_to_servers.setdefault(min_load + 1, set()).add(server_id)
            self._session_to_server[session_id] = server_id
            self._server_to_sessions[server_id].add(session_id)

    def remove_session(self, session_id: str) -> None:
        with self._lock:
            server_id = self._session_to_server.pop(session_id, None)
            if server_id is None:
                raise ValueError(f"Session does not exist: {session_id}")
            old_load = len(self._server_to_sessions[server_id])
            self._server_to_sessions[server_id].remove(session_id)
            self._load_to_servers[old_load].remove(server_id)
            if not self._load_to_servers[old_load]:
                del self._load_to_servers[old_load]
            new_load = old_load - 1
            if old_load + 1 in self._load_to_servers:
                donor = self._load_to_servers[old_load + 1].pop()
                if not self._load_to_servers[old_load + 1]:
                    del self._load_to_servers[old_load + 1]
                moved = self._server_to_sessions[donor].pop()
                self._server_to_sessions[server_id].add(moved)
                self._session_to_server[moved] = server_id
                self._load_to_servers.setdefault(old_load, set()).update((donor, server_id))
            else:
                self._load_to_servers.setdefault(new_load, set()).add(server_id)

    def get_sessions(self) -> dict[str, str]:
        with self._lock:
            return dict(self._session_to_server)
```

### Must-Pass Verification & Edge-Case Tests

- **Minimal rebalance trigger:** Cluster `["s1", "s2", "s3"]` with loads `(2, 1, 1)` -> removing the session on `s2` drops `s2` to `0`, triggering exactly 1 migration from `s1` to `s2`, leaving loads `(1, 1, 1)`.
- **No unnecessary migration:** Loads `(1, 1, 1)` -> removing one session leaves `(1, 1, 0)` with zero other sessions moved.
- **Single-server cluster & session reuse:** 1-server cluster adds 5 sessions, removes `"a"`, re-adds `"a"` -> succeeds cleanly with zero rebalancing.
- **Error & read isolation:** Empty/duplicate `servers`, duplicate `add_session`, unknown `remove_session` all raise `ValueError` without mutating state; mutating the dict from `get_sessions()` leaves internal state intact.
- **Randomized property fuzz test:** 10,000 random `add_session`/`remove_session` calls across 50 servers -> after every step verify `max_load - min_load <= 1`, exact session bijection, and zero empty load buckets.
