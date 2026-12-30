# Cricket Information System (CricInfo) - Interviewer Spec

- **Source:** lld/systems/todo_cricket_info.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Managing teams, players, and cricket matches (format such as T20/ODI/Test, venue, start time, participating teams, and match status: `UPCOMING`, `LIVE`, `COMPLETED`).
  - Viewing upcoming schedules, live matches, and completed match results, plus searching matches, teams, and players.
  - Detailed match view: live/final scorecard (team totals, overs, wickets, per-batter runs/balls/fours/sixes/strike rate, per-bowler overs/runs/wickets/economy) and ball-by-ball commentary feed.
  - Real-time match ingestion: recording ball/delivery events that atomically update scores, player match stats, and commentary, and push updates to subscribed clients via a mockable subscriber/listener interface.
  - Thread-safe concurrent reads by many viewers while a scorer pushes live ball updates.
- **Out of scope:**
  - Real WebSockets, SSE, push notification servers, CDN caching, and frontend UI.
  - Complex edge cricket laws (Duckworth-Lewis-Stern rain adjustments, super overs, retired hurt vs. retired out, free-hit carryovers, follow-ons) unless asked; keep standard runs, extras (wide/no-ball/bye/leg-bye), and wickets.
  - Career-spanning multi-decade analytics warehouses, fantasy leagues, news articles, authentication, and database persistence.

## Opening Prompt (Given Upfront)

Design a cricket information system like CricInfo that tracks matches, teams, players, and live scores. Users should be able to view upcoming schedules and completed results, search for matches, teams, or players, and inspect detailed match information including scorecards, commentary, and statistics. The system must support real-time updates to live scores and match details, handle concurrent access safely, and be scalable and extensible.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Team and Player:** A team has a unique ID, name, and squad of players; a player has a unique ID, name, role (`BATTER`, `BOWLER`, `ALL_ROUNDER`, `WICKET_KEEPER`), and optional aggregated career stats.
  - **Match and Innings:** A match has a unique ID, format (`T20` = 20 overs/innings, `ODI` = 50 overs/innings, both 2-innings limited-overs with 10 wickets per innings in v1), two teams, venue, scheduled start time, status (`UPCOMING`, `LIVE`, `COMPLETED`, `ABANDONED`), innings records, and result summary.
  - **Over and Ball (Delivery):** Each innings is composed of overs (6 legal deliveries per over) and individual ball events: batter, bowler, runs off bat, extras type/runs (`NONE`, `WIDE`, `NO_BALL`, `BYE`, `LEG_BYE`), wicket flag/dismissal type, and commentary text.
  - **Scorecard and stats:** Per-innings team total (runs/wickets/overs like `145/3 (16.4)`), batting scorecard per batter (runs, balls faced, 4s, 6s, out/not-out), and bowling scorecard per bowler (overs, runs conceded, wickets).
