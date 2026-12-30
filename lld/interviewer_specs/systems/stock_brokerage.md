# Online Stock Brokerage System - Interviewer Spec

- **Source:** `lld/systems/todo_stock_brokerage.py`
- **Round Type & Target Bar:** LLD / OOP (45-60 min) - Amazon / FAANG SWE Intern & New Grad

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Trading accounts with cash balance (deposit/withdraw), stock catalog with live quote updates, placing `MARKET` and `LIMIT` buy/sell orders, order validation (buying power and share holdings), immediate execution or resting-order matching against market price updates, settlement updating cash and portfolio holdings, order cancellation, portfolio valuation and transaction history, and concurrency safety.
- **Out of scope:** Margin trading, short selling, fractional shares, options/derivatives, external exchange FIX protocol networking, real tax-lot/wash-sale accounting, KYC/auth/encryption plumbing, and persistent databases.

## Opening Prompt (Given Upfront)

Design an in-memory online stock brokerage system. Users can create and manage trading accounts, view real-time stock quotes, place buy and sell stock orders, and inspect their portfolio and transaction history. The system must enforce account-balance and share-availability validations, handle order execution and settlement, and safely handle concurrent user requests.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Money & shares:** Represent cash and stock prices as exact integer cents (or fixed-precision `Decimal`). Trade whole integer share quantities only (`quantity >= 1`); no fractional shares.
  - **Account & portfolio:** Each trading account has a unique `account_id`, available cash balance, reserved/locked cash (for open buy orders), share holdings per ticker symbol (`available_shares` and `reserved_shares` for open sell orders), and an append-only transaction history.
  - **Stocks & quotes:** Each stock is identified by a normalized ticker symbol (e.g., `"AAPL"`) with a current market price updated via a market-data feed interface (`update_price(symbol, price_cents)`).
  - **Orders:** An order has `order_id`, `account_id`, `symbol`, `side` (`BUY` or `SELL`), `order_type` (`MARKET` or `LIMIT`), `quantity`, optional `limit_price_cents`, `status` (`PENDING`, `FILLED`, `CANCELLED`, `REJECTED`), executed price, and timestamps.
- **Core Business Rules & Limits**
  - **No margin / no short selling:**
    - Buy orders require sufficient available cash (`quantity * execution_or_limit_price`).
    - Sell orders require sufficient available shares of that symbol in the account.
  - **Fund & share reservation:** When a `LIMIT` order rests open, reserve the required cash (`quantity * limit_price`) for a buy or the shares for a sell so the user cannot double-spend the same cash or sell the same shares twice across concurrent orders. Cancelling an open order releases the reservation.
  - **Execution model:**
    - `MARKET` orders execute immediately at the stock's current market quote (and settle synchronously in this in-memory prototype).
    - `LIMIT` orders execute immediately if the current market price already satisfies the limit (`current <= limit` for buy; `current >= limit` for sell); otherwise they stay `PENDING` and execute automatically in FIFO order when `update_price` reaches a qualifying price.
    - When a buy `LIMIT` order executes at a triggering market price better (lower) than its `limit_price`, execute at `current_price` and refund `quantity * (limit_price - current_price)` of unused reserved cash back to available cash.
  - **Fill semantics:** Whole-order fill (all-or-nothing against the market quote) is sufficient for baseline; partial order-book matching is out of scope unless introduced later.
  - **Settlement & history:** On fill, debit/credit cash, add/remove shares in the portfolio, update average cost basis (optional), mark the order `FILLED`, and record an immutable transaction entry.
- **Exact Boundaries & Edge Cases**
  - **Zero or negative inputs:** Reject non-positive share quantities, non-positive prices, non-positive deposits/withdrawals, or unknown stock symbols.
  - **Insufficient funds/shares:** Reject the order cleanly (status `REJECTED` or raise a domain error) without modifying cash or holdings.
  - **Concurrent double-spend:** Two simultaneous buy orders that each require 80% of an account's cash must never both succeed; one succeeds and the other is rejected.
  - **Cancel race with execution:** If an open `LIMIT` order is cancelled at the same time a price update triggers its fill, exactly one outcome wins - never both fill and refund the reservation.
  - **Withdrawals while funds are reserved:** Users may only withdraw from unreserved available cash, never from cash reserved by open buy orders.
  - **Missing limit price / extra limit price:** Require `limit_price` on `LIMIT` orders and reject invalid/missing prices.
