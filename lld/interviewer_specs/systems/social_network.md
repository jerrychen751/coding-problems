# Social Network (Facebook) - Interviewer Spec

- **Source:** `lld/systems/todo_social_network.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** User registration and editable profiles, mutual friend requests (send, accept, decline, unfriend), text/media-reference posts with visibility controls (`PUBLIC`, `FRIENDS_ONLY`, `PRIVATE`), reverse-chronological newsfeed with pagination, likes and comments on posts, in-memory notifications (friend requests, likes, comments, mentions), and thread-safe updates.
- **Out of scope:** Real image/video blob uploads or transcoding, cryptographic auth/OAuth, ranked ML feed algorithms, direct chat/groups/pages, WebSocket push delivery, and distributed databases.

## Opening Prompt (Given Upfront)

Design an in-memory social networking platform like Facebook. Users can register and maintain profiles, send and accept or decline friend requests, publish posts (with text, image, or video attachments), view a reverse-chronological newsfeed of their own and friends' posts, like and comment on posts, control visibility/privacy of profiles and posts, and receive notifications for key events under concurrent access.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Users & profiles:** Each user has a unique `user_id`, unique `email`, name, optional bio, profile picture URL/reference, interests, and profile visibility setting (`PUBLIC` or `FRIENDS_ONLY`).
  - **Friendships:** Friendships are symmetric (mutual). Accepting a friend request adds each user to the other's friend list.
  - **Posts:** Each post has a `post_id`, `author_id`, text content, optional media metadata/URLs (type + reference string, no binary storage), `visibility` (`PUBLIC`, `FRIENDS_ONLY`, `PRIVATE`), and `created_at` timestamp.
  - **Likes & comments:** A user can like a given post at most once (and may unlike it). Comments belong to a post and have `comment_id`, `author_id`, text, and timestamp; flat comments (no nested reply threads) are enough for baseline.
  - **Mentions:** Optional simple `@user_id` or explicit `mentioned_user_ids` list on posts/comments that triggers mention notifications for valid users who can view the post.
- **Core Business Rules & Limits**
  - **Authentication scope:** In-memory registration and simple login/logout session check are enough; skip password hashing and token crypto.
  - **Privacy & access control:**
    - `PUBLIC`: viewable by any registered user.
    - `FRIENDS_ONLY`: viewable only by the author and their current mutual friends.
    - `PRIVATE`: viewable only by the author.
    - Users cannot like, comment on, or list likes/comments of a post they do not have permission to view.
  - **Newsfeed composition:** Returns posts authored by the viewer and their current friends that the viewer is allowed to see, ordered newest-first (`created_at` descending, deterministic tie-breaker on `post_id`), supporting a `limit` and optional pagination offset/cursor (default limit e.g. 20).
  - **Friend request rules:** No self-requests, no duplicate pending requests, and no request to an existing friend. Only the recipient can accept or decline.
  - **Notifications:** Record in-memory notification entries (with read/unread flag and timestamp) on friend request received/accepted, post liked, post commented on, and user mentioned. Never notify a user for liking or commenting on their own post.
- **Exact Boundaries & Edge Cases**
  - **Unfriending:** Removing a friend symmetrically removes both edges; friends-only posts from that user immediately stop appearing in each other's newsfeeds and become inaccessible.
  - **Duplicate like / unlike:** Liking an already-liked post is an idempotent no-op (no duplicate notification, exact like count). Unliking a post not liked by the user is a clean no-op.
  - **Simultaneous mutual friend requests:** If Alice requests Bob while Bob's request to Alice is already pending, auto-accept into a mutual friendship without leaving duplicate pending requests.
  - **Empty content:** Reject posts with neither text nor media attachments, and reject empty/whitespace-only comments.
  - **Deleting a post:** Optional, but if supported, deletes or hides its likes and comments cleanly so feed queries never crash on dangling post references.
- **API, Return Values & Error Contracts**
  - **Core operations:** `register`, `update_profile`, `get_profile(viewer_id, target_id)`, `send_friend_request`, `accept_friend_request`, `decline_friend_request`, `unfriend`, `create_post`, `get_newsfeed(user_id, limit, cursor_or_offset)`, `like_post`, `unlike_post`, `add_comment`, `get_post_comments(viewer_id, post_id)`, `get_notifications(user_id)`.
  - **Error handling:** Raise explicit domain errors for unauthorized access (privacy violation), invalid IDs, duplicate email, invalid friend-request transitions, and empty content.
  - **Defensive copies:** Return snapshots/copies of posts, friend lists, and notifications so callers cannot mutate internal state.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process implementation.
  - **Time:** Inject a clock or accept explicit timestamps so reverse-chronological ordering and tie-breaking are deterministic.
  - **Concurrency:** Multiple users create posts, accept friend requests, like/comment, and read feeds concurrently. Prevent double-counting likes, asymmetric friend edges, and concurrent modification crashes during feed generation.
- **Scale & Non-Functional Targets**
  - **Target scale for in-memory service:** Up to ~100,000 users, average ~200 friends per user (some celebrity users with ~10,000 friends), millions of posts.
  - **Performance target:** Newsfeed retrieval for a top-K slice (`limit=20`) should avoid scanning every post across the entire platform.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Feed generation model:** Fan-out-on-read (merging recent posts from the user and their friends at query time) vs. fan-out-on-write (pushing post IDs into friends' feed timelines on publish) vs. hybrid for high-fan-out users - probe privacy changes and unfriend behavior under each.
- **Centralizing privacy checks:** Enforcing visibility inside a dedicated authorization helper/service vs. inside each caller, and how to guarantee comments, likes, and profiles never leak private content.
- **Notification coupling:** Recording notifications inline inside each mutation vs. emitting events to a decoupled notification component.
- **Post visibility mutation:** Whether a user can later change a post from `PUBLIC` to `PRIVATE` and how cached/fanned-out feeds reflect that change immediately.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **User blocking:** Add `block_user(blocker_id, blocked_id)` which immediately unfriends both users, hides the blocker's profile and even `PUBLIC` posts from the blocked user, prevents comments/likes/friend requests in either direction, and removes the blocked user's posts from the blocker's feed. Ask what changes in access control and feed queries.
- **Custom audience lists:** In addition to `PUBLIC`/`FRIENDS_ONLY`/`PRIVATE`, allow a post to be visible to a specific allow-list of friend IDs or "friends except X". Ask how cleanly their visibility rule extends.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Suppose Alice posts a `FRIENDS_ONLY` post, Bob sees it in his feed, and then Alice unfriends Bob (or flips the post to `PRIVATE`). What does your `get_newsfeed` and `add_comment` return for Bob next?
- **Level 2 (Constraint or property reminder):** Reading a user's newsfeed only needs the top `K` newest visible posts across that user and their friends, not every post ever created on the platform. Where is your current feed query doing unnecessary work?
- **Level 3 (Conceptual pivot):** Keep a single central `can_view_post(viewer_id, post)` authorization check used by feed, likes, and comments alike, and store posts indexed per author in chronological order so feed generation only merges posts from the viewer's friend set.
- **Level 4 (Direct rescue):** Separate `UserService`, `FriendshipService`, `PostService`, `FeedService`, and `NotificationService`; store each user's posts newest-first (or timestamp-ordered), filter every read/like/comment through `can_view(viewer_id, post)`, and merge the top-K posts across the viewer and their friends for `get_newsfeed`.

## Optimal Clarifying Questions (Candidate Checklist)

- **Visibility & privacy enforcement:** "Should post visibility (`PUBLIC`, `FRIENDS_ONLY`, `PRIVATE`) gate not only the newsfeed, but also liking, commenting, and viewing comments?" (Default: yes, single central `can_view_post` check.)
- **Newsfeed strategy & immediate unfriend consistency:** "Should the newsfeed return the viewer's and current friends' visible posts newest-first with pagination (`limit`, `offset`), immediately hiding `FRIENDS_ONLY` posts upon unfriending?" (Default: yes, fan-out-on-read with per-author post lists + top-K merge guarantees instant privacy consistency.)
- **Media & auth boundaries:** "Can images/videos be modeled as metadata URL strings and auth as lightweight in-memory sessions?" (Default: yes.)
- **Like idempotency & self-notifications:** "Should duplicate likes be idempotent no-ops, and should liking/commenting on your own post suppress self-notifications?" (Default: yes to both.)
- **Deterministic ordering & concurrency:** "Should we inject a clock for deterministic timestamps/tie-breaking and protect concurrent likes, friendships, and posts?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
SocialNetworkService (Coordinator)
  -> users: dict[str, User(user_id, email, name, bio, profile_visibility)]
  -> friends: dict[str, set[str]]                  (symmetric adjacency sets)
  -> pending_requests: dict[tuple[str, str], str]  ((sender, receiver) -> req_id)
  -> posts: dict[str, Post(post_id, author_id, text, media_urls, visibility, created_at, likes: set[str], comments: list[Comment])]
  -> posts_by_author: dict[str, list[str]]         (newest-first or chronological append)
  -> notifications: dict[str, list[Notification]]
  -> _lock: threading.RLock, _clock: Callable[[], float]
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Trim AlgoMaster's 12-file ceremony:** `lld/solutions/python/socialnetworkingservice/` splits `CommentableEntity`, `PostObserver`, `Strategy`, `Repository`, `SocialNetworkFacade`, `UserService`, `PostService`, `NewsfeedService`, and a `Singleton` wrapper across 12 files, yet still lacks centralized privacy checks on comments/likes and lacks top-K k-way merge.
- **Fan-out-on-read with k-way heap merge:** For an in-memory 45-min design with `FRIENDS_ONLY` visibility, `unfriend`, and visibility flips, merging the newest posts from `friends[viewer] | {viewer}` using `heapq` avoids stale fan-out caches AND avoids scanning every post on the platform.
- **Single authorization helper `can_view_post`:** Routing `get_newsfeed`, `like_post`, `add_comment`, and `get_post_comments` through one 6-line check guarantees zero privacy leaks.

### Data Structures, Invariants & Complexity

- **Per-author post lists:** `posts_by_author[uid]` appends in chronological order; reading from the tail gives newest-first order with zero sorting on write.
- **Top-K feed merge:** Initialize a max-heap (negated `(created_at, seq)`) with the latest post pointer of `viewer` and each friend; pop at most `offset + limit` visible posts, pushing the predecessor from the same author on each pop.
- **Key invariants:**
  - `b in friends[a] <=> a in friends[b]`.
  - `post.likes: set[str]` guarantees unique likes and O(1) idempotent like/unlike.
  - Every post mutation/read checks `can_view_post(viewer_id, post)` first.
- **Complexity:** `create_post`, `like_post`, `add_comment`, `unfriend` are O(1); `get_newsfeed(viewer, limit)` is O((F + limit) log F) where F is the viewer's friend count (independent of total platform posts).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import heapq
import threading
import time
from typing import Callable
import uuid


class Visibility(str, Enum):
    PUBLIC = "PUBLIC"
    FRIENDS_ONLY = "FRIENDS_ONLY"
    PRIVATE = "PRIVATE"


@dataclass(frozen=True)
class Comment:
    comment_id: str
    author_id: str
    text: str
    created_at: float


@dataclass
class Post:
    post_id: str
    author_id: str
    text: str
    visibility: Visibility
    created_at: float
    seq: int
    likes: set[str] = field(default_factory=set)
    comments: list[Comment] = field(default_factory=list)


class SocialNetworkService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.RLock()
        self._seq = 0
        self._users: set[str] = set()
        self._friends: dict[str, set[str]] = {}
        self._posts: dict[str, Post] = {}
        self._posts_by_author: dict[str, list[Post]] = {}
        self._notifications: dict[str, list[str]] = {}

    def _can_view(self, viewer_id: str, post: Post) -> bool:
        if post.author_id == viewer_id or post.visibility == Visibility.PUBLIC:
            return True
        if post.visibility == Visibility.FRIENDS_ONLY:
            return viewer_id in self._friends.get(post.author_id, set())
        return False

    def create_post(self, author_id: str, text: str, visibility: Visibility = Visibility.FRIENDS_ONLY) -> Post:
        if author_id not in self._users or not text.strip():
            raise ValueError("Invalid author or empty post")
        with self._lock:
            self._seq += 1
            post = Post(str(uuid.uuid4()), author_id, text, visibility, self._clock(), self._seq)
            self._posts[post.post_id] = post
            self._posts_by_author[author_id].append(post)
            return post

    def like_post(self, user_id: str, post_id: str) -> int:
        with self._lock:
            post = self._posts[post_id]
            if not self._can_view(user_id, post):
                raise PermissionError("Cannot access post")
            if user_id not in post.likes:
                post.likes.add(user_id)
                if user_id != post.author_id:
                    self._notifications[post.author_id].append(f"like:{user_id}:{post_id}")
            return len(post.likes)

    def get_newsfeed(self, viewer_id: str, limit: int = 20) -> list[Post]:
        with self._lock:
            sources = self._friends[viewer_id] | {viewer_id}
            heap: list[tuple[float, int, str, int]] = []
            for uid in sources:
                author_posts = self._posts_by_author[uid]
                if author_posts:
                    idx = len(author_posts) - 1
                    p = author_posts[idx]
                    heapq.heappush(heap, (-p.created_at, -p.seq, uid, idx))
            feed: list[Post] = []
            while heap and len(feed) < limit:
                _, _, uid, idx = heapq.heappop(heap)
                post = self._posts_by_author[uid][idx]
                if self._can_view(viewer_id, post):
                    feed.append(post)
                if idx > 0:
                    prev = self._posts_by_author[uid][idx - 1]
                    heapq.heappush(heap, (-prev.created_at, -prev.seq, uid, idx - 1))
            return feed
```

### Must-Pass Verification & Edge-Case Tests

- **Unfriend revokes visibility immediately:** Alice publishes a `FRIENDS_ONLY` post; Bob sees it in `get_newsfeed`; Alice unfriends Bob -> post vanishes from Bob's feed and `like_post`/`add_comment` by Bob raises `PermissionError`.
- **Idempotent likes & no self-notification:** Bob likes Alice's post twice -> like count is `1` and Alice receives `1` notification; Alice likes her own post -> like count increments, zero self-notifications created.
- **Reverse-chronological tie-breaking:** Two posts created at identical injected timestamps return newest-created first deterministically via monotonic `seq`.
- **Private post isolation:** Alice's `PRIVATE` post appears in Alice's own feed, never in any friend's feed, and rejects comments/likes from friends.
- **Simultaneous friend requests & empty content:** Mutual concurrent friend requests settle into one symmetric edge without duplicate pending requests; whitespace-only posts and comments raise `ValueError`.
