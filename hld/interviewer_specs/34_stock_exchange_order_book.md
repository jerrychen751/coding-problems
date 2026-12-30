# 34 - Stock Exchange / Limit Order Book - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Order entry gateway, pre-trade risk checks, deterministic price-time priority matching engine for limit and market orders (plus cancel/modify), order lifecycle state tracking, durable deterministic recovery, and real-time market data feed fan-out.
- **Out of scope:** Post-trade T+1 settlement and clearinghouse transfers, brokerage retail UI and charting apps, complex exotic order types (iceberg, trailing stop, pegged), and regulatory surveillance/fraud ML.

## Opening Prompt (Given Upfront)

Design a stock exchange matching system that accepts buy and sell orders, matches them fairly by price and time, and broadcasts live market data to subscribers.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Supported order actions: place new order (`limit` or `market`), cancel open order, and cancel/replace (modify price or quantity). Time-in-force: Good-Til-Canceled (GTC) and Immediate-Or-Cancel (IOC).
  - Matching rule: strict price-time priority per symbol (best price matches first; ties at the same price level match in strict FIFO arrival order at the exchange).
  - Pre-trade risk checks: before an order enters matching, validate client authentication, symbol active/not halted, price collar/fat-finger bounds, and per-account buying power or position/rate limits.
  - Execution outputs: private execution reports (`accepted`, `partially_filled`, `filled`, `canceled`, `rejected`) back to the submitting broker/trader, plus public market data feeds (top-of-book L1, aggregated price-level depth L2, and optionally order-by-order L3).
  - Client retries on network disconnects must be idempotent using a client-assigned order ID (`client_order_id`) so the same order is never matched twice.
- **Scale, Traffic & Payload Numbers**
  - Throughput: 1,000,000 orders/sec peak across the exchange at market open (9:30 AM) and close (4:00 PM); ~300K-400K inbound orders/cancels per sec average intraday across the 6.5-hour (23,400s) trading day.
  - Symbol distribution: ~10,000 listed symbols, heavily skewed: the top 10 active symbols generate 20-30% of total volume (up to 50K-100K orders/sec on a single hot symbol). Active resting open limit orders across all symbols: ~10M-50M at any moment intraday.
  - Market data audience: ~5,000 institutional broker/market-maker subscribers consuming live feeds.
  - Message sizes & daily volume: inbound order ~150 B (range 100-200 B); execution report / trade event ~200 B (range 150-250 B); market data tick ~100 B (range 64-128 B). Daily volume: ~8B-10B inbound order/cancel messages plus ~10B-12B outbound execution/market-data events per trading day -> ~3.5-4 TB/day of raw event logs, retained for 7 years (~252 trading days/year) for regulatory audit.
- **Non-Functional SLOs & Consistency**
  - Latency: sub-millisecond (< 1 ms p99, ideally hundreds of microseconds) internal matching latency from exchange gateway receipt to match output; deterministic low tail latency matters more than raw average throughput.
  - Determinism & fairness: exact deterministic replay of the entire trading day's order book state from the ordered inbound event stream must produce byte-for-byte identical fills and timestamps; no participant may gain unfair ordering priority after ingress.
  - Durability & availability: zero lost acknowledged orders or fills (RPO = 0); 99.999% uptime during market hours; failover to a warm standby in < 1 second without dropping book state.
- **Geography, Clients & Out-of-Scope Components**
  - Single primary exchange datacenter where institutional brokers and market makers connect via co-located low-latency gateways; a secondary disaster-recovery datacenter receives replicated logs for major site failure.
  - Out of scope: retail user onboarding, bank ACH/wire funding, T+1 clearing/settlement ledgers, and historical candlestick analytics UI.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Matching engine concurrency model (single-threaded per-symbol event loop / ring buffer like LMAX Disruptor vs. multi-threaded lock-based order book):** If asked how to parallelize matching, reflect back: "What happens to lock contention, CPU cache locality, and determinism under a 100K orders/sec hot symbol, and which model would you choose?"
