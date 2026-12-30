# Digital Wallet Service - Interviewer Spec

- **Source:** lld/systems/todo_digital_wallet.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - User accounts with personal profile info and wallet accounts holding balances in one or more supported currencies (e.g., USD, EUR, GBP).
  - Adding and removing linked external payment methods (credit cards, bank accounts) backed by a mockable external funding/payout provider interface.
  - Peer-to-peer fund transfers between users and top-up / withdrawal transfers with linked external accounts.
  - Multi-currency transfers using an injectable FX currency-conversion rate provider.
  - Immutable transaction ledger with per-user transaction history and filtered statements (by date range, type, or currency).
  - Thread-safe concurrent transfers with atomic balance updates and deadlock prevention.
- **Out of scope:**
  - Real banking rails (ACH, SWIFT, card networks, Stripe), settlement delays, and chargebacks.
  - PCI-DSS vaulting, cryptographic encryption, KYC/AML compliance workflows, real authentication/2FA, and fraud ML.
  - Interest accrual, overdraft lines of credit, tax reporting, UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design a digital wallet service that allows users to create accounts and manage personal info, add and remove payment methods (such as credit cards or bank accounts), transfer funds between users and to external accounts, view transaction history and statements, and support multiple currencies with currency conversion. The system must ensure data consistency under concurrent transactions, keep user/transaction integrity secure, and scale cleanly.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **User and Wallet:** Each user has a unique user ID, name, email, and one wallet containing separate currency balances (e.g., USD, EUR, GBP), or one balance per `(user, currency)` pocket; default primary currency is configured at account creation (e.g., USD).
  - **Payment methods:** Linked credit cards or bank accounts identified by a payment method ID, type (`CREDIT_CARD`, `BANK_ACCOUNT`), masked/display metadata (e.g., last 4 digits), currency, and active/removed flag.
  - **Transaction record:** Immutable ledger entry with unique transaction ID, timestamp, type (`TOP_UP`, `WITHDRAWAL`, `P2P_TRANSFER`), source, destination, source amount/currency, target amount/currency, FX rate used, status (`COMPLETED`, `FAILED`), and optional idempotency key.
  - **External provider & FX service:** Both external bank/card debit-credit and currency conversion rates are behind clean mockable interfaces.
- **Core Business Rules & Limits**
  - **Non-negative balances:** Wallet balances can never go negative (no overdrafts). A transfer or external withdrawal fails if the source currency balance is less than the transfer amount.
  - **Multi-currency conversion:** When User A sends currency X to User B in currency Y (`X != Y`), debit User A's X balance by `amount`, convert via the FX rate provider (`converted = amount * rate(X -> Y)`), and credit User B's Y balance by `converted`, recording the exact FX rate on the transaction.
  - **Top-up and external withdrawal:** Users can fund their wallet from a linked payment method (credit card or bank account) and withdraw funds to a linked bank account (credit cards typically cannot receive withdrawals; if asked, allow withdrawals only to `BANK_ACCOUNT`).
  - **Removing a payment method:** Only the owning user can remove their payment method; removing a payment method does not delete historical transactions that referenced it.
  - **Self-transfer:** Transferring funds from a user to themselves in the exact same currency is rejected as invalid; self-conversion between two different currencies in the same wallet is allowed.
  - **Ownership / authorization check:** A user can only initiate debits, remove payment methods, or view statements for their own wallet.
- **Exact Boundaries & Edge Cases**
  - **Monetary precision:** Never use binary floating point (`float`) for balances or conversions; represent amounts as exact `Decimal` quantized to 2 decimal places (`ROUND_HALF_EVEN`) or integer minor units (cents).
  - **Zero or negative amounts:** All transfers, top-ups, and withdrawals must have `amount > 0`; zero or negative amounts fail immediately.
  - **Exact balance drain:** Transferring 100% of a currency balance (leaving 0) is allowed.
  - **Opposite concurrent transfers (deadlock case):** If User A transfers $50 to User B at the exact same instant User B transfers $30 to User A, both must complete cleanly without deadlock and preserve total money conservation.
  - **Missing FX rate or unsupported currency:** Reject the transfer cleanly without debiting the sender.
  - **External provider failure:** If an external top-up charge fails, do not credit the wallet; if an external withdrawal payout fails, roll back/preserve the wallet balance and record a `FAILED` transaction (or raise a clean error without losing funds).
  - **Statement boundaries:** Date-range statement filtering uses inclusive `[start_time, end_time]` (or clearly documented bounds) and returns entries sorted chronologically without exposing mutable internal records.
