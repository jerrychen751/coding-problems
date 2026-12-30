# Chess Game - Interviewer Spec

- **Source:** lld/systems/todo_chess.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Two-player local chess game on an 8x8 board with standard 16-piece initial setup per side.
  - Strict legal move validation for all six piece types (pawn, rook, knight, bishop, queen, king), including blocking, captures, pinned pieces, and rejecting any move that leaves or puts your own king in check.
  - Turn enforcement, pawn promotion, check detection, checkmate detection, and stalemate detection.
  - Clean programmatic API (plus an optional lightweight text board renderer if time permits).
- **Out of scope:**
  - Castling and en passant for the initial 45-minute baseline (strong mid-round wrench once core checkmate/stalemate works).
  - Draw by threefold repetition, 50-move rule, and insufficient material (unless asked; keep out of MVP).
  - AI/minimax bot opponent, chess clocks/timers, network multiplayer, undo/redo tree, and graphical UI.
  - Persistence and multithreaded concurrency across a single game (single-threaded turn-based engine).

## Opening Prompt (Given Upfront)

Design a two-player chess game on an 8x8 board following standard chess rules, with each player starting with 16 pieces (1 king, 1 queen, 2 rooks, 2 bishops, 2 knights, 8 pawns). The game must validate legal moves per piece, prevent illegal moves, alternate turns, detect checkmate and stalemate, and provide a clean way for players to interact with the game.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Coordinates:** Standard 0-indexed `(row, col)` grid (`0..7` x `0..7`) where White starts on rows `6-7` moving toward row `0` and Black starts on rows `0-1` moving toward row `7` (candidates may alternatively accept algebraic squares `a1`..`h8` mapped onto this grid).
  - **Players and colors:** Exactly two colors (`WHITE`, `BLACK`); `WHITE` always moves first.
  - **Pieces:** Six piece types (`KING`, `QUEEN`, `ROOK`, `BISHOP`, `KNIGHT`, `PAWN`), each owned by a color.
  - **Game status:** Explicit states: `IN_PROGRESS`, `CHECK` (or `IN_PROGRESS` with an `in_check` indicator), `CHECKMATE`, `STALEMATE`, `RESIGNED`.
- **Core Business Rules & Limits**
  - **Movement and blocking:** Sliding pieces (rook, bishop, queen) cannot jump over any piece; knights can jump; no piece can land on a square occupied by a friendly piece.
  - **Pawn rules (MVP):** Pawns move 1 square forward into an empty square, 2 squares forward from their starting rank if both squares are empty, and capture 1 square diagonally forward onto an enemy piece.
  - **Pawn promotion:** When a pawn reaches the opponent's back rank, it must be promoted to `QUEEN`, `ROOK`, `BISHOP`, or `KNIGHT` (defaulting to `QUEEN` if no choice is specified; cannot stay a pawn or become a king).
  - **Self-check prohibition:** A move is legal only if, after applying it, the moving player's own king is not under attack by any enemy piece. This automatically enforces pin rules and king-safety rules.
  - **Checkmate vs. stalemate:** After a legal move, if the next player has zero legal moves: it is `CHECKMATE` if their king is currently in check, and `STALEMATE` if their king is not in check.
  - **Special rules (MVP scope):** Castling, en passant, 50-move rule, and threefold repetition are out of scope for v1 unless we finish early.
- **Exact Boundaries & Edge Cases**
  - **Out-of-bounds coordinates:** Any source or destination outside the 8x8 board is rejected immediately without modifying board state.
  - **Wrong turn / empty square:** Moving from an empty square or moving an opponent's piece is rejected.
  - **No-op move:** Moving a piece to its own current square (`src == dst`) is illegal.
  - **Moves after game over:** Once the game reaches `CHECKMATE`, `STALEMATE`, or `RESIGNED`, all further move attempts are rejected.
  - **King capture prevention:** Because self-check is illegal and checkmate ends the game, a king is never actually captured on the board.
  - **Promotion piece validation:** Passing an invalid promotion target (e.g., `PAWN` or `KING`) or passing a promotion target on a non-promotion move should be rejected cleanly.
