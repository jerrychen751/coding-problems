# Tic-Tac-Toe Game - Interviewer Spec

- **Source:** `lld/systems/todo_tic_tac_toe.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Configurable `N x N` board (default `3 x 3`), two players with distinct marks (`X` and `O`), turn enforcement, move validation, win and draw detection, clean separation of game engine from a simple CLI/text renderer, and game reset/replay support.
- **Out of scope:** Network multiplayer, graphical GUI frameworks, minimax/AI opponent (kept as optional wrench), user authentication, and persistent match history databases.

## Opening Prompt (Given Upfront)

Design a Tic-Tac-Toe game played on a 3x3 grid by two players taking turns placing X and O. The first player to place three of their symbols in a row (horizontally, vertically, or diagonally) wins; if all cells fill with no winner, the game ends in a draw. Include a simple user interface to display the grid and accept moves, validate legal turns and moves, and detect and announce the winner or draw.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Board size:** Default to a `3 x 3` grid, but keep the board dimension configurable (`N >= 3`) so larger `N x N` boards work cleanly without hardcoding 8 winning triples.
  - **Coordinates:** Use 0-indexed `(row, col)` coordinates in `[0, N - 1]` for the engine API (a CLI layer can accept 0-indexed or 1-indexed input and translate cleanly).
  - **Players & marks:** Exactly two players in baseline, one assigned `X` and the other `O`, with `X` moving first (and `reset()` clearing the grid and resetting the turn back to `X`).
  - **Game state:** Track status (`IN_PROGRESS`, `WON`, `DRAW`), current turn player, winner (if any), and total moves played.
- **Core Business Rules & Limits**
  - **Turn enforcement:** Players strictly alternate turns. Attempting to move out of turn is rejected without changing the board.
  - **Move legality:** A cell can only be marked if it is inside bounds, currently empty, and the game is still `IN_PROGRESS`.
  - **Win condition:** For an `N x N` board, a player wins immediately when they complete an entire row, column, main diagonal, or anti-diagonal of length `N`.
  - **Draw condition:** If `N * N` moves have been played and the last move did not produce a win, the game ends immediately in `DRAW` (if the final 9th move completes a line, that move is a `WON`, not a `DRAW`).
  - **UI separation:** Keep core game rules and board state completely decoupled from console I/O so the engine can be unit-tested programmatically without reading `stdin` or parsing `stdout`.
- **Exact Boundaries & Edge Cases**
  - **Win on the final empty cell:** The 9th move on a `3 x 3` board that completes a row/column/diagonal must report `WON`, not `DRAW`.
  - **Move after game over:** Any move submitted once status is `WON` or `DRAW` is rejected cleanly without mutating the board or changing the winner.
  - **Out-of-bounds or occupied cell:** Reject negative coordinates, coordinates `>= N`, or cells already occupied, keeping the turn on the same player so they can retry.
  - **Malformed CLI input:** In the CLI loop, non-integer or malformed coordinate input displays a friendly error and re-prompts without crashing the game.
  - **Invalid player setup:** Reject two players sharing the same symbol or empty player names.
- **API, Return Values & Error Contracts**
  - **Core operations:** `make_move(player, row, col)` -> move result / updated game status, `get_status()`, `get_winner()`, `get_current_player()`, `get_board_snapshot()`, `reset()`, plus a thin CLI runner (`play_cli()`) calling the engine.
  - **Error handling:** Raise explicit domain errors (e.g., `InvalidMoveError` / `ValueError`) for out-of-bounds, occupied cell, wrong player turn, or game-already-over; catch them cleanly at the CLI layer.
  - **Encapsulation:** `get_board_snapshot()` returns a read-only view or copy of the grid so external callers cannot overwrite cells directly.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time:** No timers required in baseline.
  - **Concurrency:** Single-threaded turn-based game is the baseline; optional brief discussion on protecting `make_move` if two clients submit moves concurrently in an online session.
- **Scale & Non-Functional Targets**
  - **Board size scalability:** Checking for a winner after a move should work cleanly for arbitrary `N x N` (ideally O(1) per move rather than scanning all `N^2` cells every turn).
  - **Code clarity:** Emphasize clean class boundaries, zero duplicated win-checking logic, and thorough unit tests covering rows, columns, both diagonals, last-move win, draw, and illegal moves.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Win-detection complexity:** Scanning the affected row/col/diagonals in O(N) vs. tracking per-player row, column, and diagonal counters for O(1) win checks on an `N x N` board.
- **Undo / move history:** Recording a move history to support `undo()` vs. keeping only current grid state (and how undo affects O(1) win counters and terminal game states).
- **UI decoupling:** Passing an injectable renderer/input adapter vs. keeping a thin CLI controller outside the engine, and how to test game logic independently.
- **Error signaling for illegal moves:** Raising typed exceptions vs. returning a `MoveResult(ok, reason, status)` object.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Generalized `M x N` board with `K`-in-a-row and 3+ players:** Change the game so `K` can be smaller than the board dimension (e.g., `10 x 10` board, 5 in a row to win, like Gomoku) with 3 players (`X`, `O`, `Z`). Ask why per-row/col O(1) counters break and how win detection must adapt.
- **Undo last move + pluggable bot player:** Add an `undo()` command (including undoing only while the game is in progress, or rolling back safely) and support an automated player that plugs into the same `Player` interface as a human player without changing `Game` rules.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens in your `make_move` logic if Player X places the 9th and final mark on the board and it completes the anti-diagonal?
- **Level 2 (Constraint or property reminder):** Checking the whole board works for `3 x 3`, yet a move at `(row, col)` can only complete lines passing through `(row, col)`. And how would you write unit tests if `input()` and `print()` live inside your game class?
- **Level 3 (Conceptual pivot):** Separate `Board`, `Game` (state machine + turn/win rules), and the console UI controller; evaluate win conditions before draw, and track counts per row, column, and the two diagonals (or scan only the affected lines) to generalize cleanly to `N x N`.
- **Level 4 (Direct rescue):** Create `Mark`/`GameStatus` enums, `Board(size=3)` storing cells and row/col/diag counters for O(1) win detection, `Game` owning players, turn index, status, and `make_move(player, row, col)` (checking win before `moves == N*N` draw), and a separate `ConsoleUI` loop that formats the board and catches move errors.

## Optimal Clarifying Questions (Candidate Checklist)

- **Configurable board size:** "Should we default to `3 x 3` while keeping `N x N` (`N >= 3`) configurable so win detection generalizes cleanly?" (Default: yes, O(1) win counters work for any `N x N`.)
- **Coordinates & first player:** "Should the engine use 0-indexed `(row, col)` with `X` moving first, while any CLI wrapper translates human input?" (Default: yes.)
- **Decoupled engine vs. CLI UI:** "Should the core `Game`/`Board` engine have zero `input()`/`print()` calls so all game rules are unit-testable programmatically, with a thin optional CLI controller?" (Default: yes.)
- **Last-move win precedence:** "If the final empty cell (`N * N`-th move) completes a winning line, should the outcome be `WON` rather than `DRAW`?" (Default: yes, always check win before draw.)
- **Invalid move handling:** "Should out-of-bounds, occupied-cell, wrong-turn, or post-game moves raise a clear error without changing whose turn it is?" (Default: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
Game (1)
  -> board: Board(size: int, grid: list[list[Mark | None]], rows/cols/diag/anti_diag counters, moves_count: int)
  -> players: tuple[Player, Player]      (Player(name, mark: Mark.X | Mark.O))
  -> current_idx: int
  -> status: GameStatus (IN_PROGRESS | WON | DRAW)
  -> winner: Player | None

ConsoleUI (thin adapter, optional) -> wraps Game, renders get_board_snapshot(), catches ValueError
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Collapse AlgoMaster's 16-file over-engineering:** `lld/solutions/python/tictactoe/` creates `Cell`, `Symbol`, `Board`, `GameState` subclasses, `GameObserver`, `GameSubject`, `Scoreboard`, `WinningStrategy` subclasses (`RowWinningStrategy`, `ColWinningStrategy`, `DiagWinningStrategy`), and a `Singleton` `TicTacToeSystem` across 16 files for a 3x3 board game!
- **O(1) win detection in 10 lines:** Keeping signed integer counters (`+1` for `X`, `-1` for `O`) in `rows[N]`, `cols[N]`, `diag`, and `anti_diag` detects any `N x N` win in O(1) time without 3 Strategy classes or scanning all cells.
- **No `Cell` wrapper class needed:** A grid of `Mark | None` is cleaner, uses less memory, and renders trivially into an immutable tuple-of-tuples snapshot.

### Data Structures, Invariants & Complexity

- **Board counters:** `rows = [0] * N`, `cols = [0] * N`, `diag = 0`, `anti_diag = 0`. Placing `X` adds `+1` (`O` adds `-1`) to `rows[r]`, `cols[c]`, `diag` if `r == c`, and `anti_diag` if `r + c == N - 1`. Player wins iff `abs(counter) == N` for any updated counter.
- **Key invariants:**
  - `moves_count ==` number of non-`None` cells in `grid`.
  - Win is evaluated strictly BEFORE `moves_count == N * N` draw check.
  - Failed moves never mutate `grid`, counters, `moves_count`, or `current_idx`.
  - Once `status != IN_PROGRESS`, no further moves are accepted until `reset()`.
- **Complexity:** `make_move` is O(1) time; `get_board_snapshot` and `reset` are O(N^2); Space O(N^2).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum


class Mark(str, Enum):
    X = "X"
    O = "O"


class GameStatus(str, Enum):
    IN_PROGRESS = "IN_PROGRESS"
    WON = "WON"
    DRAW = "DRAW"


@dataclass(frozen=True)
class Player:
    name: str
    mark: Mark


class Board:
    def __init__(self, size: int = 3) -> None:
        if size < 3:
            raise ValueError("Board size must be >= 3")
        self.size = size
        self.reset()

    def reset(self) -> None:
        self._grid: list[list[Mark | None]] = [[None] * self.size for _ in range(self.size)]
        self._rows = [0] * self.size
        self._cols = [0] * self.size
        self._diag = 0
        self._anti_diag = 0
        self.moves = 0

    def place_and_check_win(self, row: int, col: int, mark: Mark) -> bool:
        if not (0 <= row < self.size and 0 <= col < self.size):
            raise ValueError("Move out of bounds")
        if self._grid[row][col] is not None:
            raise ValueError("Cell already occupied")
        self._grid[row][col] = mark
        self.moves += 1
        delta = 1 if mark == Mark.X else -1
        self._rows[row] += delta
        self._cols[col] += delta
        if row == col:
            self._diag += delta
        if row + col == self.size - 1:
            self._anti_diag += delta
        return (
            abs(self._rows[row]) == self.size
            or abs(self._cols[col]) == self.size
            or abs(self._diag) == self.size
            or abs(self._anti_diag) == self.size
        )

    def snapshot(self) -> tuple[tuple[Mark | None, ...], ...]:
        return tuple(tuple(row) for row in self._grid)


class Game:
    def __init__(self, p1: Player, p2: Player, size: int = 3) -> None:
        if p1.mark == p2.mark or not p1.name.strip() or not p2.name.strip():
            raise ValueError("Players must have unique marks and non-empty names")
        self._players = (p1, p2) if p1.mark == Mark.X else (p2, p1)
        self._board = Board(size)
        self._turn = 0
        self.status = GameStatus.IN_PROGRESS
        self.winner: Player | None = None

    def make_move(self, player: Player, row: int, col: int) -> GameStatus:
        if self.status != GameStatus.IN_PROGRESS:
            raise ValueError("Game is already over")
        if player != self._players[self._turn]:
            raise ValueError("Not this player's turn")
        if self._board.place_and_check_win(row, col, player.mark):
            self.status = GameStatus.WON
            self.winner = player
        elif self._board.moves == self._board.size * self._board.size:
            self.status = GameStatus.DRAW
        else:
            self._turn = 1 - self._turn
        return self.status
```

### Must-Pass Verification & Edge-Case Tests

- **Win on all 4 line directions:** Row win, column win, main-diagonal win, and anti-diagonal win all report `GameStatus.WON` with exact winner on both `3 x 3` and `4 x 4` boards.
- **Last-move (9th cell) win vs. draw:** Filling the 9th cell to complete a diagonal returns `GameStatus.WON` (never `DRAW`); filling all 9 cells with no line returns `GameStatus.DRAW` and `winner is None`.
- **Illegal move preserves turn:** Out-of-bounds `(-1, 0)` / `(3, 0)`, occupied cell, or wrong player raises `ValueError` and leaves `current_player` unchanged so the valid player can retry.
- **Post-game immutability & reset:** Any `make_move` after `WON` or `DRAW` raises `ValueError`; calling `reset()` clears all cells/counters and restores `X` as first player.
- **Snapshot isolation:** `snapshot()` returns immutable nested tuples so callers cannot corrupt the internal board grid.