- **API, Return Values & Error Contracts**
  - **Transfers / top-ups / withdrawals:** Return the created transaction receipt (ID, amounts, FX rate, status, updated balance); fail cleanly with typed errors for insufficient funds, unknown user/payment method, unauthorized owner, invalid amount, unsupported currency, or external failure.
  - **Statements:** Support querying a user's transaction history with optional filters (start/end timestamp, currency, transaction type).
  - **Idempotency:** Support an optional caller-supplied idempotency key on transfers/top-ups/withdrawals so retrying a timed-out request returns the original transaction instead of double-charging.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock for deterministic transaction timestamps and statement range tests.
  - **Concurrency:** Single-process multithreaded; concurrent transfers touching shared accounts must preserve strict money conservation (no lost updates, no negative balances, no deadlocks).
- **Scale & Non-Functional Targets**
  - **Target scale:** Tens of thousands of users, multiple currencies per wallet, hundreds of thousands of ledger transactions, and high concurrent P2P transfer throughput.
  - **Latency expectations:** Balance lookups and transfers should be O(1) in wallet count; locking should not serialize unrelated transfers (e.g., A->B should not block C->D).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Locking and deadlock avoidance:** If asked whether to use a global lock or per-account locks, reflect back: "How does a global lock affect throughput across unrelated users, and if you use per-user locks, how do you prevent deadlocks on simultaneous A->B and B->A transfers?"
- **Balance storage vs. ledger replay:** If asked whether to store cached balances per currency or sum the transaction ledger on every read, ask what performance and audit-consistency tradeoffs they see.
- **FX conversion rounding:** If asked how to handle sub-cent remainders during currency conversion, ask how rounding should behave so ledgers stay consistent and auditable.
- **Idempotency scoping:** If asked whether idempotency keys should be global or scoped per user/operation, ask what happens if two different users pick the same key or the same user reuses a key with different parameters.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Atomic multi-recipient split or batch payout):** A user can now trigger a single payroll/split transfer that debits their wallet once and credits 10 recipients simultaneously (all-or-nothing). How does your locking order and rollback logic change?
- **Wrench 2 (Per-day transfer velocity limit + holds):** Risk engineering adds a $5,000 rolling 24-hour outgoing transfer limit (normalized to USD) per user. How do you enforce this atomically during concurrent multi-currency transfers without scanning the user's entire multi-year transaction history?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** Trace what happens if Thread 1 calls `transfer(A -> B, $50)` while Thread 2 simultaneously calls `transfer(B -> A, $30)`.
- **Level 2 (Constraint or property reminder):** Each P2P transfer must lock both wallets so balances stay consistent, and locking two resources in opposite orders creates a classic circular wait.
- **Level 3 (Conceptual pivot):** Impose a total ordering on wallet locks (always acquire the lower user ID's lock before the higher user ID's lock), use exact decimal/minor-unit arithmetic, and separate idempotency check -> balance check -> atomic debit/credit -> ledger append.
- **Level 4 (Direct rescue):** Give each wallet its own lock; for any P2P transfer between `u1` and `u2`, lock `min(u1, u2)` then `max(u1, u2)`; verify the idempotency key and sufficient balance (using `Decimal` or integer minor units), fetch the FX rate, debit source, credit destination, append the immutable transaction to both users' histories, and release both locks.

## Optimal Clarifying Questions (Candidate Checklist)