- **Core Business Rules & Limits**
  - **Legal vs. extra deliveries:** Normal balls, byes, and leg-byes count as legal deliveries (advance ball count and balls faced); wides and no-balls do not count toward the 6 legal balls in an over (they add 1 penalty run plus any extra runs taken, and no-balls/wides count against the bowler's runs conceded, while byes/leg-byes count toward team total only).
  - **Innings completion:** An innings ends when 10 wickets fall (all out for an 11-player team), the configured max overs are completed, or in the second innings when the chasing team's total strictly exceeds the first innings total.
  - **Match completion:** After the second innings ends, mark the match `COMPLETED` and compute the winner (or `TIE` if scores are equal).
  - **Live updates and subscriptions:** Viewers/clients can subscribe to a specific match ID (via a callback/listener interface) to receive real-time notifications whenever a ball is recorded or match status changes.
  - **Scorer updates:** Only `LIVE` matches accept ball updates; recording a ball on an `UPCOMING` or `COMPLETED` match must be rejected.
- **Exact Boundaries & Edge Cases**
  - **Overs display notation:** Legal balls are displayed as `<completed_overs>.<balls_in_current_over>` where balls in current over range `0..5` (e.g., 6 legal balls = `1.0`, never `0.6`).
  - **Zero-ball averages/rates:** When a batter has faced 0 balls or a bowler has bowled 0 legal balls, strike rate and economy rate must return `0.0` (never divide by zero).
  - **Chasing target reached mid-over:** As soon as innings 2 score > innings 1 score, the match transitions immediately to `COMPLETED` and rejects any further ball events.
  - **Duplicate or out-of-order ball:** Reject recording a ball for a batter already dismissed in that innings, or recording a ball when the innings/match is already finished.
  - **Search matching:** Case-insensitive substring search across match titles/teams/venues, team names, and player names; empty result returns an empty collection.
  - **Faulty subscriber isolation:** If one live-score subscriber throws an exception when notified, other subscribers must still receive the update and the match scorecard state must remain intact.
- **API, Return Values & Error Contracts**
  - **Schedule & results queries:** Support listing upcoming matches (sorted by start time), live matches, and completed matches with final result strings.
  - **Match detail query:** Return a consistent, read-only snapshot of the scorecard, recent commentary, and stats so a reader never sees a half-updated state (e.g., team runs updated without batter runs updated).
  - **Scorer ingestion API:** `start_match(match_id)` and `record_ball(match_id, ball_event)` validate state and return the updated match summary/scorecard snapshot or raise a clear domain error.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Accept timestamps/scheduled times via injected clock or explicit fields so upcoming/completed scheduling is deterministic in tests.
  - **Concurrency:** Single-process multithreaded, heavily read-dominated (many concurrent viewers reading scorecards/commentary while a scorer records ball events); reads must observe consistent snapshots and never tear mid-ball update.
- **Scale & Non-Functional Targets**
  - **Target scale:** Hundreds of matches, dozens of teams, thousands of players, ~300-600 balls per match, and thousands of concurrent live scorecard readers during a major match.
  - **Latency expectations:** Reading a live scorecard should be fast (pre-aggregated/incrementally maintained per ball rather than recomputing from all historical balls on every viewer read).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Derived vs. incrementally updated scorecard:** If asked whether to compute scorecard stats on every read from the ball log or update stats incrementally on each ball, reflect back: "Given read-heavy live traffic, what tradeoffs do you see between recomputing on read vs. maintaining incremental aggregates?"
- **Read/write concurrency strategy:** If asked whether to use a coarse lock, per-match lock, or immutable snapshot publishing for readers, ask how reader contention behaves during a high-traffic match.
- **Notification fan-out:** If asked whether to invoke subscribers synchronously inside the match write lock or outside/asynchronously, ask what happens if a subscriber is slow or throws an error.
- **Career stats aggregation:** If asked whether player career stats should be updated on every ball or when a match completes, ask what tradeoffs they see if a ball event ever needs to be corrected.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Scorer ball correction / undo):** The official scorer accidentally logged a 4 instead of a 6 (or a wicket that was overturned by DRS review) on the previous ball. How do you undo or amend the last ball cleanly so team totals, batter/bowler stats, over counts, and commentary stay accurate?
- **Wrench 2 (Filtering live commentary and career leaderboards):** Users now want paginated commentary filtered by highlights only (fours, sixes, wickets) plus a live "Top 10 run-scorers / wicket-takers in this tournament" view. What changes in your data model and update path?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What does a viewer see if they call `get_scorecard(match_id)` right in the middle of `record_ball()` after team runs were incremented but before the batter's score and commentary were updated?
- **Level 2 (Constraint or property reminder):** Live cricket traffic is overwhelmingly read-heavy, yet every single ball updates multiple fields (team score, overs, batter stats, bowler stats, commentary) that readers must see atomically together.
- **Level 3 (Conceptual pivot):** Isolate match write mutations under a per-match lock, apply all ball-event updates to the scorecard and commentary atomically (or publish an immutable scorecard snapshot), and notify subscribers after releasing the write lock.
- **Level 4 (Direct rescue):** Give each `Match` its own lock and incremental `Innings`/`Scorecard` state; inside `record_ball`, validate `LIVE` status and innings bounds, update team score, batter stats, bowler stats, legal-ball/over counters, commentary, and innings/match completion in one critical section, build a read-only snapshot, release the lock, and notify each subscriber inside a try/except guard.

## Optimal Clarifying Questions (Candidate Checklist)

