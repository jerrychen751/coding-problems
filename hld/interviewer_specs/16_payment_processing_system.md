# 16 - Payment Processing System - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/16 - Payment Processing System.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Pay-in checkout orchestration (payment authorization and capture) with end-to-end client idempotency keys.
  - Immutable, append-only double-entry ledger (`debits == credits`) recording every money movement in integer minor units.
  - Reliable asynchronous PSP webhook ingestion (succeeded, failed, disputed/chargeback) and full/partial refunds.
  - Periodic external reconciliation comparing internal ledger records against PSP settlement reports, plus PCI-DSS card-tokenization boundary isolation.
- **Out of scope:**
  - Scheduled merchant payout disbursements, bank wire/ACH clearing rails, and real-time foreign-exchange (FX) conversion engines.
  - ML-based fraud scoring models, subscription/invoicing billing engines, and merchant analytics dashboards.
  - Implementing card-network ISO 8583 protocols directly (assume external PSP APIs such as Stripe/Adyen).

## Opening Prompt (Given Upfront)

Design an online payment processing and settlement backend that coordinates external payment gateways to charge customers, records money movement in an auditable ledger, and guarantees no customer is ever double-charged.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Pay-in vs. payout scope:** Focus on the pay-in flow (charging customers: authorize, capture, refunds, disputes/chargebacks) plus internal ledger recording and settlement reconciliation. Merchant payout scheduling/disbursements are out of scope for 45 min (can be noted briefly as a downstream ledger consumer).
  - **Currencies, refunds & async methods:** Support multiple currencies (stored as integer minor units like cents with explicit ISO 4217 currency codes; no live FX conversion required), full and partial refunds (never refunding more than captured), and asynchronous payment confirmation via webhooks (e.g., 3DS, bank redirects, or delayed capture).
  - **External PSP behavior:** External PSPs (Stripe, Adyen, card networks) are unreliable third-party dependencies that can time out ambiguously after charging a card, deliver duplicate or out-of-order webhooks, or suffer regional degradation. Our system must enforce idempotency end-to-end and safely resolve ambiguous outcomes.
  - **Auditability & reconciliation:** Every money movement must be recorded in an immutable, append-only double-entry ledger where sum of debits equals sum of credits per journal entry, and every account balance is derivable from ledger history. Periodic reconciliation (e.g., daily) compares internal ledger records against external PSP settlement files and flags or heals discrepancies.
  - **PCI-DSS & card tokenization:** Yes at the architectural boundary: raw card data (PAN, CVV) must never enter, be stored by, or be logged in core payment or ledger services. Clients tokenize cards directly with the PSP SDK or via an isolated PCI vault boundary, passing only opaque payment-method tokens to our backend.
- **Scale, Traffic & Payload Numbers**
  - **Transaction volume:** 100M transactions/day (~1,200 TPS average, spiking to ~10,000 TPS peak on Black Friday / flash sales), plus ~3,000 status/order read queries/sec avg (~25,000 reads/sec peak).
  - **Ledger write amplification:** Each payment produces ~4 immutable ledger line items on average (including fees, refunds, and settlement entries -> ~400M ledger rows/day, ~4,600 ledger rows/sec avg, ~40K rows/sec peak).
  - **Storage & retention:** ~500 bytes per payment record (50 GB/day) + ~200 bytes per ledger line (80 GB/day) + ~20 GB/day idempotency/webhook audit records -> ~150 GB/day (~55 TB/year raw). Financial audit retention is 7 years (~383 TB raw; hot recent window + archived cold immutable storage).
  - **Webhook traffic:** ~2 asynchronous PSP webhook callbacks per payment on average (including retries and duplicates -> ~2,300 webhook calls/sec avg, ~20K/sec peak).
