# Online Auction System - Interviewer Spec

- **Source:** lld/systems/todo_auction.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Lightweight user registration and session/identity lookup (no password hashing or OAuth).
  - Creating auction listings with item name, description, category, starting price, and duration/end time.
  - Browsing and searching active listings by item name, category, and price range.
  - Placing bids on active listings, enforcing strictly higher bids, updating the current highest bid, and notifying outbid/participating bidders via a mockable notification interface.
  - Closing expired auctions and determining the winner (or marking unsold if no bids were placed).
  - Thread-safe concurrent bidding on the same listing.
- **Out of scope:**
  - Real payment capture, escrow holds, invoicing, shipping, and dispute resolution.
  - Real email/SMS/push delivery infrastructure, WebSockets, and UI pages.
  - Proxy/automatic max-bidding (save as a mid-round wrench) and buy-it-now pricing.
  - Persistent database storage and full-text relevance ranking engines.

## Opening Prompt (Given Upfront)

Design an online auction system where users can register and log in, create auction listings with item details, starting price, and duration, browse and search listings by criteria such as name, category, and price range, and place bids on active listings. The system should update the highest bid, notify bidders, end auctions when their duration elapses to declare the highest bidder the winner, handle concurrent bidding safely, and remain extensible.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **User:** Identified by unique user ID, username, and contact/email string; any registered user can act as a seller on one listing and a bidder on another.
  - **Auction listing:** Has a unique listing ID, seller ID, item name, description, category, starting price, start time, end time, status (`ACTIVE`, `CLOSED`, `CANCELED`), current highest bid, and bid history.
  - **Bid:** Has a unique bid ID, listing ID, bidder ID, amount, and timestamp.
  - **Notifications:** Delivered through a pluggable notifier interface that receives recipient user IDs and event messages (e.g., outbid, auction won, auction ended).
- **Core Business Rules & Limits**
  - **Minimum valid bid:** The first bid must be at least the starting price (`amount >= starting_price`). Every subsequent bid must exceed the current highest bid by at least `$1` (`100` cents minimum increment).
  - **Self-bidding:** A seller cannot bid on their own auction listing.
  - **Consecutive self-outbid:** Reject a bidder from outbidding themselves when they are already the current highest bidder.
  - **Who gets notified:** When a new highest bid is placed, notify the previously highest bidder (outbid notice); when the auction closes, notify the seller and the winning bidder (if any).
  - **Auction cancellation:** A seller may cancel a listing only if it is active and has zero bids; once a bid exists, cancellation is disallowed.
  - **Bid retraction:** Placed bids are binding and cannot be retracted.
- **Exact Boundaries & Edge Cases**
  - **Exact end-time boundary:** Use half-open `[start_time, end_time)` semantics: a bid with `timestamp < end_time` is valid; a bid at `timestamp >= end_time` is rejected and treats the auction as ended.
  - **No bids at close:** If an auction reaches `end_time` with zero bids, it transitions to `CLOSED` with no winner (`winner = None`).
  - **Concurrent tie bids:** If two users submit the exact same valid amount concurrently, exactly one succeeds and the second is rejected as no longer exceeding the highest bid.
  - **Zero or negative prices/durations:** Listing creation must reject `starting_price <= 0` or `duration <= 0`.
  - **Search matching:** Name search is case-insensitive substring match; price range `[min_price, max_price]` is inclusive and filters against the current effective price (current highest bid if any, otherwise starting price); default search returns only `ACTIVE` non-expired listings.
  - **Duplicate close:** Closing an already-closed auction is idempotent and must not send duplicate winner notifications.
- **API, Return Values & Error Contracts**
  - **Bid placement:** Returns the accepted bid (or updated listing summary) on success; fails cleanly with specific errors for expired/closed auction, bid too low, seller self-bid, or unknown user/listing.
  - **Search:** Returns matching active listings (empty collection if none match).
  - **Winner query:** Reading a listing after `end_time` should never show it as active; it must reflect the finalized `CLOSED` status and winner accurately even if no background job has run yet.
  - **Monetary precision:** Represent currency as integer cents (or fixed-precision Decimal) to prevent floating-point rounding drift.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock (or pass timestamps) so expiration boundaries and notifications can be tested deterministically without sleeping.
  - **Concurrency:** Single-process multithreaded; concurrent bids and close checks on the same listing must be serialized so bid history, highest bid, and outbid notifications stay consistent.
- **Scale & Non-Functional Targets**
  - **Target scale:** Thousands of active listings, tens of thousands of users, and bursts of hundreds of concurrent bids on a hot listing right before closing.
  - **Latency expectations:** Placing a bid must not scan all listings; closing checks and bid validation should be fast even on popular auctions.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Auction expiration mechanism:** If asked whether to close auctions lazily on access/bid or via a background scheduler thread, reflect back: "What correctness or notification-timeliness tradeoffs do you see with each, and how would you handle both?"