- **Match formats in v1:** "Should v1 focus on 2-innings limited-overs formats (T20 / ODI) rather than multi-day Test follow-ons or Duckworth-Lewis rain rules?" -> Default: yes, T20 (20 overs) and ODI (50 overs), 10 wickets per innings.
- **Extras and legal-ball accounting:** "How should wides, no-balls, byes, and leg-byes affect legal ball count, batter stats, and bowler runs conceded?" -> Default: wides/no-balls do not increment legal balls and charge runs to the bowler; byes/leg-byes count as legal balls and add only to team total.
- **Live read consistency vs. write throughput:** "Since traffic is heavily read-dominated, should scorecards be incrementally maintained and returned as immutable snapshots so viewers never see torn mid-ball state?" -> Default: yes, incremental stats per ball plus atomic read-only snapshot publishing.
- **Live subscriber fan-out and failure isolation:** "How do clients subscribe to live ball updates, and what if one listener throws an error?" -> Default: per-match callback/protocol subscribers notified outside the match lock inside `try/except`.
- **Match lifecycle boundaries:** "When does an innings or match finish automatically (all-out, overs exhausted, or chase target beaten mid-over), and should balls on non-LIVE matches be rejected?" -> Default: auto-transition immediately on completion and reject any ball on `UPCOMING`/`COMPLETED` matches.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `MatchFormat(Enum)`: `T20 = 20`, `ODI = 50` (value = max overs); `MatchStatus(Enum)`: `UPCOMING`, `LIVE`, `COMPLETED`, `ABANDONED`; `ExtraType(Enum)`: `NONE`, `WIDE`, `NO_BALL`, `BYE`, `LEG_BYE`.
  - `Player`: `player_id: str`, `name: str`, `role: str`; `Team`: `team_id: str`, `name: str`, `player_ids: tuple[str, ...]`.
  - `BallEvent` (frozen dataclass): `batter_id: str`, `bowler_id: str`, `runs_off_bat: int`, `extra_type: ExtraType = NONE`, `extra_runs: int = 0`, `is_wicket: bool = False`, `commentary: str = ""`.
  - `BatterStats` / `BowlerStats`: `runs`, `balls`, `fours`, `sixes`, `out` (with `strike_rate()` returning `0.0` when `balls == 0`); `legal_balls`, `runs_conceded`, `wickets` (with `economy()` returning `0.0` when `legal_balls == 0`).
  - `Innings`: `batting_team_id`, `bowling_team_id`, `total_runs`, `wickets`, `legal_balls`, `batting: dict[str, BatterStats]`, `bowling: dict[str, BowlerStats]`, `commentary: list[str]`.
  - `Match`: `match_id`, `format: MatchFormat`, `team_a_id`, `team_b_id`, `venue`, `start_time: datetime`, `status: MatchStatus`, `innings: list[Innings]` (`1 -> 1..2`), `result: str | None`, `_snapshot: MatchSnapshot`, `lock: Lock`.
  - `MatchSubscriber(Protocol)`: `on_update(snapshot: MatchSnapshot) -> None`.
  - `CricInfoService`: owns `teams`, `players`, `matches`, `subscribers: dict[str, list[MatchSubscriber]]`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/cricinfo/`) spans 16 files with two `Singleton`s (`CricInfoService`, `CommentaryManager`), 4 `MatchState` classes, a `MatchFormatStrategy` hierarchy whose subclasses only return two integers, separate `MatchRepository`/`PlayerRepository` wrappers around plain dicts, and three hardcoded print observers.
  - For a 45-minute Python interview, replace `MatchFormatStrategy` with a value-carrying `MatchFormat` enum, drop the Singletons and repository wrappers, keep a single `MatchSubscriber` protocol, and publish an immutable `MatchSnapshot` on each ball for lock-free or near-zero-contention reads.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `matches: dict[str, Match]`, `innings.batting/bowling: dict[str, Stats]` keyed by `player_id`, `innings.commentary: list[str]`, and `match._snapshot` swapped atomically under `match.lock`.
  - Key invariants: overs string is `f"{legal_balls // 6}.{legal_balls % 6}"` (never `0.6`); dismissed batters cannot face another ball in the same innings; innings 2 ends immediately once `innings[1].total_runs > innings[0].total_runs`; zero-ball strike rate and economy return `0.0`.
  - Concurrency boundary: per-match `Lock` serializes `start_match` and `record_ball`, builds a frozen `MatchSnapshot`, updates `match._snapshot`, and releases the lock before notifying subscribers. Viewers calling `get_scorecard` simply read the latest immutable snapshot reference without blocking the scorer.
  - Complexity: `record_ball` O(1) stats update + O(S) subscriber fan-out; `get_scorecard` O(1) snapshot read; `search` O(M + T + P).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from typing import Protocol

class MatchFormat(Enum):
    T20 = 20
    ODI = 50

class MatchStatus(Enum):
    UPCOMING = "upcoming"
    LIVE = "live"
    COMPLETED = "completed"

class ExtraType(Enum):
    NONE = "none"
    WIDE = "wide"
    NO_BALL = "no_ball"
    BYE = "bye"
    LEG_BYE = "leg_bye"

@dataclass(frozen=True)
class BallEvent:
    batter_id: str
    bowler_id: str
    runs_off_bat: int = 0
    extra_type: ExtraType = ExtraType.NONE
    extra_runs: int = 0
    is_wicket: bool = False
    commentary: str = ""

@dataclass
class BatterStats:
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    out: bool = False
    def strike_rate(self) -> float:
        return (self.runs * 100.0 / self.balls) if self.balls > 0 else 0.0

@dataclass
class BowlerStats:
    legal_balls: int = 0
    runs_conceded: int = 0
    wickets: int = 0
    def economy(self) -> float:
        return (self.runs_conceded * 6.0 / self.legal_balls) if self.legal_balls > 0 else 0.0

@dataclass(frozen=True)
class MatchSnapshot:
    match_id: str
    status: MatchStatus
    score_line: str
    result: str | None
    last_commentary: str

class MatchSubscriber(Protocol):
    def on_update(self, snapshot: MatchSnapshot) -> None: ...

class Innings:
    def __init__(self, batting_team: str, bowling_team: str, max_overs: int, target: int | None = None) -> None:
        self.batting_team, self.bowling_team = batting_team, bowling_team
        self.max_balls = max_overs * 6
        self.target = target
        self.total_runs = 0
        self.wickets = 0
        self.legal_balls = 0
        self.batting: dict[str, BatterStats] = {}
        self.bowling: dict[str, BowlerStats] = {}
        self.commentary: list[str] = []

    @property
    def overs_str(self) -> str:
        return f"{self.legal_balls // 6}.{self.legal_balls % 6}"

    @property
    def is_complete(self) -> bool:
        return self.wickets >= 10 or self.legal_balls >= self.max_balls or (
            self.target is not None and self.total_runs > self.target
        )

    def apply_ball(self, b: BallEvent) -> None:
        if self.is_complete:
            raise ValueError("Innings already complete")
        bat = self.batting.setdefault(b.batter_id, BatterStats())
        if bat.out:
            raise ValueError("Batter already dismissed")
        bowl = self.bowling.setdefault(b.bowler_id, BowlerStats())
        is_legal = b.extra_type not in (ExtraType.WIDE, ExtraType.NO_BALL)
        penalty = 1 if not is_legal else 0
        total_ball_runs = b.runs_off_bat + penalty + b.extra_runs
        self.total_runs += total_ball_runs
        if is_legal:
            self.legal_balls += 1
            bat.balls += 1
            bowl.legal_balls += 1
        bat.runs += b.runs_off_bat
        bat.fours += 1 if b.runs_off_bat == 4 else 0
        bat.sixes += 1 if b.runs_off_bat == 6 else 0
        if b.extra_type in (ExtraType.NONE, ExtraType.WIDE, ExtraType.NO_BALL):
            bowl.runs_conceded += total_ball_runs
        if b.is_wicket:
            self.wickets += 1
            bat.out = True
            bowl.wickets += 1
        if b.commentary:
            self.commentary.append(b.commentary)
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Overs & extras accounting:** Bowl 5 legal balls, 1 wide (+1 run, overs stays `0.5`), 1 no-ball (+1 + 4 off bat, overs stays `0.5`), then 1 legal dot ball; assert overs is `1.0` (never `0.6`) and bowler runs include wide/no-ball but exclude byes.
  - **Mid-over chase completion:** Innings 1 ends at `120`; in Innings 2 at `119/2 (18.2)`, batter hits a 4; assert match immediately transitions to `COMPLETED` with winner declared and any subsequent ball is rejected.
  - **Zero-ball rate guards & dismissed batter check:** Query `strike_rate()` and `economy()` before any legal ball (assert `0.0`, no `ZeroDivisionError`); recording a ball for an already-out batter raises cleanly.
  - **Concurrent reader snapshot consistency:** One scorer thread streams 120 balls while 8 reader threads call `get_scorecard` in a tight loop; assert every snapshot has consistent `team_runs`, `overs`, and `status` with zero exceptions.
  - **Faulty subscriber isolation:** Attach two subscribers where the first raises `RuntimeError`; assert the second still receives the update and match state stays intact.