- **Persistence and recovery (append-only WAL / event sourcing + periodic snapshots vs. writing every order to a relational database before matching):** Do not pick storage; ask whether an RDBMS write fits inside a sub-millisecond matching budget and how deterministic replay works.
- **Standby replication (active-passive deterministic state-machine replication via shared sequencer vs. synchronous Raft/Paxos quorum per order):** Ask how each trades off microseconds of latency against failover speed and split-brain safety.
- **Market data distribution (UDP multicast with gap-recovery TCP vs. TCP/WebSocket fan-out gateways; L2 vs. L3 feed):** Ask how they ensure fair simultaneous delivery to thousands of subscribers without slowing down the matching engine.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Hot symbol saturation and determinism (Key Challenge: single-threaded per-symbol sequencer):**
  - Probe: "Suppose NVDA spikes to 100,000 orders/sec at market open. Can you shard a single symbol's order book across multiple threads or machines? Why or why not, and how do you keep matching under 1 ms?"
  - Signal: Explains why a single symbol requires a strict total order (cannot shard one symbol horizontally without cross-node coordination that breaks sub-ms latency), partitions across symbols so each matching core owns a disjoint set of symbols, keeps the order book entirely in L1/L2-friendly memory structures with zero blocking I/O on the matching thread, and uses mechanical sympathy (pre-allocated memory / lock-free ring buffers).
- **Primary matching engine crash mid-day (Key Challenge: WAL/event sourcing for recovery):**
  - Probe: "At 11:15 AM, after 200 million orders have been processed, the primary matching host for symbols A-D loses power. How do you fail over in under a second without losing any acknowledged order or producing a different fill sequence?"
  - Signal: Separates durable sequencing (replicated append-only input log / sequencer) from deterministic matching engines; a hot standby matching engine continuously replays the exact same sequenced input stream in memory, so failover switches egress/gateway routing to the standby (or replays from last snapshot + WAL tail) with identical book state.
- **Market data fan-out backpressure (Key Challenge: L2/L3 market data fan-out & fairness):**
  - Probe: "5,000 market-data subscribers consume your live order-book updates, and 200 of them have slow network connections that fall behind during a volatility spike. How do you keep slow consumers from stalling the matching engine or giving fast firms an unfair head start?"
  - Signal: Strictly decouples matching engine from market data publishers via an async outbound ring/log; uses UDP multicast (or conflated L2 snapshots + sequence-numbered deltas with out-of-band TCP gap recovery) so slow TCP receivers never apply backpressure to the matching thread and all co-located subscribers see packets simultaneously.
- **Pre-trade risk check race on parallel order gateways (Wrench):**
  - Probe: "A trading firm opens 10 concurrent gateway connections and blasts 10 orders simultaneously, each using 50% of its remaining buying power. How do you stop all 10 from passing risk checks without turning the risk service into a 5 ms DB bottleneck?"
  - Signal: Discusses sharding risk state by `account_id` in an in-memory single-threaded/atomic risk manager on the fast path, reserving buying power pessimistically at ingress and releasing unused reserves asynchronously upon cancel/reject/fill events.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace the latency budget of one order from gateway ingress to match confirmation if your matching engine writes to a relational database on every order."
- **Level 2 (Constraint/Property):** "Matching requires strict price-time determinism per symbol at sub-millisecond latency, which means blocking network calls, disk fsyncs per thread, and cross-thread locks inside the matching loop will blow the SLO."
- **Level 3 (Conceptual Pivot):** "Split the pipeline into three decoupled stages around an ordered sequence log: stateless gateways + in-memory pre-trade risk, per-symbol single-threaded in-memory matching engines that consume only the sequenced log, and async downstream publishers for execution reports, persistence, and market data."
- **Level 4 (Direct Rescue):** "Partition symbols across dedicated single-threaded matching engines (LMAX Disruptor style) holding each symbol's bid/ask order book in memory. Assign a monotonic sequence number and replicate the inbound command log before matching so a hot standby engine executes the identical stream for instant deterministic failover, and publish L1/L2/L3 market data asynchronously over a separate multicast/fan-out tier."

