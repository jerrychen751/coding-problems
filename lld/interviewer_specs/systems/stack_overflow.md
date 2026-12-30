# Stack Overflow - Interviewer Spec

- **Source:** `lld/systems/todo_stack_overflow.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Users with reputation scores, posting questions with tags, posting answers, commenting on questions and answers, upvoting/downvoting questions and answers with duplicate/toggle rules and automatic reputation updates, accepting an answer, keyword/tag/author search, and concurrency safety.
- **Out of scope:** Rich Markdown/HTML sanitization, moderation queues/edit-history revisions, badges/bounties, duplicate-question closing workflows, authentication/OAuth, full-text stemming/BM25 ranking, and external databases.

## Opening Prompt (Given Upfront)

Design an in-memory Q&A platform like Stack Overflow. Users can post tagged questions, submit answers, comment on both questions and answers, vote on questions and answers, and search questions by keywords, tags, or author. The platform tracks user reputation based on contribution quality and activity, and safely supports concurrent access.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Users:** Each user has a unique `user_id`, username, and signed integer `reputation` starting at `0` (unbounded internally so reversing any vote always restores the exact prior reputation cleanly).
  - **Questions:** Each question has `question_id`, `author_id`, title, body, a non-empty list/set of normalized tags, answers, comments, vote score, optional `accepted_answer_id`, and timestamp.
  - **Answers:** Each answer belongs to one question and has `answer_id`, `question_id`, `author_id`, body, comments, vote score, and timestamp.
  - **Comments:** Flat text comments attached to either a question or an answer (no comments on comments, no voting on comments in baseline).
  - **Votes:** Upvote (`+1`) or downvote (`-1`) cast by a user on a question or an answer.
- **Core Business Rules & Limits**
  - **Voting rules:**
    - A user cannot vote on their own question or answer.
    - Each user can hold at most one active vote per post (question or answer).
    - Casting the same vote again toggles (removes) the vote cleanly (or use explicit `remove_vote`); changing from upvote to downvote (or vice versa) cleanly reverses the previous vote's score and reputation delta before applying the new one.
  - **Reputation rules (simple deterministic defaults):**
    - Question upvoted: `+5` to question author; downvoted: `-2` to question author.
    - Answer upvoted: `+10` to answer author; downvoted: `-2` to answer author (optionally `-1` to voter if you want, keep it simple and state the constants clearly).
    - Answer accepted by question author: `+15` to answer author (reversing if acceptance is moved to another answer).
    - Reputation updates must stay exact when a vote is changed or removed.
  - **Tags:** Normalize tags (case-insensitive, trimmed, deduplicated), require 1 to 5 tags per question.
  - **Search:** Support filtering/searching questions by keyword (case-insensitive match in title or body), by tag(s), and by author `user_id` (combinable or separate query methods), returning questions ordered by score or recency.
  - **Accepting an answer:** Only the question's author can mark one answer on that question as accepted (and optionally switch it later); self-accepted answers do not award acceptance reputation.
- **Exact Boundaries & Edge Cases**
  - **Self-voting:** Reject a user voting on their own question or answer without modifying score or reputation.
  - **Vote flip delta math:** Switching an upvote (`+1`, `+10 rep`) to a downvote (`-1`, `-2 rep`) must change post score by `-2` and author reputation by `-12`, never double-counting.
  - **Reputation floor:** If reputation is floored at `0` (or `1`), be careful when reversing a downvote that hit the floor - either track unbounded integer reputation or explicitly handle floor behavior cleanly (unbounded or floored-at-read is simplest and bug-free).
  - **Empty inputs:** Reject empty question title/body, empty answer/comment body, or zero/too-many tags.
  - **Accepting an answer from a different question:** Reject if `answer.question_id != question_id`.
- **API, Return Values & Error Contracts**
  - **Core operations:** `create_user`, `post_question`, `post_answer`, `add_comment(target_id, author_id, body)`, `vote(post_id, voter_id, vote_type)`, `remove_vote(post_id, voter_id)`, `accept_answer(question_id, answer_id, requester_id)`, `search_questions(keyword=None, tag=None, author_id=None)`, `get_question(question_id)`, `get_user(user_id)`.
  - **Error handling:** Raise explicit domain errors for unknown IDs, self-voting, unauthorized answer acceptance, invalid tag count, or empty text.
  - **Read snapshots:** Return defensive copies or view objects so callers cannot directly edit vote counts, tags, or reputation fields.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** Inject a clock or accept timestamps for deterministic ordering of questions, answers, and comments.
  - **Concurrency:** Multiple users may vote on the same post, comment, or accept answers concurrently. Vote counts and author reputation must stay strictly consistent with the recorded voter state, with no lost updates or double reputation awards.
- **Scale & Non-Functional Targets**
  - **Target scale:** ~100,000 users, ~500,000 questions, ~2M answers/comments, ~5,000 distinct tags.
  - **Performance target:** Tag and author lookups should avoid scanning every question; voting and commenting should be constant-time per post.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Shared abstraction for Questions and Answers:** Sharing a common votable/commentable base or mixin vs. keeping `Question` and `Answer` separate with shared helper components, and how reputation deltas differ cleanly between them.
- **Search indexing vs. filtering:** Maintaining tag/author/keyword indexes updated on question creation vs. scanning all questions on search, and how multi-criteria search combines filters.
- **Reputation accounting:** Updating a cached integer reputation field atomically on every vote/accept event vs. computing reputation from events, and what happens if reputation rules change or a floor is enforced.
- **Concurrency control on voting:** Global lock vs. per-post lock + atomic/locked user reputation update (probe deadlock risk if two posts by different authors are voted on simultaneously).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Daily reputation cap & privilege thresholds:** Cap reputation gained from upvotes at `+200` per UTC calendar day per user (accepted answers exempt), and require at least `15` reputation to upvote and `125` reputation to downvote. Ask what new state and validation rules are needed.
- **Question editing & tag updates:** Allow the question author to edit the title, body, and tags of an existing question while keeping all search indexes consistent and recording an edit timestamp. Ask how they update indexes atomically without stale search results.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens to an answer's score and its author's reputation if User B upvotes it, then switches to a downvote, and then removes their vote.
- **Level 2 (Constraint or property reminder):** Both questions and answers support comments and voting, yet they carry different reputation weights and only questions carry tags and an accepted answer. How can you share the voting/commenting invariant without duplicating bugs?
- **Level 3 (Conceptual pivot):** Track each post's active votes per `voter_id` so every vote mutation computes the exact old-to-new delta atomically, and maintain secondary lookups by tag and author so search does not linearly scan all questions.
- **Level 4 (Direct rescue):** Define a shared votable/commentable core for `Question` and `Answer` with per-voter vote tracking (`voter_id -> VoteType`), compute exact score and reputation deltas (`new_delta - old_delta`) inside a synchronized vote transition, and index questions by normalized tag and `author_id` on creation.

## Optimal Clarifying Questions (Candidate Checklist)

- **Vote flipping, toggling & self-votes:** "Is a user limited to one active vote per post (forbidding self-votes), where switching upvote -> downvote atomically reverses the old score and reputation delta and repeating the same vote toggles it off?" (Default: yes.)
- **Reputation weights & floor:** "Can we use simple constants (`+5/-2` on question votes, `+10/-2` on answer votes, `+15` on accepted answer, `0` on self-accept) with unbounded integer reputation starting at `0`?" (Default: yes, unbounded integer avoids floor-reversal drift.)
- **Tags & search filters:** "Should tags be normalized (lowercase, trimmed, 1-5 per question) and searchable by tag, author, and keyword with secondary indexes for tag and author?" (Default: yes.)
- **Comments scope:** "Are comments flat text on questions and answers with no nested replies or comment voting in baseline?" (Default: yes.)
- **Concurrency & ordering:** "Should concurrent votes and answer acceptance stay exact under multithreading with an injectable clock?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
StackOverflowService (1)
  -> users: dict[str, User(user_id, username, reputation)]
  -> questions: dict[str, Question]
  -> answers: dict[str, Answer]
  -> posts: dict[str, VotablePost]            (unified index for questions + answers)
  -> tag_index: dict[str, set[str]]           (normalized_tag -> question_ids)
  -> author_index: dict[str, set[str]]        (author_id -> question_ids)
  -> _lock: threading.Lock, _clock: Callable[[], float]

VotablePost (base dataclass) -> post_id, author_id, body, created_at, votes: dict[str, VoteType], score: int, comments: list[Comment]
  <- Question(VotablePost)   -> title, tags: frozenset[str], answer_ids: list[str], accepted_answer_id: str | None
  <- Answer(VotablePost)     -> question_id: str
Comment(frozen)              -> comment_id, author_id, body, created_at
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 12-file observer/strategy ceremony:** `lld/solutions/python/stackoverflow/` adds `Event`, `PostObserver`, `ReputationManager`, `SearchStrategy` subclasses, and `Tag` entity objects across 12 files. Because reputation rules are deterministic deltas of votes and acceptance, computing `new_rep - old_rep` directly inside `vote()` / `accept_answer()` eliminates observer ordering bugs and keeps vote + reputation strictly atomic.
- **Unified `VotablePost` base for `Question` and `Answer`:** Sharing `votes: dict[str, VoteType]`, `score`, and `comments` on one lightweight base dataclass prevents duplicating vote-flip delta math across two classes while keeping `Tag` as a normalized lowercase `str`.
- **Secondary tag & author indexes:** Maintaining `tag_index` and `author_index` avoids full-table scans on the most common filters while staying simple in ~10 lines.

### Data Structures, Invariants & Complexity

- **Per-post voter map:** `post.votes: dict[str, VoteType]` guarantees at most one vote per `(post_id, voter_id)` and computes exact score delta `new_val - old_val` and exact reputation delta `new_rep - old_rep` in O(1).
- **Secondary indexes:** `tag_index[tag]: set[str]` and `author_index[uid]: set[str]` intersect candidate question IDs before optional keyword filtering.
- **Key invariants:**
  - `post.score == sum(1 if v == UP else -1 for v in post.votes.values())`.
  - `voter_id != post.author_id` on every vote.
  - `question.accepted_answer_id` is either `None` or belongs to `question.question_id`, and switching acceptance atomically transfers `+15` rep (`-15` old non-self author, `+15` new non-self author).
- **Complexity:** `post_question` O(T) for `<= 5` tags; `vote`, `add_comment`, `accept_answer` O(1); `search_questions` O(C) over the smallest indexed candidate set C.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import threading
import time
from typing import Callable
import uuid


class VoteType(int, Enum):
    UP = 1
    DOWN = -1


@dataclass
class User:
    user_id: str
    username: str
    reputation: int = 0


@dataclass
class VotablePost:
    post_id: str
    author_id: str
    body: str
    created_at: float
    votes: dict[str, VoteType] = field(default_factory=dict)
    score: int = 0
    comments: list[tuple[str, str, float]] = field(default_factory=list)


@dataclass
class Question(VotablePost):
    title: str = ""
    tags: frozenset[str] = field(default_factory=frozenset)
    answer_ids: list[str] = field(default_factory=list)
    accepted_answer_id: str | None = None


@dataclass
class Answer(VotablePost):
    question_id: str = ""


class StackOverflowService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._users: dict[str, User] = {}
        self._questions: dict[str, Question] = {}
        self._posts: dict[str, VotablePost] = {}
        self._tag_index: dict[str, set[str]] = {}
        self._author_index: dict[str, set[str]] = {}

    def _rep_for(self, post: VotablePost, vote: VoteType | None) -> int:
        if vote is None:
            return 0
        if vote == VoteType.DOWN:
            return -2
        return 5 if isinstance(post, Question) else 10

    def vote(self, post_id: str, voter_id: str, vote_type: VoteType) -> int:
        with self._lock:
            post = self._posts[post_id]
            if voter_id not in self._users or voter_id == post.author_id:
                raise ValueError("Invalid voter or self-vote")
            old_vote = post.votes.get(voter_id)
            new_vote = None if old_vote == vote_type else vote_type
            if new_vote is None:
                post.votes.pop(voter_id, None)
            else:
                post.votes[voter_id] = new_vote
            old_val = int(old_vote) if old_vote else 0
            new_val = int(new_vote) if new_vote else 0
            post.score += new_val - old_val
            self._users[post.author_id].reputation += self._rep_for(post, new_vote) - self._rep_for(post, old_vote)
            return post.score

    def accept_answer(self, question_id: str, answer_id: str, requester_id: str) -> None:
        with self._lock:
            q = self._questions[question_id]
            ans = self._posts.get(answer_id)
            if not isinstance(ans, Answer) or ans.question_id != question_id or q.author_id != requester_id:
                raise ValueError("Unauthorized or mismatched answer")
            if q.accepted_answer_id == answer_id:
                return
            if q.accepted_answer_id is not None:
                prev = self._posts[q.accepted_answer_id]
                if prev.author_id != q.author_id:
                    self._users[prev.author_id].reputation -= 15
            q.accepted_answer_id = answer_id
            if ans.author_id != q.author_id:
                self._users[ans.author_id].reputation += 15
```

### Must-Pass Verification & Edge-Case Tests

- **Vote flip & toggle exact delta:** User B upvotes User A's answer (`score=+1, rep=+10`), switches to downvote (`score=-1, rep=-2`, net delta `-2` score and `-12` rep), then casts downvote again to toggle off (`score=0, rep=0`).
- **Self-vote & cross-question accept guard:** Author voting on own question raises `ValueError`; accepting an answer belonging to Question 2 on Question 1 or by a non-author raises `ValueError`.
- **Reassigning accepted answer:** Switching acceptance from Answer 1 (Author B) to Answer 2 (Author C) deducts `15` from B and adds `15` to C; self-accepted answer awards `0` rep.
- **Tag normalization & combined search:** Posting with tags `[" Python ", "python", "LLD"]` deduplicates to `{"python", "lld"}`; rejecting `0` or `6` tags raises `ValueError`; `search_questions(tag="PYTHON", author_id="u1", keyword="lock")` returns exact intersection.
- **Concurrent voting consistency:** 30 threads concurrently upvote/downvote/toggle the same answer -> final `score` and author `reputation` exactly match `post.votes`.