- **Non-Functional SLOs & Consistency**
  - **Correctness:** ZERO double-charges, ZERO lost money, and strict transactional invariants on payment state transitions and double-entry ledger writes (never use floating-point types for currency).
  - **Latency:** <500ms p99 internal orchestration overhead (excluding external PSP / card-network RTT of 200ms-2s).
  - **Durability & availability:** 99.99% availability for checkout orchestration; zero data loss on committed transactions (multi-AZ synchronous replication).
  - **Eventual downstream consistency:** Order fulfillment or notification events can be published asynchronously after commit, but stored payment state and emitted notifications must never diverge.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Multi-AZ primary region (or regional deployment per regulatory jurisdiction with isolated ledgers); cross-region active-active ledger writes are out of scope.
  - **Clients:** Web/mobile checkout clients (via an Order/Checkout API gateway) plus external PSP webhook senders.
  - **Out of scope:** User authentication, shopping cart/inventory management, tax calculation, chargeback evidence workflows, and live FX treasury management.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **ACID relational DB (e.g., sharded PostgreSQL / Spanner / CockroachDB) vs. NoSQL for payment state and ledger:** Ask how each guarantees strict double-entry invariants (`debits == credits`) and atomic idempotency-key enforcement.
- **Transactional outbox + CDC/poller vs. dual-writing DB + message queue:** Ask what happens if the service crashes right after committing the payment row and before publishing the `PaymentSucceeded` event.
- **Synchronous PSP call inside the HTTP request vs. async queued worker execution:** Ask how each impacts checkout UX latency, DB connection-pool exhaustion during slow PSP calls, and ambiguous timeout handling.
- **Multi-PSP routing and failover (static rules vs. health-aware circuit breaker + dynamic routing):** Ask how retries safely fail over to a secondary PSP without risking charging the customer on both PSPs.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - End-to-End Idempotency (Wrench: Ambiguous PSP Timeout + Client Retry):** "A user double-clicks 'Pay' on mobile, sending two requests with the same `idempotency_key`. On the first attempt, our service calls the PSP, the PSP charges the card, and the network drops before we get the HTTP response. Trace how your system handles (a) the concurrent duplicate client click, (b) the ambiguous `PENDING/UNKNOWN` PSP timeout, and (c) verifying the true state via PSP status polling/webhooks without ever double-charging."
- **Probe 2 - Double-Entry Ledger & Atomic Outbox:** "Show the exact tables and transaction boundary when a $50.00 payment succeeds and a $15.00 partial refund occurs later. Why is an append-only double-entry ledger required instead of updating a single `balance` column? Also, how do you guarantee that `payments`, `ledger_entries`, and the downstream `OrderPaid` event stay atomically consistent if a worker crashes?"
- **Probe 3 - Payment State Machine & Webhooks (Wrench: Out-of-Order & Duplicate Webhooks):** "The PSP sends `payment.captured` before `payment.authorized` due to network reordering, and then delivers `payment.captured` three times over 10 minutes. Separately, a malicious actor sends a forged webhook payload. Walk through signature verification, idempotent webhook deduplication, and legal state-machine transitions."
- **Probe 4 - Reconciliation & Multi-PSP Failover (Wrench: Settlement Mismatch & Primary PSP Degradation):** "At 2:00 AM, the daily PSP settlement file shows 14 transactions that settled at the bank but are marked `FAILED` or missing in our internal ledger. How does your reconciliation pipeline detect, classify, and alert/heal these? Also, if Primary PSP A starts returning 50% 5xx errors during Black Friday, how do you safely route *new* payments to PSP B without accidentally routing an in-flight ambiguous payment to PSP B?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if your payment service calls the PSP, the PSP charges the card, and then your service crashes before saving the result to your database."
- **Level 2 (Constraint/Property):** "External network calls cannot participate in your local database transaction, so you must never hold a DB transaction open across a PSP call, and you must distinguish 'confirmed failed' from 'unknown outcome'."
- **Level 3 (Conceptual Pivot):** "Persist a unique `idempotency_key` and an initial `PENDING` payment record before calling the PSP with that same key, model money movement as immutable append-only double-entry rows in integer minor units, and publish downstream events via a transactional outbox."
- **Level 4 (Direct Rescue):** "Use an ACID relational DB keyed by `idempotency_key` (unique constraint) to persist a `PENDING` payment intent first, pass the key to the PSP outside the DB lock, resolve ambiguous timeouts via async status polling/webhooks before retrying, record confirmed changes atomically in an append-only double-entry ledger (integer cents + currency) plus an outbox table, isolate raw PAN/CVV via client-side tokenization, and run daily automated reconciliation against PSP settlement files."

