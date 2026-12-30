# Library Management System - Interviewer Spec

- **Source:** lld/systems/todo_library_management.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Managing the book catalog (add, update, remove books/copies) with title, author, ISBN, publication year, and availability status.
  - Searching the catalog by title, author, or ISBN.
  - Managing library members (member ID, name, contact info, active loans, and borrowing history).
  - Borrowing and returning books while enforcing max active loan count, loan duration, and overdue fine calculation.
  - Thread-safe concurrent checkout/return and catalog updates in a single process.
- **Out of scope:**
  - Physical barcode/RFID hardware scanners, shelf/aisle rack mapping, and inter-library transfers.
  - Digital e-books, DRM licensing, real payment gateway integration for fine collection, and email/SMS overdue reminders.
  - Hold/reservation waitlists for checked-out books in v1 (strong mid-round wrench).
  - User authentication, frontend UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design a library management system that lets librarians add, update, and remove books (with title, author, ISBN, publication year, and availability), manage members (with name, member ID, contact info, and borrowing history), and process borrowing and returning of books. The system must enforce borrowing limits (maximum simultaneous books and loan duration), handle concurrent access safely, and stay extensible.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Book title vs. physical copy:** The library can own multiple physical copies of the same ISBN (e.g., 3 copies of *Designing Data-Intensive Applications*). A catalog title holds bibliographic metadata (`isbn`, `title`, `author`, `publication_year`), while each physical copy has a unique `copy_id` and its own availability status (`AVAILABLE`, `BORROWED`, `REMOVED`).
  - **Member:** Unique member ID, name, contact info (email/phone), active/suspended status, active loans, and historical completed loans.
  - **Loan record:** Unique loan ID, member ID, copy ID (and ISBN), borrowed timestamp/date, due date, returned timestamp/date (`None` while active), and computed late fine (integer cents).
- **Core Business Rules & Limits**
  - **Borrowing limits:** Each member can hold at most 5 active borrowed books at a time (configurable, default `max_books = 5`), with a default loan duration of 14 days (`due_date = borrow_date + 14 days`).
  - **Duplicate copy of same ISBN:** A member cannot simultaneously borrow two copies of the exact same ISBN.
  - **Overdue fines:** Returning a copy after `due_date` accrues a flat daily fine (e.g., $1.00 / 100 cents per full overdue day; $0 if returned on or before `due_date`). Recording the fine on the loan/member account is enough (no payment gateway required).
  - **Removing a book/copy:** Librarians cannot remove a copy that is currently `BORROWED`; removing a title/ISBN is rejected while any of its copies are checked out.
  - **Updating book metadata:** Updating title, author, or publication year updates the catalog record without disrupting active loans.
  - **Returning by another member:** Only the member who borrowed the copy (or a librarian closing that specific loan) can return it; returning an already-available copy fails cleanly.
- **Exact Boundaries & Edge Cases**
  - **Due-date boundary:** Returning on the exact due date (`return_date <= due_date`) incurs $0 fine; `return_date > due_date` incurs `(return_date - due_date).days * daily_fine_cents`.
  - **Max-books boundary:** If a member currently holds 4 books, borrowing a 5th succeeds; borrowing a 6th fails cleanly without changing copy availability.
  - **Concurrent last-copy race:** If only 1 copy of an ISBN is `AVAILABLE` and two eligible members try to borrow that ISBN concurrently, exactly one succeeds and the other gets a clean unavailable error.
  - **Concurrent member-cap race:** If a member holds 4/5 books and two concurrent threads try to borrow two different available books for that same member, at most one succeeds and the rejected book stays `AVAILABLE`.
  - **Search behavior:** Case-insensitive substring search on title or author, exact match on ISBN; returns matching titles along with total and currently available copy counts (empty collection if none match).
  - **Unknown IDs / invalid metadata:** Unknown member ID, unknown ISBN/copy ID, empty title/ISBN, or invalid publication year must fail cleanly without mutating state.