- **API, Return Values & Error Contracts**
  - **Making a move:** Expose a clear method such as `make_move(src, dst, promotion=None)` that validates and applies the move, advances the turn, updates game status, and returns the move result / updated game status (or raises/returns a clear error on illegal moves).
  - **Query methods:** Support querying current turn, current game status, winner (if checkmate/resigned), board state (read-only snapshot so callers cannot mutate pieces directly), and optionally legal moves for a square.
  - **Atomicity of validation:** Simulating a move to test self-check or checkmate must never corrupt the live board state (captured pieces and positions must be restored cleanly).
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** No clocks or move timers required.
  - **Concurrency:** Single-threaded game loop; concurrent moves on the same game are not required, though multiple independent game instances should not share mutable global state.
- **Scale & Non-Functional Targets**
  - **Target scale:** Standard 8x8 board (64 squares, <= 32 pieces); checkmate/stalemate checks happen after every ply.
  - **Latency expectations:** Move validation and checkmate detection must be instantaneous (sub-millisecond per move) without excessive deep-copy overhead if avoidable.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Piece rule placement:** If asked whether movement logic belongs inside each `Piece` subclass or inside a centralized move-validator/board service, reflect back: "What tradeoffs do you see when a move depends on board state like pins, checks, or future rules like castling?"