- **API, Return Values & Error Contracts**
  - **Core operations:** `create_account`, `deposit`, `withdraw`, `register_stock`, `update_price(symbol, price_cents)`, `get_quote(symbol)`, `place_order(...)` -> `Order`, `cancel_order(order_id)`, `get_portfolio(account_id)` (cash, holdings, market value), `get_transactions(account_id)`.
  - **Error handling:** Raise explicit domain errors for insufficient funds, insufficient shares, unknown account/stock/order, non-positive amounts, and cancelling a non-pending order.
  - **Read snapshots:** Portfolio and transaction queries return immutable snapshots/copies so callers cannot mutate balances or positions directly.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Fully in-memory single-process service; skip auth/encryption internals beyond keeping account access scoped to `account_id`.
  - **Time:** Inject a clock or accept timestamps for deterministic order and transaction history timestamps.
  - **Concurrency:** Multiple traders place/cancel orders while market quote updates arrive concurrently. Account balance/holding updates and order status transitions must be atomic and deadlock-free.
- **Scale & Non-Functional Targets**
  - **Target scale:** ~100,000 accounts, ~5,000 stock tickers, tens of thousands of resting limit orders, thousands of quote updates per second.
  - **Performance target:** A quote update for one ticker should only inspect open limit orders for that ticker (ideally only those triggered by the new price), never scanning every account or every order in the brokerage.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Triggering resting limit orders on price updates:** Scanning all open orders for that symbol vs. indexing resting buy/sell orders by limit price so only triggered orders are touched on a quote tick.
- **Concurrency & deadlock prevention:** Coarse brokerage lock vs. per-account locks + per-symbol order locks (probe lock ordering between `place_order`, `cancel_order`, and `update_price` so they never deadlock).
- **Order execution extensibility:** Branching on order type inside `place_order` vs. isolating execution rules per order type (`MARKET`, `LIMIT`, future `STOP_LOSS`).
- **Two-phase settlement vs. synchronous settlement:** Settling cash and shares immediately on fill vs. modeling `PENDING_SETTLEMENT` (T+1) with separate unsettled cash tracking.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Stop-loss & partial fills against an internal order book:** Instead of filling against an external quote, match user buy and sell limit orders against each other using price-time priority, supporting partial fills across multiple resting orders. Ask what changes in reservation release, order status (`PARTIALLY_FILLED`), and locking between two accounts.
- **Idempotent order submission & trading halts:** Add client-supplied `idempotency_key` on `place_order` so retried requests never execute a trade twice, plus a `halt_trading(symbol)` circuit breaker that rejects new market orders and pauses limit-order triggers until resumed.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Suppose Alice has `$1,000` in cash and places a limit buy order for 10 shares at `$100`. Before it executes, she submits a second buy order for `$500` (or withdraws `$1,000`). What happens in your current design?
- **Level 2 (Constraint or property reminder):** An open limit order ties up cash or shares until it is either filled or cancelled, and a price tick for `"AAPL"` can trigger fills concurrently with a user calling `cancel_order`. What two invariants must stay atomic?
- **Level 3 (Conceptual pivot):** Split account balances into available vs. reserved cash/shares, index open limit orders by ticker symbol (and price threshold if optimizing), and enforce a single consistent lock acquisition order across order placement, cancellation, and price updates.
- **Level 4 (Direct rescue):** Separate `Account`/`Portfolio` (available + reserved cash and shares in integer cents), `MarketDataService` (live quotes), `OrderService` (atomic reserve -> execute or rest -> settle/refund), and per-symbol open-order registries; protect every order state flip (`PENDING -> FILLED` vs. `PENDING -> CANCELLED`) so a filled order can never be cancelled and vice versa.

## Optimal Clarifying Questions (Candidate Checklist)