- **API, Return Values & Error Contracts**
  - **Catalog operations:** `add_book` / `add_copy`, `update_book`, `remove_copy`, and `search_books` returning read-only summaries.
  - **Borrow and return:** `borrow_book(member_id, isbn)` (or by `copy_id`) returns the created `Loan` receipt (loan ID, copy ID, due date); `return_book(loan_id)` (or `(member_id, copy_id)`) returns the closed `Loan` including `fine_cents`.
  - **Member history:** `get_member_history(member_id)` returns a read-only snapshot of active and past loans so callers cannot mutate internal loan records.
  - **Error semantics:** Fail fast with clear typed errors for unknown member/book, no available copies, borrow limit reached, duplicate ISBN borrowed, copy currently checked out on remove, and returning a non-borrowed copy.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a date/clock provider so 14-day due dates and overdue fine calculations are deterministic in tests.
  - **Concurrency:** Single-process multithreaded; concurrent borrows, returns, and librarian removals touching the same member or ISBN/copy must stay atomic and deadlock-free.
- **Scale & Non-Functional Targets**
  - **Target scale:** Tens of thousands of book titles, ~100,000 physical copies, tens of thousands of members, and hundreds of thousands of historical loan records.
  - **Latency expectations:** Borrowing, returning, and checking a member's active loan count should not scan the entire historical loan log.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Book title vs. physical copy separation:** If asked whether to store `available_count` as an integer on `Book` or model distinct `BookCopy` entities, reflect back: "What tradeoffs do you see when tracking which physical copy a member holds, handling damaged/removed copies, or adding copy-level reservations later?"
- **Lock ordering across Member and Book/Copy:** If asked whether to lock globally or lock both the member and the book/ISBN, ask how they prevent races on the member's 5-book cap alongside the book's last copy without deadlocking.
- **Loan lookup design:** If asked whether to return by `loan_id`, `copy_id`, or `(member_id, isbn)`, ask which API is least ambiguous when a member borrows and returns the same ISBN across multiple months.
- **Fine policy extensibility:** If asked how to support different loan durations or fine tiers (e.g., faculty vs. student, or new-release 7-day books), ask what clean extension point avoids hardcoding `14` and `$1` inside the borrow/return flow.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Reservation / hold waitlist with pickup expiry):** When all copies of an ISBN are checked out, members can place a hold on that ISBN in first-come, first-served order. When a copy is returned, it is held exclusively for the next waiting member for 48 hours (not borrowable by walk-ins) and automatically advances to the next member if unclaimed after 48 hours. How do your copy states and return flow adapt?
- **Wrench 2 (Role-based rules and overdue borrowing freeze):** Members who have any currently overdue book or unpaid fines above $10 are automatically blocked from borrowing new books until the overdue items are returned and fines are settled. Plus, faculty members get 30-day loans and a 15-book cap while students get 14 days and 5 books. What changes in your design?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What breaks if you only track `available_count: int` on `Book` and a librarian needs to remove one damaged copy or verify which specific copy a member returned?
- **Level 2 (Constraint or property reminder):** Borrowing mutates invariants on both the member (active loan cap, no duplicate ISBN) and the catalog copy (available -> borrowed), so both sides must be checked and updated atomically.
- **Level 3 (Conceptual pivot):** Split bibliographic `Book` (ISBN metadata) from individual `BookCopy` instances and `Loan` records, and enforce a consistent lock ordering (for example, always acquire the member lock before the book/ISBN lock) during borrow and return.
- **Level 4 (Direct rescue):** Model `Book`, `BookCopy` (`AVAILABLE`/`BORROWED`/`REMOVED`), `Member` (tracking active loans and history separately), and `Loan`; lock `member` then `book` on `borrow_book`, check `len(active_loans) < max_books`, no duplicate ISBN, and an `AVAILABLE` copy, flip the copy to `BORROWED`, record the loan with `due_date = clock.today() + 14d`, and compute overdue fines from `clock.today() - loan.due_date` on return.

## Optimal Clarifying Questions (Candidate Checklist)