- **Notification execution:** If asked whether notifications should fire synchronously inside the bid lock or asynchronously after commit, ask what happens if a slow or failing notifier runs while holding a lock.
- **Locking scope:** If asked whether to use one global lock or per-auction locks, ask how contention behaves during a hot auction and where global coordination is still needed (e.g., listing creation/search).
- **Search filtering vs. indexing:** If asked whether to scan active listings or maintain secondary indexes by category/price, ask what query volume justifies the extra update complexity.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Anti-sniping soft close):** Product wants to prevent last-second sniping: any valid bid placed within the final 60 seconds before `end_time` automatically extends `end_time` by 60 seconds (up to a max extension cap of 10 minutes). How does this interact with expiration scheduling and concurrency?
- **Wrench 2 (Proxy / auto-bidding):** Users can now submit a secret maximum bid, and the system automatically bids the minimum increment needed to stay ahead of competing bids up to their max (ties go to the earlier max-bidder). How does your bid model and notification flow adapt?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if an auction's `end_time` passes at `t = 100`, no background sweeper has run yet, and a user places a bid at `t = 101`?
- **Level 2 (Constraint or property reminder):** Correctness of accepting or rejecting a bid depends on the exact clock comparison at bid time, while timely winner notification depends on triggering close even when nobody bids again.
- **Level 3 (Conceptual pivot):** Guard every mutation and read with a lazy expiration check against the injected clock, and treat any background sweep strictly as a trigger for timely closure notifications with an idempotent close transition.
- **Level 4 (Direct rescue):** Give each auction its own lock; inside `place_bid`, first check `now >= end_time` and call an idempotent `close()` if expired; otherwise validate bidder/amount, update `highest_bid`, record the previous winner to notify, release the lock, and dispatch the notification outside the lock.

## Optimal Clarifying Questions (Candidate Checklist)

