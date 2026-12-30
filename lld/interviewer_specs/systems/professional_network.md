# Professional Network (LinkedIn) - Interviewer Spec

- **Source:** `lld/systems/todo_professional_network.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** User accounts and editable profiles, two-way connection requests (send, accept, decline, list connections), direct messaging between connections, job postings and applications, basic search across users and jobs, and in-memory notification recording.
- **Out of scope:** Password hashing/OAuth/JWT security plumbing, media file storage for profile photos, real-time WebSocket push infrastructure, ML-based search ranking, feed posts, and database sharding.

## Opening Prompt (Given Upfront)

Design an in-memory professional networking platform like LinkedIn. Users should be able to register, manage their professional profiles (headline, summary, experience, education, skills), send and respond to connection requests, exchange messages with their connections, post and apply to job listings, search for users, companies, and jobs, and receive notifications for key events under concurrent access.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **User vs. Employer:** Any registered user has a profile; an employer or recruiter can be modeled as a user associated with a company (or a company entity with poster users) who creates job postings.
  - **Profile fields:** A user profile holds display name, email, headline, summary, skills, and lists of experience and education entries; all profile fields except unique user ID and email are optional at creation and editable later.
  - **Connections:** Connections are undirected (mutual). Once accepted, both users appear in each other's connection list.
  - **Messages:** Direct 1-to-1 text messages between two connected users, with sender, recipient, body, and timestamp. Group threads are out of scope.
  - **Job postings:** A job posting belongs to a company/employer and includes title, description, required skills or requirements, location, and open/closed status.
- **Core Business Rules & Limits**
  - **Authentication scope:** In-memory registration with unique email and basic login/logout state is sufficient; treat credential checking as simple equality without building cryptographic auth.
  - **Connection request rules:** A user cannot connect with themselves, cannot send a duplicate pending request to the same user, and cannot send a request to someone already connected. Only the recipient can accept or decline a pending request.
  - **Messaging restriction:** Only mutually connected users may send messages to each other; non-connections are rejected.
  - **Job applications:** A user may apply at most once per open job posting. Users cannot apply to closed jobs or jobs they posted themselves (optional guard, state if enforcing).
  - **Notifications:** Record notification objects (recipient, event type, payload/message, timestamp, read flag) when a connection request arrives, a request is accepted, a message is received, or a relevant job event occurs.
  - **Search behavior:** Case-insensitive substring or token match on user names/headlines/skills, company names, and job titles/locations/descriptions. Simple deterministic ordering (such as exact match or newer first) is enough.
- **Exact Boundaries & Edge Cases**
  - **Simultaneous opposite requests:** If Alice sends a request to Bob while Bob already has a pending request to Alice, auto-accept the pending request into a mutual connection cleanly with no duplicate pending records.
  - **Re-sending after decline:** If Bob declines Alice's request, Alice may send a new request later (no permanent block in baseline).
  - **Already processed request:** Accepting or declining a request that is no longer pending (already accepted, declined, or nonexistent) fails cleanly.
  - **Empty inputs:** Reject empty message bodies, empty job titles, duplicate registration emails, or empty search queries (or return an empty list for blank search queries).
  - **Removing a connection:** Unfriending/disconnecting removes both sides symmetrically; past messages remain in history, while new messages are blocked.
- **API, Return Values & Error Contracts**
  - **Core operations:** Account/profile CRUD (`register`, `update_profile`), connections (`send_request`, `accept_request`, `decline_request`, `get_connections`), messaging (`send_message`, `get_inbox`, `get_sent`), jobs (`post_job`, `apply_job`, `get_applications`), search (`search_users`, `search_jobs`), and notifications (`get_notifications`).
  - **Return shapes:** Listing APIs return copies/snapshots (e.g., newest-first for inbox, sent messages, and notifications) so callers cannot mutate internal state.
  - **Error handling:** Raise explicit domain errors (`ValueError` / custom exceptions) for invalid IDs, unauthorized actions (messaging non-connections, wrong user accepting a request), and duplicate applications or emails.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service; no external database or message broker.
  - **Time:** Inject a clock or accept timestamps for deterministic ordering of messages, job postings, and notifications.
  - **Concurrency:** Multiple threads may accept requests, send messages, and apply to jobs concurrently. Prevent duplicate connections, duplicate job applications, and inconsistent half-added connection edges.
- **Scale & Non-Functional Targets**
  - **Target scale for in-memory prototype:** Up to ~100,000 users, ~1M connection edges, ~50,000 job postings.
  - **Performance target:** Connection checks, inbox retrieval, and duplicate-application checks should be fast without scanning all users or all messages globally; basic search can stay linear or lightly indexed within the 45-minute window.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Service decomposition:** One monolithic platform manager vs. separate domain services (User/Profile, Connection, Messaging, Job, Search, Notification) and how they coordinate without circular dependencies.
- **Notification delivery coupling:** Calling notification creation synchronously inside each action vs. decoupling via event subscription, and the tradeoff for testability and error handling.
- **Search indexing vs. scan:** Maintaining inverted keyword indexes on writes vs. filtering entities on reads, given the interview time budget and expected read/write ratio.
- **Message storage orientation:** Storing messages in a shared conversation thread vs. separate per-user inbox and sent collections.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **2nd-degree connection search & mutual connections:** Product now wants `get_mutual_connections(user_a, user_b)` and user search results boosted when the candidate is a 1st- or 2nd-degree connection of the searcher. Ask what changes in their data access and complexity.
- **Blocking & privacy controls:** Add user blocking: a blocked user cannot send connection requests, message, view the blocker's profile, or see the blocker in search results, and blocking automatically tears down any existing connection or pending request. Ask how cleanly their design enforces this across modules.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if Alice and Bob send connection requests to each other at nearly the same time, or if Alice calls `accept_request` twice concurrently?
- **Level 2 (Constraint or property reminder):** Every domain here - profiles, connections, messaging, jobs, notifications - has different invariants. Which workflows depend on each other, and which ones only need read access to another module?
- **Level 3 (Conceptual pivot):** Separate core domain services (users, connections, messaging, jobs, notifications) behind small interfaces, and guard state transitions like connection acceptance and job applications with explicit status checks before mutating both sides.
- **Level 4 (Direct rescue):** Keep a thin facade coordinating separate in-memory repositories/services (`UserService`, `ConnectionService`, `MessagingService`, `JobService`, `NotificationService`), validate mutual connection state inside `MessagingService`, and serialize per-request/per-pair mutations so edges are always added symmetrically.

## Optimal Clarifying Questions (Candidate Checklist)

- **Auth & security scope:** "Should registration/login stay lightweight in-memory (unique email, simple credential check) rather than implementing password hashing or JWTs?" (Default: yes.)
- **Connection semantics & simultaneous requests:** "Are connections mutual/undirected, and if Alice requests Bob while Bob already has a pending request to Alice, should we auto-accept?" (Default: yes, mutual connections and auto-accept on opposite pending requests.)
- **Messaging & job boundaries:** "Are messages 1-to-1 between connected users only, and can a user apply at most once per open job posting?" (Default: yes to both.)
- **Search & notification scope:** "Is case-insensitive substring search over users/jobs and an in-memory notification feed (no WebSocket push) the right scope?" (Default: yes.)
- **Concurrency & ordering:** "Should we support concurrent connection acceptance, messaging, and job applications with an injectable clock for deterministic ordering?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
ProfessionalNetworkService (Facade / Coordinator)
  -> users: dict[str, User] (email -> user_id index)
  -> connections: dict[str, set[str]]          (symmetric adjacency sets)
  -> pending_requests: dict[str, ConnectionRequest]
  -> messages_inbox / messages_sent: dict[str, list[Message]]
  -> jobs: dict[str, JobPosting]
  -> applications: dict[str, set[str]]         (job_id -> applicant user_ids)
  -> notifications: dict[str, list[Notification]]
  -> _lock: threading.RLock, _clock: Callable[[], float]

User        -> user_id, email, name, profile: Profile(headline, summary, skills, experiences, educations)
ConnectionRequest -> request_id, sender_id, receiver_id, status (PENDING|ACCEPTED|DECLINED)
Message     -> message_id, sender_id, receiver_id, body, created_at
JobPosting  -> job_id, poster_id, company, title, description, location, is_open, created_at
Notification -> notification_id, user_id, kind, text, created_at, is_read
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Trim AlgoMaster's 19-file sprawl:** `lld/solutions/python/linkedin/` splits `Member`, `Profile`, `Experience`, `Education`, `Connection`, `ConnectionService`, `Newsfeed`, `NewsfeedService`, `FeedSortingStrategy`, `Post`, `NotificationObserver`, `NotificationService`, `SearchService`, and a `Singleton` `LinkedInService` across 19 files (even mixing in a newsfeed that isn't required in the core spec!).
- **Focused modular design:** Group domain models into crisp `@dataclass` types and separate responsibilities into clean cohesive methods or 2-3 small collaborating services (`UserProfileStore`, `ConnectionGraph`, `JobBoard`, coordinated by `ProfessionalNetworkService`), dropping `Singleton`, `NotificationObserver` boilerplate, and unasked newsfeed strategies.
- **No `CopyOnWriteArrayList` Java-isms:** Return fresh `list(...)` copies under lock so callers cannot mutate internal state.

### Data Structures, Invariants & Complexity

- **Connection graph:** `connections: dict[str, set[str]]` guarantees O(1) mutual-connection checks (`receiver_id in connections[sender_id]`) and enforces symmetry `b in connections[a] <=> a in connections[b]`.
- **Pending request index:** Track `(sender_id, receiver_id) -> request_id` for O(1) duplicate and opposite-request detection.
- **Job applications:** `applications[job_id]: set[str]` enforces at-most-once application per user in O(1).
- **Concurrency:** Guard multi-entity transitions (accepting a connection, sending a message while checking connection state, applying to a job) with a lock (or canonical pair lock) so edges are never half-added and duplicate applications are impossible.
- **Complexity:** `send_request`, `accept_request`, `send_message`, `apply_job` are O(1); `search_users` and `search_jobs` are O(U) / O(J) baseline (easy to add inverted token indexes later).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import threading
import time
from typing import Callable
import uuid


class RequestStatus(str, Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"


@dataclass
class Profile:
    headline: str = ""
    summary: str = ""
    skills: list[str] = field(default_factory=list)


@dataclass
class User:
    user_id: str
    email: str
    name: str
    profile: Profile = field(default_factory=Profile)


@dataclass
class ConnectionRequest:
    request_id: str
    sender_id: str
    receiver_id: str
    status: RequestStatus = RequestStatus.PENDING


@dataclass(frozen=True)
class Message:
    message_id: str
    sender_id: str
    receiver_id: str
    body: str
    created_at: float


class ProfessionalNetworkService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.RLock()
        self._users: dict[str, User] = {}
        self._emails: set[str] = set()
        self._connections: dict[str, set[str]] = {}
        self._requests: dict[str, ConnectionRequest] = {}
        self._pending_pairs: dict[tuple[str, str], str] = {}
        self._inbox: dict[str, list[Message]] = {}
        self._notifications: dict[str, list[tuple[str, float]]] = {}

    def register(self, user_id: str, email: str, name: str) -> User:
        norm_email = email.strip().lower()
        with self._lock:
            if not norm_email or norm_email in self._emails or user_id in self._users:
                raise ValueError("Duplicate or invalid user/email")
            user = User(user_id, norm_email, name)
            self._users[user_id] = user
            self._emails.add(norm_email)
            self._connections[user_id] = set()
            self._inbox[user_id] = []
            self._notifications[user_id] = []
            return user

    def send_request(self, sender_id: str, receiver_id: str) -> ConnectionRequest:
        with self._lock:
            if sender_id == receiver_id or sender_id not in self._users or receiver_id not in self._users:
                raise ValueError("Invalid connection request")
            if receiver_id in self._connections[sender_id]:
                raise ValueError("Already connected")
            if (sender_id, receiver_id) in self._pending_pairs:
                raise ValueError("Request already pending")
            reverse_id = self._pending_pairs.get((receiver_id, sender_id))
            if reverse_id is not None:
                return self.accept_request(reverse_id, sender_id)
            req = ConnectionRequest(str(uuid.uuid4()), sender_id, receiver_id)
            self._requests[req.request_id] = req
            self._pending_pairs[(sender_id, receiver_id)] = req.request_id
            self._notifications[receiver_id].append((f"request:{sender_id}", self._clock()))
            return req

    def accept_request(self, request_id: str, actor_id: str) -> ConnectionRequest:
        with self._lock:
            req = self._requests.get(request_id)
            if req is None or req.status != RequestStatus.PENDING or req.receiver_id != actor_id:
                raise ValueError("Cannot accept request")
            req.status = RequestStatus.ACCEPTED
            self._pending_pairs.pop((req.sender_id, req.receiver_id), None)
            self._connections[req.sender_id].add(req.receiver_id)
            self._connections[req.receiver_id].add(req.sender_id)
            self._notifications[req.sender_id].append((f"accepted:{actor_id}", self._clock()))
            return req

    def send_message(self, sender_id: str, receiver_id: str, body: str) -> Message:
        if not body.strip():
            raise ValueError("Empty message body")
        with self._lock:
            if receiver_id not in self._connections.get(sender_id, set()):
                raise ValueError("Users must be connected to message")
            msg = Message(str(uuid.uuid4()), sender_id, receiver_id, body, self._clock())
            self._inbox[receiver_id].append(msg)
            self._notifications[receiver_id].append((f"message:{sender_id}", msg.created_at))
            return msg
```

### Must-Pass Verification & Edge-Case Tests

- **Simultaneous opposite connection requests:** Alice sends request to Bob, then Bob sends request to Alice -> auto-accepts into a symmetric connection with zero leftover pending requests.
- **Wrong actor accepts & duplicate accept:** Sender (or a third user) calling `accept_request` fails; calling `accept_request` a second time fails cleanly.
- **Messaging requires active mutual connection:** Non-connections cannot message; after connecting, messaging succeeds and notifies receiver; after disconnecting, new messages fail while old inbox messages remain intact.
- **Job application uniqueness & closed jobs:** Applying twice to the same job or applying to a closed job fails cleanly without duplicating records.
- **Case-insensitive search & defensive copies:** Searching `"python"` matches `"Python"` skills/titles; mutating the list returned by `get_connections` or `get_inbox` does not alter internal state.