- **Book title vs. physical copy granularity:** "Can the library stock multiple physical copies of the same ISBN, each tracked with its own copy ID and status?" -> Default: yes, `Book` holds bibliographic metadata per ISBN and owns multiple `BookCopy` instances.
- **Borrowing caps, duration, and duplicate ISBNs:** "What are the max simultaneous loans, loan length, and rule against borrowing two copies of the same ISBN?" -> Default: max 5 active books, 14-day loan duration, max 1 active copy per ISBN per member.
- **Overdue fine policy:** "How are late fines calculated and boundary-checked on the due date?" -> Default: `0` cents if `return_date <= due_date`, else `(return_date - due_date).days * 100` cents recorded on the loan/member.
- **Removing books with active loans:** "Can a librarian remove a copy or ISBN that currently has checked-out copies?" -> Default: reject removal while any targeted copy is `BORROWED`.
- **Dual-side concurrency invariants:** "Should concurrent borrows enforce both the member's 5-book cap and the ISBN's last available copy without deadlocking?" -> Default: yes, lock `member` then `book` consistently across borrow and return.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `CopyStatus(Enum)`: `AVAILABLE`, `BORROWED`, `REMOVED`.
  - `BookCopy`: `copy_id: str`, `isbn: str`, `status: CopyStatus = AVAILABLE`.
  - `Book`: `isbn: str`, `title: str`, `author: str`, `publication_year: int`, `copies: dict[str, BookCopy]` (`1 -> *` composition), `lock: Lock`.
  - `Loan`: `loan_id: str`, `member_id: str`, `isbn: str`, `copy_id: str`, `borrow_date: date`, `due_date: date`, `return_date: date | None = None`, `fine_cents: int = 0`.
  - `Member`: `member_id: str`, `name: str`, `contact: str`, `active_loans: dict[str, Loan]` (loan_id -> Loan), `active_isbns: set[str]`, `history: list[Loan]`, `lock: Lock`.
  - `LibrarySystem`: owns `books: dict[str, Book]` (`1 -> *`), `members: dict[str, Member]` (`1 -> *`), `loans: dict[str, Loan]` (`1 -> *`), `max_books: int = 5`, `loan_days: int = 14`, `daily_fine_cents: int = 100`, `today_fn: Callable[[], date]`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/librarymanagementsystem/`) spreads 14 files across two global `Singleton`s (`LibraryManagementSystem`, `TransactionService`), an `ItemFactory` + `Magazine`/`Book` hierarchy, 3 `ItemState` classes (`AvailableState`, `CheckedOutState`, `OnHoldState`), `LibraryItem` observer inheritance, and `SearchStrategy` classes wrapping 1-line substring checks, while omitting dual-side `member -> book` lock ordering and overdue fine calculation.
  - For a 45-minute Python interview, drop the Singletons, `ItemFactory`, `ItemState`, and `SearchStrategy` wrappers; keep clean `Book`/`BookCopy`/`Member`/`Loan` dataclasses with a strict `member.lock -> book.lock` lock hierarchy and an injectable `today_fn`.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `books: dict[str, Book]`, `members: dict[str, Member]`, `loans: dict[str, Loan]`, plus `member.active_loans` and `member.active_isbns` separate from append-only `member.history` so active cap and duplicate-ISBN checks are O(1) without scanning past loans.
  - Key invariants: `len(member.active_loans) <= max_books`; `len(member.active_isbns) == len(member.active_loans)`; a `BookCopy` is `BORROWED` iff exactly one open `Loan` references its `copy_id`; a `REMOVED` copy can never be borrowed, and a `BORROWED` copy can never be removed.
  - Concurrency boundary: every borrow and return acquires `member.lock` first, then `book.lock` (global two-tier order -> deadlock-free). Catalog-only mutations (`update_book`, `remove_copy`) acquire only `book.lock`.
  - Complexity: `borrow_book` O(K_copies) to pick an `AVAILABLE` copy (or O(1) with a `free_copy_ids: set[str]` on `Book`); `return_book` O(1); `get_member_history` O(H); `search_books` O(B) over catalog titles.
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from threading import Lock
from typing import Callable

class CopyStatus(Enum):
    AVAILABLE = "available"
    BORROWED = "borrowed"
    REMOVED = "removed"

@dataclass
class BookCopy:
    copy_id: str
    isbn: str
    status: CopyStatus = CopyStatus.AVAILABLE

@dataclass
class Book:
    isbn: str
    title: str
    author: str
    publication_year: int
    copies: dict[str, BookCopy] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock, repr=False)

@dataclass
class Loan:
    loan_id: str
    member_id: str
    isbn: str
    copy_id: str
    borrow_date: date
    due_date: date
    return_date: date | None = None
    fine_cents: int = 0

@dataclass
class Member:
    member_id: str
    name: str
    contact: str
    active_loans: dict[str, Loan] = field(default_factory=dict)
    active_isbns: set[str] = field(default_factory=set)
    history: list[Loan] = field(default_factory=list)
    lock: Lock = field(default_factory=Lock, repr=False)

class LibrarySystem:
    def __init__(self, today_fn: Callable[[], date], max_books: int = 5, loan_days: int = 14, daily_fine_cents: int = 100) -> None:
        self._today = today_fn
        self._max_books = max_books
        self._loan_days = loan_days
        self._daily_fine = daily_fine_cents
        self._books: dict[str, Book] = {}
        self._members: dict[str, Member] = {}
        self._loans: dict[str, Loan] = {}
        self._seq = 0

    def borrow_book(self, member_id: str, isbn: str) -> Loan:
        member, book = self._members[member_id], self._books[isbn]
        # Always lock Member before Book to prevent deadlocks across borrow/return
        with member.lock:
            with book.lock:
                if len(member.active_loans) >= self._max_books:
                    raise ValueError("Borrow limit reached")
                if isbn in member.active_isbns:
                    raise ValueError("Member already holds a copy of this ISBN")
                copy = next((c for c in book.copies.values() if c.status == CopyStatus.AVAILABLE), None)
                if copy is None:
                    raise ValueError("No available copies")
                today = self._today()
                self._seq += 1
                loan = Loan(f"LN-{self._seq}", member_id, isbn, copy.copy_id, today, today + timedelta(days=self._loan_days))
                copy.status = CopyStatus.BORROWED
                member.active_loans[loan.loan_id] = loan
                member.active_isbns.add(isbn)
                self._loans[loan.loan_id] = loan
                return loan

    def return_book(self, loan_id: str) -> Loan:
        loan = self._loans[loan_id]
        member, book = self._members[loan.member_id], self._books[loan.isbn]
        with member.lock:
            with book.lock:
                if loan_id not in member.active_loans:
                    raise ValueError("Loan already closed")
                today = self._today()
                overdue_days = max(0, (today - loan.due_date).days)
                loan.return_date = today
                loan.fine_cents = overdue_days * self._daily_fine
                book.copies[loan.copy_id].status = CopyStatus.AVAILABLE
                member.active_loans.pop(loan_id)
                member.active_isbns.discard(loan.isbn)
                member.history.append(loan)
                return loan

    def remove_copy(self, isbn: str, copy_id: str) -> None:
        book = self._books[isbn]
        with book.lock:
            copy = book.copies[copy_id]
            if copy.status == CopyStatus.BORROWED:
                raise ValueError("Cannot remove a borrowed copy")
            copy.status = CopyStatus.REMOVED
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Concurrent last-copy race:** ISBN has 1 `AVAILABLE` copy; 8 eligible members borrow concurrently; assert exactly 1 succeeds and 7 fail cleanly.
  - **Concurrent member-cap race:** Member holds 4/5 active books; two threads concurrently borrow `ISBN-A` and `ISBN-B` for that member; assert at most 1 succeeds and the rejected ISBN's copy remains `AVAILABLE`.
  - **Due-date & overdue fine boundaries:** Return on `borrow_date + 14d` (`fine_cents == 0`); return on `borrow_date + 17d` (`fine_cents == 300`); repeat return fails cleanly.
  - **Duplicate ISBN & borrowed-copy removal:** Same member borrowing a second copy of an already-held ISBN fails; librarian calling `remove_copy` on a `BORROWED` copy fails until it is returned.
  - **History immutability & metadata update:** Updating a book's title/author does not disrupt active loans; returning `get_member_history` returns a copy that callers cannot mutate to corrupt internal state.