## Optimal Clarifying Questions (Candidate Checklist)

- **Pay-in vs. payout scope:** Should we focus on customer pay-in (authorize, capture, refunds, disputes), double-entry ledger recording, and settlement reconciliation, leaving merchant payout disbursements out of scope? Default assumption: pay-in + immutable ledger + daily PSP reconciliation; payouts out of scope.
- **Multi-currency, refunds, and async payment methods:** Do we need integer minor-unit multi-currency support, partial refunds, and async webhook confirmations (3DS/bank redirects)? Default assumption: yes to all three, no live FX conversion.
- **Scale and retention requirements:** What is the average/peak TPS, ledger write amplification, and regulatory retention period? Default assumption: 100M tx/day (~1,200 TPS avg, 10K TPS peak), ~4 ledger lines/tx, 7-year financial audit retention.
- **PCI-DSS boundary:** Should raw card numbers (PAN/CVV) stay completely outside our core payment and ledger services via client-side PSP tokenization? Default assumption: yes, core services only ever see opaque payment-method tokens.
- **Consistency and failure tolerance:** Confirm zero double-charges, zero lost money, and <500ms internal overhead (excluding external PSP RTT), with external PSPs treated as unreliable (ambiguous timeouts, duplicate/out-of-order webhooks).

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Payment writes: 100M tx/day / 86,400 s = ~1,157 TPS (~1,200 TPS avg), ~10,000 TPS peak.
  - Ledger line writes (~4 rows/tx): ~4,630 rows/s avg, ~40,000 rows/s peak.
  - PSP webhook callbacks (~2/tx): ~2,315/s avg, ~20,000/s peak.
  - Status & order reads: ~3,000 reads/s avg, ~25,000 reads/s peak.
- **Storage over 7-Year Audit Retention:**
  - Daily raw growth: payments (100M * 500 B = 50 GB/day) + ledger lines (400M * 200 B = 80 GB/day) + idempotency & webhook logs (~20 GB/day) = ~150 GB/day (~54.8 TB/year raw).
  - Hot 90-day ACID DB window: `90 * 150 GB = ~13.5 TB` raw (~40 TB provisioned across multi-AZ shards with indexes and 3x replication).
  - 7-year total retention: `54.75 TB * 7 = ~383 TB` raw; archiving partitions older than 90 days to WORM object storage (~3x Parquet compression) takes ~130 TB cold storage.
- **Bandwidth:**
  - Checkout API ingress: 1,200/s * 1 KB = 1.2 MB/s avg (10 MB/s peak).
  - Webhook ingress: 2,315/s * 1 KB = 2.3 MB/s avg (20 MB/s peak).
  - Bandwidth is tiny; correctness, lock-free external calls, and transactional durability are the real bottlenecks.
- **Hot Cache / Memory Estimate:**
  - 24-hour active idempotency cache (100M keys * ~150 B) = ~15 GB RAM (~30 GB replicated in Redis as a fast duplicate short-circuit ahead of the authoritative DB unique constraint).
  - Recent 1-hour hot payment records (~4.2M * 500 B = ~2.1 GB) fits easily in DB buffer pools across shards.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTPS APIs:**
  - `POST /v1/payments` (Header `Idempotency-Key`, body: `order_id, amount_minor, currency, payment_method_token, capture_mode`) -> `{payment_id, status}`
  - `POST /v1/payments/{payment_id}/refunds` (Header `Idempotency-Key`, body: `amount_minor, reason`) -> `{refund_id, status}`
  - `GET /v1/payments/{payment_id}` -> `{payment_id, status, captured_minor, refunded_minor}`
  - `POST /v1/webhooks/psp/{psp_name}` (HMAC signature header + signed timestamp + raw event payload)