- **Multi-currency pockets vs. single base balance:** "Does each user wallet hold separate balances per currency (USD, EUR, GBP), and how does cross-currency P2P conversion work?" -> Default: per-currency pockets inside one wallet; debit sender currency, convert via injectable FX rate provider, credit recipient currency, and record the FX rate used.
- **Exact precision and rounding policy:** "Should balances and FX conversions use exact `Decimal` (quantized to 2 decimal places) or integer cents rather than `float`?" -> Default: `Decimal` quantized to `0.01` with `ROUND_HALF_EVEN` (or integer minor units).
- **Idempotency and retry safety:** "Should transfers, top-ups, and withdrawals accept an optional idempotency key so retries never double-debit?" -> Default: yes, scoped per user; matching key returns the original transaction receipt.
- **External payment method rules:** "Can users withdraw back to credit cards, or only to bank accounts, and what happens if an external payout fails?" -> Default: top-ups from card or bank, withdrawals to bank accounts only; failed external payout rolls back the wallet balance cleanly.
- **Concurrency and deadlock prevention:** "Must opposite concurrent transfers (`A -> B` and `B -> A`) execute without deadlocking or blocking unrelated transfers (`C -> D`)?" -> Default: yes, per-wallet locks acquired in sorted `user_id` order.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `Currency(Enum)`: `USD`, `EUR`, `GBP`; `PaymentMethodType(Enum)`: `CREDIT_CARD`, `BANK_ACCOUNT`; `TxType(Enum)`: `TOP_UP`, `WITHDRAWAL`, `P2P_TRANSFER`; `TxStatus(Enum)`: `COMPLETED`, `FAILED`.
  - `PaymentMethod`: `method_id: str`, `user_id: str`, `kind: PaymentMethodType`, `last4: str`, `currency: Currency`, `active: bool = True`.
  - `Transaction` (frozen dataclass): `tx_id: str`, `tx_type: TxType`, `source_id: str`, `dest_id: str`, `source_amount: Decimal`, `source_currency: Currency`, `target_amount: Decimal`, `target_currency: Currency`, `fx_rate: Decimal`, `timestamp: datetime`, `status: TxStatus`, `idempotency_key: str | None = None`.
  - `Wallet`: `user_id: str`, `balances: dict[Currency, Decimal]`, `transactions: list[Transaction]` (`1 -> *`), `lock: Lock`.
  - `FxProvider(Protocol)`: `get_rate(src: Currency, dst: Currency) -> Decimal`; `ExternalRail(Protocol)`: `debit(method, amount) -> bool`, `payout(method, amount) -> bool`.
  - `DigitalWalletService`: owns `wallets: dict[str, Wallet]` (`1 -> *`), `methods: dict[str, PaymentMethod]`, `idempotency_cache: dict[tuple[str, str], Transaction]`, references `fx: FxProvider`, `rail: ExternalRail`, `clock: Callable[[], datetime]`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/digitalwalletservice/`) forces `DigitalWallet` to be a global `Singleton`, splits dummy `BankAccount` and `CreditCard` classes across separate files, hardcodes static exchange rates inside `CurrencyConverter`, omits idempotency keys, and fails to enforce sorted two-wallet lock ordering for opposite concurrent transfers.
  - For a 45-minute Python interview, drop the Singleton and payment-method subclass files in favor of one `PaymentMethod` dataclass plus injectable `FxProvider` and `ExternalRail` protocols, `Decimal` accounting, and deterministic sorted per-wallet locking.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `wallets: dict[str, Wallet]` with `balances: dict[Currency, Decimal]`, append-only `transactions: list[Transaction]`, and `idempotency_cache: dict[(user_id, key), Transaction]` guarded under the initiating user's lock.
  - Key invariants: every `balances[c] >= Decimal("0.00")`; same-currency P2P transfers strictly conserve total money across wallets (`sum(balances)` unchanged); removed payment methods set `active = False` without erasing historical transactions; retrying an idempotency key never re-debits.
  - Concurrency boundary: per-wallet `Lock`; P2P transfers between `u1 != u2` lock `min(u1, u2)` then `max(u1, u2)`. External funding/payout calls verify preconditions and roll back on rail failure so wallet balances never lose funds.
  - Complexity: `transfer`, `top_up`, `withdraw`, `get_balance` O(1); `get_statement` O(T_user) filtering that user's ledger.
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, ROUND_HALF_EVEN
from enum import Enum
from threading import Lock
from typing import Callable, Protocol

CENT = Decimal("0.01")

class Currency(Enum):
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"

class TxType(Enum):
    TOP_UP = "top_up"
    WITHDRAWAL = "withdrawal"
    P2P_TRANSFER = "p2p_transfer"

@dataclass(frozen=True)
class Transaction:
    tx_id: str
    tx_type: TxType
    source_id: str
    dest_id: str
    source_amount: Decimal
    source_currency: Currency
    target_amount: Decimal
    target_currency: Currency
    fx_rate: Decimal
    timestamp: datetime

@dataclass
class Wallet:
    user_id: str
    balances: dict[Currency, Decimal] = field(default_factory=dict)
    transactions: list[Transaction] = field(default_factory=list)
    lock: Lock = field(default_factory=Lock, repr=False)

    def balance(self, currency: Currency) -> Decimal:
        return self.balances.get(currency, Decimal("0.00"))

class FxProvider(Protocol):
    def get_rate(self, src: Currency, dst: Currency) -> Decimal: ...

class DigitalWalletService:
    def __init__(self, fx: FxProvider, clock: Callable[[], datetime]) -> None:
        self._fx = fx
        self._clock = clock
        self._wallets: dict[str, Wallet] = {}
        self._idem: dict[tuple[str, str], Transaction] = {}
        self._seq = 0

    def transfer(
        self,
        sender_id: str,
        recipient_id: str,
        amount: Decimal,
        src_ccy: Currency,
        dst_ccy: Currency,
        idempotency_key: str | None = None,
    ) -> Transaction:
        amt = amount.quantize(CENT, rounding=ROUND_HALF_EVEN)
        if amt <= Decimal("0.00"):
            raise ValueError("Transfer amount must be positive")
        if sender_id == recipient_id and src_ccy == dst_ccy:
            raise ValueError("Same-currency self-transfer not allowed")
        rate = Decimal("1") if src_ccy == dst_ccy else self._fx.get_rate(src_ccy, dst_ccy)
        converted = (amt * rate).quantize(CENT, rounding=ROUND_HALF_EVEN)
        ids = sorted({sender_id, recipient_id})
        first, second = self._wallets[ids[0]], self._wallets[ids[-1]]
        with first.lock:
            with (second.lock if second is not first else Lock()):
                if idempotency_key and (sender_id, idempotency_key) in self._idem:
                    return self._idem[(sender_id, idempotency_key)]
                src_w, dst_w = self._wallets[sender_id], self._wallets[recipient_id]
                if src_w.balance(src_ccy) < amt:
                    raise ValueError("Insufficient balance")
                src_w.balances[src_ccy] = src_w.balance(src_ccy) - amt
                dst_w.balances[dst_ccy] = dst_w.balance(dst_ccy) + converted
                self._seq += 1
                tx = Transaction(f"TX-{self._seq}", TxType.P2P_TRANSFER, sender_id, recipient_id, amt, src_ccy, converted, dst_ccy, rate, self._clock())
                src_w.transactions.append(tx)
                if dst_w is not src_w:
                    dst_w.transactions.append(tx)
                if idempotency_key:
                    self._idem[(sender_id, idempotency_key)] = tx
                return tx
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Bidirectional concurrent transfer deadlock test:** Run 50 concurrent `transfer(A -> B, $1.00)` and 50 `transfer(B -> A, $1.00)` threads; assert zero deadlocks and exact conservation `balance(A) + balance(B) == initial_total`.
  - **Multi-currency conversion & Decimal precision:** Transfer `$10.00 USD -> EUR` at rate `0.923` (assert `9.23 EUR` credited, FX rate recorded on ledger, zero float drift across 1,000 transfers).
  - **Idempotent retry:** Call `transfer(..., idempotency_key="k1")` twice; assert sender is debited once and both calls return the identical `tx_id`.
  - **Overdraft & exact-drain boundaries:** Draining exact balance to `$0.00` succeeds; attempting `$0.01` above balance or `<= $0.00` fails without mutating balances.
  - **External payout failure rollback & card-withdrawal guard:** Failing `ExternalRail.payout` restores the user's wallet balance; withdrawing to a `CREDIT_CARD` method is rejected.