- **Simulating moves for check safety:** If asked whether to copy the whole board or apply-and-undo the move in place, ask what tradeoffs they see in bug risk vs. performance.
- **Checking if a king is attacked:** If asked whether to scan all enemy pieces' moves or scan outward from the king's square along rays and knight offsets, ask which is simpler to keep bug-free and faster.
- **Game vs. Board responsibilities:** If asked where turn tracking and move history should live, ask how they would separate pure board geometry from game lifecycle rules.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Castling and en passant):** Add standard castling (king and rook unmoved, empty squares between, king not in check, king does not pass through or land on an attacked square) and en passant (must occur immediately after an enemy pawn's two-square advance). What extra state must the board or game now track, and how does undo/simulation handle them?
- **Wrench 2 (Undo move and threefold repetition):** Players can now undo moves, and the game must detect draw by threefold repetition (same board layout, active turn, and castling/en-passant rights). What breaks in your current move representation?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Your rook movement check works, so what happens when a rook is pinned in front of its own king and tries to capture horizontally?
- **Level 2 (Constraint or property reminder):** Piece geometry only tells you candidate (pseudo-legal) moves; true legality depends on whether the moving side's king is safe after the move is applied.
- **Level 3 (Conceptual pivot):** Split move validation into two layers: pseudo-legal move generation per piece, followed by a king-safety filter that tentatively applies the move, tests `is_in_check(player)`, and reverts cleanly.
- **Level 4 (Direct rescue):** Keep `Piece.pseudo_legal_moves(board, pos)` for movement geometry, implement `is_square_attacked(pos, by_color)` to power `is_in_check(color)`, filter candidate moves via apply-check-revert, and detect checkmate/stalemate by checking whether the next player has any legal move across all their pieces.

## Optimal Clarifying Questions (Candidate Checklist)

- **Special chess rules in v1 scope:** "Should the initial 45-minute baseline include castling, en passant, 50-move rule, and threefold repetition, or focus on standard piece moves, pins, pawn promotion, checkmate, and stalemate?" -> Default: standard moves + pins/self-check + promotion + checkmate/stalemate; defer castling/en passant as follow-up.
- **Coordinate system and board orientation:** "Should the API accept 0-indexed `(row, col)` tuples or algebraic notation like `e2`?" -> Default: 0-indexed `(row, col)` with White on rows 6-7 and Black on rows 0-1.
- **Pawn promotion contract:** "How does the caller pick the promoted piece when a pawn reaches the last rank?" -> Default: optional `promotion: PieceType | None = None` defaulting to `QUEEN`, allowing `{QUEEN, ROOK, BISHOP, KNIGHT}` and rejecting invalid types or non-promotion promotions.
- **Interaction style (API vs. CLI loop):** "Do you want a programmatic engine (`make_move`, `status`, `legal_moves`) rather than a blocking stdin loop?" -> Default: pure programmatic API for clean automated testing.
- **Game termination and resignation:** "What exact statuses should the engine expose, and should moves after game over be rejected?" -> Default: `IN_PROGRESS`, `CHECK`, `CHECKMATE`, `STALEMATE`, `RESIGNED`; reject moves once terminal.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `Color(Enum)`: `WHITE`, `BLACK` (with `opponent` property).
  - `PieceType(Enum)`: `KING`, `QUEEN`, `ROOK`, `BISHOP`, `KNIGHT`, `PAWN`.
  - `GameStatus(Enum)`: `IN_PROGRESS`, `CHECK`, `CHECKMATE`, `STALEMATE`, `RESIGNED`.
  - `Piece` (frozen dataclass): `color: Color`, `kind: PieceType`.
  - `Move` (frozen dataclass): `src: tuple[int, int]`, `dst: tuple[int, int]`, `promotion: PieceType | None = None`.
  - `Board`: owns `grid: list[list[Piece | None]]` (`8x8`, composition) and `king_pos: dict[Color, tuple[int, int]]`; methods `pseudo_legal_moves(pos)`, `is_square_attacked(pos, by_color)`, `is_in_check(color)`, `apply_move(move) -> tuple[Piece, Piece | None]`, `undo_move(move, moved, captured)`.
  - `ChessGame`: owns `board: Board` (`1 -> 1`), `turn: Color`, `status: GameStatus`, `winner: Color | None`, `history: list[Move]`; methods `legal_moves(pos)`, `make_move(src, dst, promotion=None)`, `resign(color)`, `board_snapshot()`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/chessgame/`) creates 14 separate Java-ported files (6 tiny piece-subclass files, a thin `Player` wrapper, and a blocking `input()` loop inside `Game.start()`) while completely missing pin/self-check filtering and real checkmate/stalemate checks.
  - For a 45-minute Python interview, use one immutable `Piece(color, kind)` dataclass with a compact dispatch table for pseudo-legal movement and ray-based `is_square_attacked` checks, spending the time budget on bulletproof king-safety simulation (`apply` -> `is_in_check` -> `undo`), promotion, and checkmate/stalemate.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `8x8` list-of-lists grid plus cached `king_pos: dict[Color, tuple[int, int]]` so `is_in_check` never scans 64 squares to find the king.
  - Key invariants: each side has exactly 1 king on the board matching `king_pos[color]`; after every accepted move, the mover's own king is not under attack; simulation via `apply_move`/`undo_move` leaves `grid` and `king_pos` bit-for-bit identical if a candidate move is rejected.
  - Concurrency boundary: single-threaded turn-based engine; zero mutable class-level globals so multiple `ChessGame` instances remain isolated.
  - Complexity: `is_square_attacked` O(1) bounded by <= 28 ray/knight checks; `make_move` O(1) bounded by <= 16 pieces x <= 27 pseudo-legal moves per ply (sub-millisecond).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum

Pos = tuple[int, int]

class Color(Enum):
    WHITE = "white"
    BLACK = "black"
    @property
    def opponent(self) -> Color:
        return Color.BLACK if self == Color.WHITE else Color.WHITE

class PieceType(Enum):
    KING = "K"
    QUEEN = "Q"
    ROOK = "R"
    BISHOP = "B"
    KNIGHT = "N"
    PAWN = "P"

class GameStatus(Enum):
    IN_PROGRESS = "in_progress"
    CHECK = "check"
    CHECKMATE = "checkmate"
    STALEMATE = "stalemate"
    RESIGNED = "resigned"

@dataclass(frozen=True)
class Piece:
    color: Color
    kind: PieceType

@dataclass(frozen=True)
class Move:
    src: Pos
    dst: Pos
    promotion: PieceType | None = None

class Board:
    def __init__(self) -> None:
        self.grid: list[list[Piece | None]] = [[None] * 8 for _ in range(8)]
        self.king_pos: dict[Color, Pos] = {}
        self._setup_standard()

    def _setup_standard(self) -> None:
        back = [PieceType.ROOK, PieceType.KNIGHT, PieceType.BISHOP, PieceType.QUEEN,
                PieceType.KING, PieceType.BISHOP, PieceType.KNIGHT, PieceType.ROOK]
        for c, kind in enumerate(back):
            self.grid[0][c] = Piece(Color.BLACK, kind)
            self.grid[1][c] = Piece(Color.BLACK, PieceType.PAWN)
            self.grid[6][c] = Piece(Color.WHITE, PieceType.PAWN)
            self.grid[7][c] = Piece(Color.WHITE, kind)
        self.king_pos = {Color.BLACK: (0, 4), Color.WHITE: (7, 4)}

    def apply_move(self, move: Move) -> tuple[Piece, Piece | None]:
        sr, sc = move.src
        dr, dc = move.dst
        moved = self.grid[sr][sc]
        assert moved is not None
        captured = self.grid[dr][dc]
        placed = Piece(moved.color, move.promotion) if move.promotion else moved
        self.grid[sr][sc] = None
        self.grid[dr][dc] = placed
        if moved.kind == PieceType.KING:
            self.king_pos[moved.color] = move.dst
        return moved, captured

    def undo_move(self, move: Move, moved: Piece, captured: Piece | None) -> None:
        sr, sc = move.src
        dr, dc = move.dst
        self.grid[sr][sc] = moved
        self.grid[dr][dc] = captured
        if moved.kind == PieceType.KING:
            self.king_pos[moved.color] = move.src

    def is_square_attacked(self, pos: Pos, by_color: Color) -> bool:
        r, c = pos
        for dr, dc in ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < 8 and 0 <= nc < 8:
                p = self.grid[nr][nc]
                if p and p.color == by_color and p.kind == PieceType.KNIGHT:
                    return True
        pawn_dir = 1 if by_color == Color.WHITE else -1
        for dc in (-1, 1):
            nr, nc = r + pawn_dir, c + dc
            if 0 <= nr < 8 and 0 <= nc < 8:
                p = self.grid[nr][nc]
                if p and p.color == by_color and p.kind == PieceType.PAWN:
                    return True
        for dirs, sliders in (
            (((-1,0),(1,0),(0,-1),(0,1)), (PieceType.ROOK, PieceType.QUEEN)),
            (((-1,-1),(-1,1),(1,-1),(1,1)), (PieceType.BISHOP, PieceType.QUEEN)),
        ):
            for dr, dc in dirs:
                nr, nc = r + dr, c + dc
                step = 1
                while 0 <= nr < 8 and 0 <= nc < 8:
                    p = self.grid[nr][nc]
                    if p:
                        if p.color == by_color and (p.kind in sliders or (step == 1 and p.kind == PieceType.KING)):
                            return True
                        break
                    nr, nc, step = nr + dr, nc + dc, step + 1
        return False

    def is_in_check(self, color: Color) -> bool:
        return self.is_square_attacked(self.king_pos[color], color.opponent)

    def pseudo_legal_moves(self, pos: Pos) -> list[Pos]:
        raise NotImplementedError  # Implement per-piece movement geometry here

class ChessGame:
    def __init__(self) -> None:
        self.board = Board()
        self.turn = Color.WHITE
        self.status = GameStatus.IN_PROGRESS
        self.winner: Color | None = None

    def is_move_legal(self, move: Move) -> bool:
        moved, captured = self.board.apply_move(move)
        safe = not self.board.is_in_check(moved.color)
        self.board.undo_move(move, moved, captured)
        return safe
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Pinned piece rejection:** Place a White rook between the White king and a Black rook; assert moving the White rook off the pin line is rejected and board state is completely untouched.
  - **Fool's Mate checkmate detection:** Play `f2->f3`, `e7->e5`, `g2->g4`, `d8->h4`; assert `status == CHECKMATE`, `winner == BLACK`, and subsequent moves are rejected.
  - **Stalemate vs. checkmate:** Set up a cornered king not in check with zero legal moves (e.g., Black king on `a8`, White queen on `b6`, White king on `c8`); assert `status == STALEMATE` and `winner is None`.
  - **Pawn promotion validation:** Advance a White pawn to row `0` with default promotion (becomes `QUEEN`), explicit `KNIGHT` (allowed), `KING`/`PAWN` (rejected), and promotion on a non-last-rank move (rejected).
  - **Sliding obstruction and pawn double-step:** Verify a rook cannot jump an occupied square and a pawn on its start rank cannot double-step through an occupied intermediate square.
