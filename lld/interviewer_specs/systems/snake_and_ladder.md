# Snake and Ladder Game - Interviewer Spec

- **Source:** `lld/systems/todo_snake_and_ladder.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Configurable board size (default 100 cells) with validated snakes and ladders, multi-player turn rotation, dice rolling (injectable for deterministic testing), jump resolution, win detection, and a game manager supporting multiple independent concurrent game sessions.
- **Out of scope:** Graphical UI, network/WebSocket multiplayer transport, AI bot players, user accounts/leaderboards, persistence to disk, and power-up cards.

## Opening Prompt (Given Upfront)

Design an in-memory Snake and Ladder game engine. Games are played on a numbered board (typically 100 cells) configured with predefined snakes and ladders. Multiple players take turns rolling dice to advance their pieces, sliding down snakes and climbing up ladders, until a player reaches the final cell. The system should support running multiple independent game sessions concurrently.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Board numbering:** Cells are numbered `1` through `N` (default `N = 100`). Players start off the board at position `0` before their first move.
  - **Snakes and ladders:** Each snake has `(head, tail)` with `1 < head < N` and `1 <= tail < head`. Each ladder has `(start, end)` with `1 <= start < end <= N`.
  - **Players:** A game requires at least 2 players, each with a unique `player_id` within that game session and a current cell position.
  - **Dice:** Default to a single standard 6-sided die returning integers `1` through `6`, configurable by number of dice or sides.
  - **Game sessions:** A top-level manager creates, tracks, and routes turns to independent game sessions keyed by `game_id`.
- **Core Business Rules & Limits**
  - **Exact-finish rule:** Reaching the final cell `N` requires an exact roll. If `current_position + roll > N`, the player stays on their current cell and their turn ends.
  - **Chained jumps:** Validate at board construction that no cell is the start of more than one jumper, no snake has `head == N`, and no chain of jumps creates a cycle. If a jump lands on the start of another jumper, follow the chain until landing on a non-jumper cell.
  - **Shared cells:** Multiple players may occupy the same cell at the same time (no knocking other players back).
  - **Turn order & completion:** Players move in fixed round-robin order. The game ends as soon as the first player lands on cell `N`, recording that player as the winner; subsequent moves on a finished game are rejected.
  - **Extra turn on 6:** Not required in baseline; keep turns strictly one roll per turn unless asked as a follow-up.
- **Exact Boundaries & Edge Cases**
  - **Invalid board definitions:** Reject snakes where `head <= tail` or `head == N` (cannot trap the winning cell), ladders where `start >= end`, out-of-range cells (`< 1` or `> N`), duplicate starting cells for snakes/ladders, or cycles formed by chained jumps.
  - **Wrong player's turn:** If a caller passes a `player_id` who is not the current turn owner, reject the move without advancing the turn.
  - **Single-player or duplicate players:** Reject starting a game with fewer than 2 players or duplicate player IDs.
  - **Small boards:** Boards with `N >= 2` are valid if all snakes and ladders fit strictly within bounds.
  - **Landing on a ladder to `N`:** Climbing a ladder whose top is cell `N` immediately wins the game.
- **API, Return Values & Error Contracts**
  - **Core operations:** `create_game(players, board_config, dice)` -> `game_id`, `play_turn(game_id, player_id)` (or `roll_and_move(game_id)`) -> structured turn result (`player_id`, `roll`, `from_pos`, `to_pos`, `jumped_via`, `winner`, `game_status`), and `get_game_state(game_id)`.
  - **Error handling:** Raise explicit domain errors for unknown `game_id`, invalid board configuration, out-of-turn play, or moving after a game has ended.
  - **Deterministic testing:** Allow passing a custom dice/roller provider so tests can verify exact rolls, snakes, ladders, overshoots, and wins without randomness.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service.
  - **Time:** No wall-clock timers required in baseline.
  - **Concurrency:** Multiple game sessions run concurrently on separate threads, and two threads could mistakenly submit moves to the same session simultaneously. Operations on different game sessions must not block each other, and moves within one session must be serialized safely.
- **Scale & Non-Functional Targets**
  - **Target scale:** Thousands of concurrent game sessions with up to ~10 players per game and boards up to ~1,000 cells.
  - **Performance target:** Each turn executes in constant time (or O(chain length) if chained jumps are enabled), and board validation runs once at board construction.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Modeling snakes and ladders:** One unified jump/portal concept vs. separate `Snake` and `Ladder` types, and how that affects validation and turn-history reporting.
- **Step-by-step turn API vs. autoplay loop:** Exposing an interactive `play_turn()` method driven by callers vs. a blocking `run_game()` loop, and how each impacts testability and multi-session concurrency.
- **Concurrency granularity:** Locking the entire game manager vs. per-session locking so active games never contend with each other.
- **Board immutability & reuse:** Sharing an immutable board template across multiple concurrent game sessions vs. creating a fresh board object per game.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **House rules (bonus roll on 6 + three-6s forfeit):** Add a rule variant where rolling a 6 grants an extra turn, except three consecutive 6s forfeit all three moves and return the player to where their turn started. Ask how turn state and rollback change cleanly.
- **Continue until ranking finishes (N-1 winners):** Instead of ending at the first winner, keep playing until only one player remains, recording 1st/2nd/3rd place rankings while skipping finished players. Ask what changes in turn rotation and win detection.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens in your board setup if a ladder ends at cell 40, a snake starts at cell 40 and goes to cell 15, and another ladder starts at cell 15 and goes to cell 40?
- **Level 2 (Constraint or property reminder):** Two different game sessions share no mutable game state, while two concurrent calls to the same session must preserve turn order. Where does shared state actually live?
- **Level 3 (Conceptual pivot):** Separate static board configuration (validated once at construction, including jump-cycle detection) from per-session mutable game state, and inject the dice source so every rule is unit-testable deterministically.
- **Level 4 (Direct rescue):** Split into `Board` (immutable size + validated jump table), `Dice` (injectable roller), `GameSession` (players, positions, turn index, status, per-session lock, `play_turn`), and `GameManager` (session registry keyed by `game_id`).

## Optimal Clarifying Questions (Candidate Checklist)

- **Exact finish vs. bounce back:** "Does reaching cell `N` require an exact roll (staying put if `pos + roll > N`), and do players start off-board at position `0`?" (Default: yes to both.)
- **Board validation & chained jumps:** "Should board construction reject out-of-bounds jumps, duplicate jump starts, snake heads at `N`, and jump cycles, while resolving valid chains?" (Default: yes.)
- **Interactive turns vs. blocking loop:** "Should the API expose step-by-step `play_turn(game_id, player_id)` with an injectable dice roller rather than an untestable `while True` console loop?" (Default: yes.)
- **House rules scope:** "Are bonus turns on rolling 6 and shared-cell knockback out of scope for the baseline?" (Default: yes, one roll per turn and shared cells allowed.)
- **Multi-session concurrency:** "Should `GameManager` support multiple concurrent games with per-session locking so Game A never blocks Game B?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
GameManager (1)
  -> _sessions: dict[str, GameSession]
  -> _registry_lock: threading.Lock

GameSession (1)
  -> game_id: str, board: Board, dice: DiceRoller (Callable[[], int])
  -> players: tuple[str, ...], positions: dict[str, int]
  -> turn_index: int, status: GameStatus (IN_PROGRESS|FINISHED), winner: str | None
  -> _lock: threading.Lock

Board (immutable) -> size: int, jumps: dict[int, int]  (start_cell -> end_cell, validated cycle-free)
TurnResult (frozen) -> player_id, roll, start_pos, end_pos, winner, status
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Trim AlgoMaster's 11-file hierarchy:** `lld/solutions/python/snakeandladdergame/` creates `BoardEntity` base class plus `Snake` and `Ladder` subclasses, spawns raw daemon threads inside a `Singleton` `GameManager`, and runs a blocking `play()` loop that prints to stdout.
- **Step-by-step deterministic engine:** Replace the blocking `play()` loop with `play_turn(game_id, player_id)` returning a structured `TurnResult`, and inject `dice: Callable[[], int]` so every snake, ladder, overshoot, and win path is 100% unit-testable without mocks or sleeps.
- **Unified validated jump table:** Keep `Snake(head, tail)` / `Ladder(start, end)` validation helpers at `Board.__init__` time, then compile them into a single immutable `jumps: dict[int, int]` so `Board` can be safely shared across thousands of concurrent `GameSession` instances.

### Data Structures, Invariants & Complexity

- **Board jump table:** `jumps: dict[int, int]` validated once at construction via cycle detection (`visited` set per start cell); `resolve(cell)` follows jumps in O(chain length) or pre-flattens every jump to its final destination in O(J) during `__init__` for O(1) runtime turns!
- **Per-session locking:** `_registry_lock` protects `_sessions` creation/lookup only; each `GameSession` has its own `threading.Lock` so concurrent games scale linearly across cores.
- **Key invariants:**
  - Every `player_id` is unique and `len(players) >= 2`; positions stay in `[0, board.size]`.
  - Only `players[turn_index]` may call `play_turn` while `status == IN_PROGRESS`.
  - Landing on `board.size` (directly or via a ladder) sets `status = FINISHED` and `winner = player_id` immediately.
- **Complexity:** Board validation O(J) where J is number of snakes + ladders; `play_turn` O(1) time; Space O(J + P) per game.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import random
import threading
from typing import Callable
import uuid


class GameStatus(str, Enum):
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"


@dataclass(frozen=True)
class TurnResult:
    player_id: str
    roll: int
    from_pos: int
    to_pos: int
    winner: str | None
    status: GameStatus


class Board:
    def __init__(self, size: int = 100, snakes: list[tuple[int, int]] = (), ladders: list[tuple[int, int]] = ()) -> None:
        if size < 2:
            raise ValueError("Board size must be >= 2")
        self.size = size
        raw_jumps: dict[int, int] = {}
        for head, tail in snakes:
            if not (1 <= tail < head < size) or head in raw_jumps:
                raise ValueError(f"Invalid snake ({head}, {tail})")
            raw_jumps[head] = tail
        for start, end in ladders:
            if not (1 <= start < end <= size) or start in raw_jumps:
                raise ValueError(f"Invalid ladder ({start}, {end})")
            raw_jumps[start] = end
        self._resolved: dict[int, int] = {}
        for src in raw_jumps:
            cur, seen = src, set()
            while cur in raw_jumps:
                if cur in seen:
                    raise ValueError(f"Jump cycle detected at cell {cur}")
                seen.add(cur)
                cur = raw_jumps[cur]
            self._resolved[src] = cur

    def resolve(self, cell: int) -> int:
        return self._resolved.get(cell, cell)


class GameSession:
    def __init__(self, board: Board, players: list[str], dice: Callable[[], int] | None = None) -> None:
        if len(players) < 2 or len(set(players)) != len(players):
            raise ValueError("Need at least 2 unique players")
        self._board = board
        self._players = tuple(players)
        self._dice = dice or (lambda: random.randint(1, 6))
        self._positions = {p: 0 for p in players}
        self._turn = 0
        self.status = GameStatus.IN_PROGRESS
        self.winner: str | None = None
        self._lock = threading.Lock()

    def play_turn(self, player_id: str) -> TurnResult:
        with self._lock:
            if self.status != GameStatus.IN_PROGRESS:
                raise ValueError("Game already finished")
            if self._players[self._turn] != player_id:
                raise ValueError("Not this player's turn")
            roll = self._dice()
            start_pos = self._positions[player_id]
            target = start_pos + roll
            end_pos = start_pos if target > self._board.size else self._board.resolve(target)
            self._positions[player_id] = end_pos
            if end_pos == self._board.size:
                self.status = GameStatus.FINISHED
                self.winner = player_id
            else:
                self._turn = (self._turn + 1) % len(self._players)
            return TurnResult(player_id, roll, start_pos, end_pos, self.winner, self.status)
```

### Must-Pass Verification & Edge-Case Tests

- **Board cycle & invalid jumper rejection:** Snake `(100, 50)`, ladder `(40, 20)`, duplicate jump start `(10, 30)` + `(10, 20)`, and cycle `ladder(15, 40) + snake(40, 15)` all raise `ValueError` during `Board(...)` construction.
- **Exact-finish overshoot rule:** Player at cell `98` rolls `5` on a 100-cell board -> stays at `98`, turn advances to next player; later rolls `2` -> wins immediately.
- **Ladder directly to winning cell:** Player lands on ladder `(90, 100)` -> immediately ends game with `status == FINISHED` and `winner == player_id`; any further `play_turn` raises `ValueError`.
- **Out-of-turn guard & shared cells:** Player 2 rolling on Player 1's turn raises `ValueError` without changing turn index; two players landing on cell `25` coexist peacefully.
- **Concurrent multi-session isolation:** Two threads drive turns on separate `GameSession` instances sharing the same immutable `Board` -> zero interference and deterministic final states.