## Optimal Clarifying Questions (Candidate Checklist)

- **Order types & matching rules:** "Which order types and time-in-force flags are in scope (limit, market, cancel/modify, GTC, IOC), and is matching strict price-time priority per symbol?" (Default to propose: limit/market/cancel/replace with GTC and IOC under strict price-time priority.)
- **Scale & hot-symbol skew:** "What are the exchange-wide peak order rate, number of symbols, and worst-case order rate on a single hot symbol?" (Default to propose: 1M orders/sec peak across 10K symbols, up to 100K orders/sec on one hot symbol.)
- **Latency & determinism SLO:** "What is the internal matching latency target (sub-millisecond?), and must replay from logs reproduce exact bit-for-bit fills?" (Default to propose: < 1 ms p99 internal latency, exact deterministic replay, RPO = 0, failover < 1s.)
- **Pre-trade checks & market data:** "What pre-trade risk checks run on the hot path, and what market data feed levels (L1/L2/L3) go to how many subscribers?" (Default to propose: price collars + buying-power checks on the hot path; L1/L2/L3 feeds to ~5,000 institutional subscribers.)
- **Out-of-scope boundary:** "Can we keep T+1 post-trade settlement, retail brokerage UI, and multi-region active-active matching out of scope?" (Default to propose: yes, single primary co-located datacenter + async DR site.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Order & Event Throughput:**
  - Inbound average intraday (6.5 hours = 23,400s): ~350,000 orders/cancels per sec -> ~8.2B inbound messages/day.
  - Inbound peak: 1,000,000 orders/sec exchange-wide; single hot symbol peak = 100,000 orders/sec -> **10 microseconds/order** budget on its dedicated matching core.
  - Outbound events (~1.5x inbound for acks, fills, and market data ticks): ~525,000 events/sec avg (~12.3B/day); ~1,500,000 events/sec peak.
- **Storage Over 7-Year Regulatory Window:**
  - Daily inbound event log: 8.2B msgs * 150 B ~= 1.23 TB/day raw.
  - Daily outbound execution + market data log: 12.3B msgs * 200 B ~= 2.46 TB/day raw.
  - Total daily event log: ~3.7 TB/day uncompressed (~1.0 TB/day compressed at ~3.5x).
  - 7-year archive (252 trading days/yr * 7 = 1,764 trading days): ~6.5 PB raw / ~1.8 PB compressed in WORM/cold object storage.
- **Network Bandwidth:**
  - Inbound order ingress: 1M orders/sec * 200 B = 200 MB/sec (1.6 Gbps).
  - Public market data stream (single copy): 1.5M ticks/sec * 100 B = 150 MB/sec (1.2 Gbps).
  - Naive TCP unicast fan-out to 5,000 subscribers: 5,000 * 150 MB/sec = **750 GB/sec (6 Tbps)** -> proves mathematically why UDP multicast (150 MB/sec once on co-located LAN) or tiered regional fan-out relays are essential.
- **In-Memory Order Book Footprint:**
  - Peak resting open orders: 50M orders * ~128 bytes (order struct + doubly-linked list pointers + hash map entry) ~= **6.4 GB RAM total** across all 10,000 symbols. Partitioned across 16-32 matching engines, each engine holds < 400 MB of book state entirely in RAM (with hot price levels fitting in CPU L2/L3 cache).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Wire Protocols (Binary Fixed-Width / FIX / SBE over TCP & UDP):**
  - Order Entry (binary FIX/SBE over persistent TCP): `NewOrder(account_id, client_order_id, symbol_id, side, order_type, tif, price_ticks, qty)`, `CancelOrder(account_id, order_id | client_order_id, symbol_id)`, `ReplaceOrder(...)`.
  - Execution Reports (unicast back to originating gateway session): `ExecReport(seq_num, order_id, client_order_id, exec_type, fill_price, fill_qty, leaves_qty, match_id)`.
  - Market Data Feed (UDP multicast + TCP snapshot/gap-recovery): `MdDelta(seq_num, symbol_id, side, price_ticks, new_level_qty | order_event)` and `TradeTick(seq_num, symbol_id, price_ticks, qty)`.
- **In-Memory Order Book Data Structures (Per Symbol):**
  - Integer fixed-point prices (`int64 price_ticks`, never floating-point) to guarantee exact deterministic arithmetic.
  - **Bid / Ask Price Trees:** Two sorted structures per symbol (max-ordered bids, min-ordered asks; e.g., B-tree/RB-tree or direct-indexed dense tick array around NBBO for O(1) best bid/ask).
  - **FIFO Queue per Price Level:** Intrusive doubly-linked list of pre-allocated `Order` structs at each price level (O(1) append at tail, O(1) cancel from middle).
  - **Order Index:** Flat open-addressed hash map `order_id -> Order*` for O(1) cancel/modify lookups, plus per-account `(account_id, client_order_id)` dedup table for idempotency.
- **Persistence & Sharding:**
  - **No RDBMS on the hot path:** State is event-sourced from an append-only, memory-mapped WAL / Sequencer Journal (disk-backed ring buffer replicated to standby before/during matching) plus periodic non-blocking memory snapshots. An asynchronous downstream consumer hydrates an OLTP/OLAP database for trade history, clearing, and compliance queries.
  - **Sharding Key:** Partition strictly by `symbol_id` (static/load-balanced symbol buckets, isolating top 10 hot symbols onto dedicated CPU cores/engines so one core owns at most 1 hot symbol). Never shard a single symbol across threads.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Brokers / Market Makers (Co-located)
       |  Binary TCP (FIX/SBE)                          ^  UDP Multicast (L1/L2/L3)
       v                                                |  + TCP Gap Recovery
  +------------------+                           +------+-----------+
  | Order Entry      |  Exec Reports             | Market Data      |
  | Gateways (Auth,  |<----------------------+   | Publisher Tier   |
  | Dedup, Parse)    |                       |   +------+-----------+
  +--------+---------+                       |          ^
           |                                 |          | Outbound Ring/Log
           v                                 |          |
  +------------------+                       |   +------+-----------+
  | Pre-Trade Risk   | (Sharded by           |   | Matching Engine  |
  | Engine (In-Mem)  |  account_id)          |   | (Primary, 1 core |
  +--------+---------+                       |   |  per symbol grp) |
           |                                 |   +------+-----------+
           v                                 |          ^
  +------------------+  Replicated Sequenced |          | Consume seq 1..N
  | Sequencer +      |  Inbound Log (WAL)    +----------+
  | Replicated Log   |=================================>+------------------+
  +------------------+                                  | Hot Standby      |
           | Async                                      | Matching Engine  |
           v                                            | (Exact Replay)   |
  +------------------+                                  +------------------+
  | Trade Ledger DB  |
  | & 7-Yr Archive   |
  +------------------+
```

- **Order Submission & Matching Path (Hot Path, < 1 ms p99):**
  1. Broker sends `NewOrder` over persistent binary TCP to an Order Entry Gateway, which authenticates the session, checks `client_order_id` idempotency, and validates syntax.
  2. Order passes through the in-memory Pre-Trade Risk Engine (sharded by `account_id`), which checks price collars, symbol halt status, and pessimistically reserves buying power/position limits in microseconds.
  3. Validated order reaches the symbol partition's **Sequencer**, which stamps a strictly monotonic `seq_num` and replicates the inbound command to the durable append-only log (including the hot standby's memory/NVMe via low-latency RDMA/kernel-bypass replication).
  4. The single-threaded **Matching Engine** (pinned to a dedicated CPU core, zero locks, zero heap allocations, zero blocking I/O) consumes the command from its lock-free ring buffer (LMAX Disruptor pattern), matches crossing limit/market orders in strict price-time FIFO order, updates its in-memory book, and appends resulting `ExecReport` and `MdDelta` events to the outbound ring buffer.
  5. Downstream egress publishers asynchronously route private `ExecReport` messages back through the originating gateway (and release unused risk reserves on cancel/reject) while the Market Data Publisher broadcasts sequence-numbered L1/L2/L3 updates over UDP multicast.
- **Market Data Recovery & Book Query Path (Read Path):**
  1. Subscribers listen to live UDP multicast deltas; if a subscriber detects a missing `seq_num`, it requests the missing range from a separate TCP Retransmission / Snapshot Server (built from the outbound log), never touching the matching engine.
  2. Historical order/trade queries hit the asynchronously populated Trade Ledger DB.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Single-Threaded Per-Symbol Matching & Mechanical Sympathy:** Splitting one symbol across threads forces cross-thread locking on best bid/ask, destroying cache locality and determinism. Pinning a single-threaded event loop per symbol group with pre-allocated object pools, intrusive doubly-linked lists, and zero blocking I/O easily processes 100K-500K+ orders/sec per core in < 10-50 microseconds per order.
- **Core Bottleneck 2 - Deterministic Sub-Second Failover Without Losing State:** Because the matching engine is a pure deterministic state machine (`state_{n} = f(state_{n-1}, input_n)` using only sequence-stamped timestamps, never local `wall_clock`), a **Hot Standby** matching engine continuously replays the exact same sequenced inbound log in parallel. If the primary dies mid-day, the standby already holds the identical order book in RAM and promotes its outbound publishers in < 100-500 ms with zero lost fills (RPO = 0).
- **Core Bottleneck 3 - Fair Market Data Fan-Out & Pre-Trade Risk Concurrency:** Decoupling outbound market data via an async ring buffer + UDP multicast ensures slow receivers never backpressure the matching engine and co-located firms receive packets simultaneously (no TCP head-of-line unfairness). Sharding the in-memory Pre-Trade Risk Engine by `account_id` serializes concurrent gateway connections from the same trading firm so parallel orders cannot double-spend buying power.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Hardware FPGA matching pipelines, custom NIC DPDK/Solarflare kernel-bypass code, or equal-length fiber-optic cable physics (mentioning co-location fairness and avoiding kernel context switches is plenty).
  - Complex exotic order types (iceberg, hidden midpoint pegs, auction cross algorithms at 9:30/4:00) or regulatory CAT/SEC surveillance pipelines.
  - Multi-datacenter active-active matching for the same symbol (violates sub-millisecond physics).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Keeps databases and blocking network/disk I/O completely off the matching hot path, explaining why a single-threaded per-symbol in-memory matching loop achieves both < 1 ms latency and deterministic price-time FIFO ordering.
  - Designs deterministic event-sourced recovery: replicated inbound sequencer log + hot standby engine replaying the exact same sequence for < 1s failover with RPO = 0.
  - Uses O(1) cancel/modify book structures (price-level FIFO doubly-linked list + `order_id` hash map, integer price ticks) and partitions across symbols while isolating hot symbols.
  - Decouples market data fan-out (UDP multicast + out-of-band TCP gap recovery) so slow consumers cannot stall matching, and handles concurrent pre-trade buying-power checks by sharding risk state by `account_id`.
- **Lean No Hire signals:**
  - Writes every incoming order and match to a SQL/NoSQL database synchronously inside the matching loop.
  - Attempts to shard one symbol's order book across multiple threads/servers with distributed locks, or uses floating-point prices.
  - Streams live market data directly over synchronous TCP connections from the matching engine thread.
  - Has no deterministic failover story (e.g., tries to rebuild 200M orders from cold storage on crash, taking minutes instead of < 1s).