- **Storage Choice & Rationale:**
  - **Sharded ACID Relational DB (PostgreSQL / Spanner / CockroachDB) with synchronous multi-AZ replication:** Mandatory for atomic payment state transitions, unique `idempotency_key` enforcement, balanced double-entry ledger inserts (`SUM(debit) == SUM(credit)`), and transactional outbox writes in one commit.
- **Tables, Keys & Sharding:**
  - Sharding key: `merchant_id` or `payment_id` (keep all records for a single payment - `payments`, `ledger_entries`, `outbox_events` - co-located on the same shard so commit is a single-shard ACID transaction; aggregate merchant ledger rollups run asynchronously or on a dedicated ledger shard).
  - `payments`: PK `payment_id`, UNIQUE `(merchant_id, idempotency_key)`, columns `(order_id, amount_minor BIGINT, currency CHAR(3), refunded_minor BIGINT, psp_name, psp_charge_id, status, version, created_at, updated_at)`. Never use `FLOAT`/`DOUBLE`.
  - `ledger_entries` (append-only, immutable): PK `entry_id`, columns `(journal_id, payment_id, account_id, direction: DEBIT | CREDIT, amount_minor BIGINT, currency CHAR(3), created_at)`. Secondary index `(account_id, created_at)` for balance derivation and `(payment_id)` for audit lookups.
  - `webhook_events`: PK `(psp_name, psp_event_id)` for strict idempotent webhook deduplication.
  - `outbox_events`: PK `event_id`, columns `(aggregate_id, event_type, payload, published_at)` polled/CDC'd to Kafka.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Checkout Client --(Card PAN directly to PSP SDK)--> [External PSP Vault]
        | (only opaque payment_method_token + Idempotency-Key)
        v
  +-----------------------+          +---------------------------+
  | Payment API Gateway   | -------> | Payment Orchestrator      |
  | (Auth + Rate Limit)   |          | (State Machine + Router)  |
  +-----------------------+          +---------------------------+
                                       |         |            ^
                 1. Persist PENDING    |         | 2. Call    | 3. Signed Webhooks
                 4. Commit + Ledger    |         |    outside |    (HMAC Verify +
                    + Outbox           v         |    DB lock |     Dedup)
                              +---------------+  |            |
                              | Sharded ACID  |  |      +-------------+
                              | Payments &    |  +----> | External    |
                              | Ledger DB     |  <----- | PSPs (A, B) |
                              +---------------+         +-------------+
                                 |          ^                 |
                        CDC /    |          |                 | Daily Settlement
                        Outbox   v          |                 | Files (S3/SFTP)
                            +--------+      |                 v
                            | Kafka  |      |      +--------------------+
                            | -> Ord |      +----- | Reconciliation Job |
                            +--------+  discrepancy| (Compare & Alert)  |
                                                   +--------------------+