- **No margin / no shorting & whole shares:** "Are we disallowing margin trading, short selling, and fractional shares, using integer cents for cash/prices?" (Default: yes.)
- **Cash & share reservation for resting limit orders:** "When a `LIMIT` buy/sell rests `PENDING`, should we lock `qty * limit_price` cash or `qty` shares immediately so the user cannot double-spend or withdraw reserved funds?" (Default: yes.)
- **Execution & price improvement rule:** "Do `MARKET` orders fill immediately against the live quote, and do resting `LIMIT` orders fill whole-order at the triggering market quote (refunding `qty * (limit - current)` on buy price improvement)?" (Default: yes.)
- **Cancel vs. fill race:** "If a trader cancels an open limit order concurrently with a triggering `update_price`, must exactly one outcome win with zero double-refunds?" (Default: yes.)
- **Scale & quote-tick indexing:** "Should `update_price(symbol, price)` touch only triggered open limit orders for that symbol rather than scanning all orders across the brokerage?" (Default: yes, per-symbol price-ordered heaps.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
StockBrokerageService (1)
  -> accounts: dict[str, Account(account_id, available_cash_cents, reserved_cash_cents, shares: dict[str, Position], transactions: list[Transaction])]
  -> quotes: dict[str, int]                   (symbol -> current price_cents)
  -> orders: dict[str, Order(order_id, account_id, symbol, side, order_type, qty, limit_price_cents, status, filled_price_cents, created_at)]
  -> open_buys: dict[str, list[tuple[int, int, str]]]   (symbol -> max-heap (-limit, seq, order_id))
  -> open_sells: dict[str, list[tuple[int, int, str]]]  (symbol -> min-heap (+limit, seq, order_id))
  -> _lock: threading.Lock, _clock: Callable[[], float]

Position -> available: int, reserved: int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Drop AlgoMaster's 16-file pattern stack:** `lld/solutions/python/onlinestockbrokeragesystem/` layers `OrderBuilder`, `OrderCommand`, `OrderStates`, `ExecutionStrategy`, `StockObserver`, `StockExchange`, and a `Singleton` `StockBrokerageSystem` across 16 files - while failing to reserve funds for resting limit orders!
- **Reserved vs. available accounting:** Tracking `(available_cash, reserved_cash)` and `Position(available, reserved)` directly on `Account` stops double-spend and over-withdrawal bugs in 15 lines without extra command or state classes.
- **Per-symbol heaps with lazy cancellation:** Storing open limit buys in a max-heap by `limit_price` and open limit sells in a min-heap by `limit_price` makes `update_price(symbol, price)` touch ONLY triggered orders in O(K log M) instead of scanning all resting orders, while skipping cancelled tombstones on pop.

### Data Structures, Invariants & Complexity

- **Per-symbol trigger heaps:**
  - `open_buys[sym]` pops while `-top_limit >= new_price` (highest limit triggers first, FIFO tie-break on `seq`).
  - `open_sells[sym]` pops while `top_limit <= new_price` (lowest limit triggers first, FIFO tie-break on `seq`).
- **Key invariants:**
  - `available_cash >= 0`, `reserved_cash >= 0`, `pos.available >= 0`, `pos.reserved >= 0` always.
  - Every `PENDING` buy order holds exactly `qty * limit_price_cents` inside `account.reserved_cash_cents`; every `PENDING` sell order holds `qty` inside `pos.reserved`.
  - Every `Order` transitions out of `PENDING` at most once (`PENDING -> FILLED` OR `PENDING -> CANCELLED`) under `_lock`, making fill-vs-cancel races impossible.
- **Complexity:** `place_order` O(1) for `MARKET`, O(log M) for resting `LIMIT`; `cancel_order` O(1) (lazy heap skip); `update_price` O(K log M) for K triggered orders on that symbol.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import heapq, threading, time, uuid
from typing import Callable

class Side(str, Enum):
    BUY, SELL = "BUY", "SELL"

class OrderType(str, Enum):
    MARKET, LIMIT = "MARKET", "LIMIT"

class OrderStatus(str, Enum):
    PENDING, FILLED, CANCELLED = "PENDING", "FILLED", "CANCELLED"

@dataclass
class Position:
    available: int = 0
    reserved: int = 0

@dataclass
class Account:
    account_id: str
    available_cash: int = 0
    reserved_cash: int = 0
    positions: dict[str, Position] = field(default_factory=dict)

@dataclass
class Order:
    order_id: str
    account_id: str
    symbol: str
    side: Side
    order_type: OrderType
    qty: int
    limit_price: int | None
    status: OrderStatus = OrderStatus.PENDING
    filled_price: int | None = None

class StockBrokerageService:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock, self._lock, self._seq = clock, threading.Lock(), 0
        self._accounts: dict[str, Account] = {}
        self._quotes: dict[str, int] = {}
        self._orders: dict[str, Order] = {}
        self._open_buys: dict[str, list[tuple[int, int, str]]] = {}
        self._open_sells: dict[str, list[tuple[int, int, str]]] = {}

    def place_order(self, account_id: str, symbol: str, side: Side, order_type: OrderType, qty: int, limit_price: int | None = None) -> Order:
        sym = symbol.upper()
        if qty <= 0 or (order_type == OrderType.LIMIT and (limit_price is None or limit_price <= 0)):
            raise ValueError("Invalid quantity or limit price")
        with self._lock:
            acct, price = self._accounts[account_id], self._quotes[sym]
            res_px = price if order_type == OrderType.MARKET else int(limit_price)
            if side == Side.BUY:
                if acct.available_cash < qty * res_px:
                    raise ValueError("Insufficient funds")
                acct.available_cash -= qty * res_px
                acct.reserved_cash += qty * res_px
            else:
                pos = acct.positions.setdefault(sym, Position())
                if pos.available < qty:
                    raise ValueError("Insufficient shares")
                pos.available -= qty
                pos.reserved += qty
            order = Order(str(uuid.uuid4()), account_id, sym, side, order_type, qty, limit_price)
            self._orders[order.order_id] = order
            if order_type == OrderType.MARKET or (price <= res_px if side == Side.BUY else price >= res_px):
                self._fill_locked(order, price, res_px)
            else:
                self._seq += 1
                book = self._open_buys if side == Side.BUY else self._open_sells
                key = -res_px if side == Side.BUY else res_px
                heapq.heappush(book.setdefault(sym, []), (key, self._seq, order.order_id))
            return order

    def _fill_locked(self, order: Order, exec_price: int, res_px: int) -> None:
        acct = self._accounts[order.account_id]
        pos = acct.positions.setdefault(order.symbol, Position())
        if order.side == Side.BUY:
            acct.reserved_cash -= order.qty * res_px
            acct.available_cash += order.qty * (res_px - exec_price)
            pos.available += order.qty
        else:
            pos.reserved -= order.qty
            acct.available_cash += order.qty * exec_price
        order.status, order.filled_price = OrderStatus.FILLED, exec_price

    def update_price(self, symbol: str, new_price: int) -> list[Order]:
        if new_price <= 0:
            raise ValueError("Price must be positive")
        sym = symbol.upper()
        with self._lock:
            self._quotes[sym] = new_price
            filled: list[Order] = []
            for book, is_buy in ((self._open_buys.get(sym, []), True), (self._open_sells.get(sym, []), False)):
                while book and (-book[0][0] >= new_price if is_buy else book[0][0] <= new_price):
                    key, _, oid = heapq.heappop(book)
                    o = self._orders[oid]
                    if o.status == OrderStatus.PENDING:
                        self._fill_locked(o, new_price, -key if is_buy else key)
                        filled.append(o)
            return filled
```

### Must-Pass Verification & Edge-Case Tests

- **Reserved cash prevents double-spend & over-withdrawal:** Account with `$1,000` places a resting `LIMIT BUY` for 10 shares at `$100` -> `available_cash == 0, reserved_cash == 1000`; attempting a `$1` withdrawal or second buy order raises `ValueError`.
- **Limit buy price-improvement refund:** Resting `LIMIT BUY` for 10 shares at `$100` triggers when `update_price("AAPL", 95_00)` arrives -> executes at `$95`, credits 10 shares, and refunds `$50` back to `available_cash`.
- **Cancel vs. quote-trigger race:** Thread A calls `cancel_order(oid)` while Thread B calls `update_price` at the exact trigger price -> either `CANCELLED` (full reservation refunded, 0 shares) or `FILLED` (shares credited, reservation consumed), never both.
- **Sell share reservation & cancellation:** Resting `LIMIT SELL` for 5 of 5 owned shares locks `pos.reserved == 5`; second sell fails; cancelling restores `pos.available == 5`.
- **Concurrent double-spend stress test:** Two threads simultaneously submit `MARKET BUY` orders each needing 80% of cash -> exactly one fills and one raises `ValueError`, with `available_cash >= 0`.