- **Minimum increment and tie-breaking:** "Must the first bid meet the starting price and subsequent bids beat the current high by a fixed increment, and how are concurrent tie bids resolved?" -> Default: first bid `>= starting_price`, subsequent bids `>= highest + 100 cents`, first thread to acquire the listing lock wins a tie.
- **Expiration boundary and lazy vs. active close:** "Is `end_time` exclusive (`timestamp < end_time`), and should reads/bids enforce closure lazily even before any sweeper runs?" -> Default: half-open `[start_time, end_time)` enforced lazily on every read/bid plus an explicit `close_expired()` trigger.
- **Self-bidding and seller cancellation rules:** "Can a seller bid on their own listing, can a bidder outbid themselves, and can a seller cancel after bids arrive?" -> Default: block seller self-bid, block consecutive self-outbid, allow cancel only with zero bids.
- **Notification recipients and failure isolation:** "Who gets notified on outbid vs. auction close, and should a slow/failing notifier ever roll back a bid?" -> Default: notify previous highest bidder on outbid, seller + winner on close, always outside the lock with error isolation.
- **Search price filter semantics:** "When filtering by `[min_price, max_price]`, do we filter on starting price or current effective price?" -> Default: current effective price (highest bid if present, else starting price) across `ACTIVE` non-expired listings only.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `AuctionStatus(Enum)`: `ACTIVE`, `CLOSED`, `CANCELED`.
  - `User`: `user_id: str`, `username: str`, `email: str`.
  - `Bid`: `bid_id: str`, `listing_id: str`, `bidder_id: str`, `amount_cents: int`, `timestamp: datetime` (immutable).
  - `AuctionListing`: `listing_id: str`, `seller_id: str`, `item_name: str`, `description: str`, `category: str`, `starting_price_cents: int`, `start_time: datetime`, `end_time: datetime`, `status: AuctionStatus`, `highest_bid: Bid | None`, `bids: list[Bid]` (`1 -> *`), `_lock: Lock`.
  - `Notifier(Protocol)`: `notify(user_id: str, message: str) -> None`.
  - `AuctionService`: owns `users: dict[str, User]` (`1 -> *`), `listings: dict[str, AuctionListing]` (`1 -> *`), `notifier: Notifier`, `clock: Callable[[], datetime]`, `min_increment_cents: int = 100`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/onlineauctionsystem/`) makes `AuctionService` a global `Singleton`, spawns a `threading.Timer` per listing (which breaks deterministic testing and still races with late bids unless guarded lazily), makes `User` inherit from `AuctionObserver` (tightly coupling domain models to delivery transport), and skips self-bid / idempotent-close checks.
  - For a 45-minute Python interview, inject `clock` and a 1-method `Notifier` protocol, keep per-listing locks, and enforce lazy expiration on every read/write plus an explicit `sweep_expired()` method that any scheduler can call.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `users: dict[str, User]`, `listings: dict[str, AuctionListing]`; each listing holds `highest_bid` plus an append-only `bids: list[Bid]`.
  - Key invariants: `bids` amounts are strictly increasing by at least `min_increment_cents`; `highest_bid == bids[-1]` whenever `bids` is non-empty; no bid has `timestamp >= end_time`; seller never appears as `bidder_id`; close notifications fire at most once per listing.
  - Concurrency boundary: per-listing `Lock` protects bid validation, highest-bid update, and status transitions (`ACTIVE -> CLOSED` or `ACTIVE -> CANCELED`). Notifications always run after releasing the listing lock inside `try/except` so a slow/broken notifier cannot stall bidding or corrupt state.
  - Complexity: `place_bid` O(1); `close_if_expired` O(1); `search_listings` O(L) over active listings (or O(K) with a category secondary index).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

class AuctionStatus(Enum):
    ACTIVE = "active"
    CLOSED = "closed"
    CANCELED = "canceled"

@dataclass(frozen=True)
class Bid:
    bid_id: str
    listing_id: str
    bidder_id: str
    amount_cents: int
    timestamp: datetime

@dataclass
class AuctionListing:
    listing_id: str
    seller_id: str
    item_name: str
    category: str
    starting_price_cents: int
    start_time: datetime
    end_time: datetime
    status: AuctionStatus = AuctionStatus.ACTIVE
    highest_bid: Bid | None = None
    bids: list[Bid] = field(default_factory=list)
    lock: Lock = field(default_factory=Lock, repr=False)

    @property
    def effective_price_cents(self) -> int:
        return self.highest_bid.amount_cents if self.highest_bid else self.starting_price_cents

class Notifier(Protocol):
    def notify(self, user_id: str, message: str) -> None: ...

class AuctionService:
    def __init__(self, notifier: Notifier, clock: Callable[[], datetime], min_increment_cents: int = 100) -> None:
        self._notifier = notifier
        self._clock = clock
        self._min_inc = min_increment_cents
        self._listings: dict[str, AuctionListing] = {}
        self._seq = 0

    def place_bid(self, listing_id: str, bidder_id: str, amount_cents: int) -> Bid:
        listing = self._listings[listing_id]
        notifications: list[tuple[str, str]] = []
        with listing.lock:
            now = self._clock()
            if listing.status == AuctionStatus.ACTIVE and now >= listing.end_time:
                notifications.extend(self._close_locked(listing))
                expired = True
            else:
                expired = False
            if not expired:
                if listing.status != AuctionStatus.ACTIVE:
                    raise ValueError("Auction is not active")
                if bidder_id == listing.seller_id:
                    raise ValueError("Seller cannot bid on own listing")
                min_required = listing.starting_price_cents if listing.highest_bid is None else listing.highest_bid.amount_cents + self._min_inc
                if listing.highest_bid and listing.highest_bid.bidder_id == bidder_id:
                    raise ValueError("Already highest bidder")
                if amount_cents < min_required:
                    raise ValueError("Bid below minimum required")
                prev = listing.highest_bid
                self._seq += 1
                bid = Bid(f"BID-{self._seq}", listing_id, bidder_id, amount_cents, now)
                listing.highest_bid = bid
                listing.bids.append(bid)
                if prev is not None:
                    notifications.append((prev.bidder_id, f"Outbid on {listing_id}"))
        for uid, msg in notifications:
            self._safe_notify(uid, msg)
        if expired:
            raise ValueError("Auction expired")
        return bid

    def _close_locked(self, listing: AuctionListing) -> list[tuple[str, str]]:
        if listing.status != AuctionStatus.ACTIVE:
            return []
        listing.status = AuctionStatus.CLOSED
        events = [(listing.seller_id, f"Auction {listing.listing_id} closed")]
        if listing.highest_bid is not None:
            events.append((listing.highest_bid.bidder_id, f"Won auction {listing.listing_id}"))
        return events

    def _safe_notify(self, user_id: str, msg: str) -> None:
        try:
            self._notifier.notify(user_id, msg)
        except Exception:
            pass
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Concurrent tie-bid race:** Spawn 10 threads bidding the exact same valid amount on one listing; assert exactly 1 succeeds, 9 fail, and `len(listing.bids) == 1`.
  - **Exact expiry boundary (`[start, end)`):** Advance injected clock to `end_time`; assert `place_bid` is rejected, status becomes `CLOSED`, and calling `sweep_expired()` afterward sends zero duplicate winner notifications.
  - **Self-bid and consecutive self-outbid:** Seller bidding on own listing fails; current highest bidder bidding again fails without corrupting `highest_bid`.
  - **Zero-bid expiry and cancel rule:** Expired listing with zero bids closes with `highest_bid = None`; seller can cancel an active zero-bid listing but cannot cancel once a bid exists.
  - **Faulty notifier isolation:** Configure `Notifier` to raise an exception; assert `place_bid` still commits the valid bid and leaves listing state intact.