```

- **Pay-In Write Path (Never Hold DB Locks Across PSP Calls):**
  1. Client tokenizes card directly with PSP SDK and calls `POST /v1/payments` with `Idempotency-Key` and opaque `payment_method_token`.
  2. **Tx 1 (Short DB Commit):** Payment Orchestrator inserts `payments` with `status = PENDING` and `UNIQUE(merchant_id, idempotency_key)`. If the key already exists, return the stored response (if terminal) or `409/202 In Progress` (if `PENDING`) without calling the PSP again.
  3. **External Call (No DB Lock Held):** Orchestrator selects a healthy PSP via circuit breaker and calls the PSP charge API passing the same `idempotency_key`.
  4. **Tx 2 (Atomic Settlement Commit):** On confirmed PSP success, in ONE ACID transaction: verify legal state transition (`PENDING -> CAPTURED`), update `payments.status`, append balanced `ledger_entries` (e.g., `DEBIT psp_clearing $50.00`, `CREDIT merchant_payable $48.50`, `CREDIT platform_fee $1.50`), and insert `PaymentSucceeded` into `outbox_events`.
  5. **Ambiguous Timeout Path:** If the PSP call times out or returns 5xx, mark payment `UNKNOWN_PENDING` (NEVER immediately retry on a different PSP!). An async Status Poller queries the same PSP with the same `idempotency_key` (or waits for the webhook) to resolve the true state before taking further action.
- **Webhook & Refund Path:**
  1. Webhook Handler verifies HMAC signature + timestamp freshness (blocking forged replays), inserts `(psp_name, psp_event_id)` into `webhook_events` (ignoring duplicates), and applies monotonic state transitions (e.g., if `captured` arrives before `authorized`, advance directly to `CAPTURED` and ignore the late `authorized` event).
  2. Partial refund (`$15.00` on `$50.00`) locks the payment row, checks `refunded_minor + 1500 <= amount_minor`, calls PSP refund with its own `idempotency_key`, and appends reversing `ledger_entries` (`DEBIT merchant_payable`, `CREDIT psp_clearing`) without ever mutating historical rows.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - End-to-End Idempotency & Ambiguous PSP Timeouts:** Separating `Tx 1 (PENDING)` -> `External PSP Call` -> `Tx 2 (CAPTURED + Ledger + Outbox)` prevents DB connection-pool exhaustion during 2-second PSP calls AND prevents double-charging on double-clicks. Ambiguous timeouts must be queried back against the *same* PSP; multi-PSP failover via circuit breakers applies ONLY to *new* payments before any attempt was dispatched to PSP A, never to an in-flight ambiguous payment.
- **Core Bottleneck 2 - Double-Entry Ledger & Transactional Outbox:** Storing balances as a mutable `UPDATE accounts SET balance = balance + 50` destroys auditability and invites lost-update bugs. An append-only double-entry ledger enforces `SUM(debits) == SUM(credits)` per `journal_id` in integer cents so every cent is traceable and balances can always be recomputed (with optional periodic balance checkpoints for fast reads). Writing `outbox_events` in the same DB transaction eliminates dual-write drift between Postgres and Kafka.
- **Core Bottleneck 3 - Daily Reconciliation & PCI Isolation:** Even with idempotency and webhooks, bugs or dropped callbacks happen. A nightly Reconciliation Job ingests PSP settlement files, joins by `psp_charge_id`, flags three buckets (matched, missing-in-ledger / ghost charge, status-mismatch), auto-heals safe missed-webhook cases, and pages finance ops on money discrepancies. Keeping PAN/CVV purely inside client-to-PSP tokenization keeps the entire backend out of heavy PCI-DSS Scope 1.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design ISO 8583 binary card-network switch frames, ACH/SWIFT clearing rails, real-time FX treasury hedging engines, ML fraud-scoring feature pipelines, or multi-region active-active ledger consensus.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Persists `PENDING` with a unique `idempotency_key` BEFORE calling the PSP, releases DB locks during the external PSP call, and explicitly resolves ambiguous timeouts against the same PSP (never blindly failing over an in-flight unknown charge to PSP B).
  - Designs an immutable append-only double-entry ledger using integer minor units (`BIGINT` + ISO currency) and pairs it with a transactional outbox so payment state, ledger, and downstream order events never diverge.
  - Handles webhook HMAC verification, deduplication, and out-of-order state-machine transitions, plus daily external settlement reconciliation and PCI tokenization boundaries.
- **Lean No Hire Signals:**
  - Holds a DB transaction open across the external PSP HTTP call, or retries a timed-out payment on a second PSP without checking whether the first PSP charged the card.
  - Uses `FLOAT` for currency or updates a single mutable `balance` column instead of an append-only double-entry ledger.
  - Dual-writes DB + Kafka directly without an outbox, ignores duplicate/out-of-order webhooks, or stores raw card numbers in core payment tables.
