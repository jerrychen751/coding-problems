# 18 - Real-Time Top-K Analytics - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/18 - Real-Time Top-K Analytics.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - High-volume click/view event ingestion (`event_id`, `item_id`/`ad_id`, `campaign_id`, event timestamp, metadata) with immutable raw-event archiving for replay/backfill.
  - Approximate Top-K trending items served over rolling 5m, 1h, and 24h windows at low latency.
  - Exact, deduplicated per-minute aggregated ad-click counts per advertiser campaign for billing/reconciliation.
  - Handling hot viral keys, event-time windowing with late-arriving mobile events, and fault-tolerant stream checkpointing.
- **Out of scope:**
  - Ad-serving auction/ranking engines, click-fraud ML scoring models, and arbitrary ad-hoc SQL analytics over raw historical clickstreams.
  - Advertiser invoicing/payment processing, user-profile personalization of Top-K feeds, and complex multi-stream joins.
  - Multi-region active-active global exact counting across continents.

## Opening Prompt (Given Upfront)

Design a real-time streaming analytics platform that computes both Top-K trending items over rolling time windows and accurate ad-click counts per advertiser campaign from a high-volume event stream.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Approximate Top-K vs. exact billing counts:** Yes - Top-K trending results may be slightly approximate (small bounded count error or minor rank swaps on near-ties are fine), whereas per-campaign ad-click counts used for billing and advertiser reconciliation must be exact.
  - **Supported time windows:** Rolling windows of 5 minutes, 1 hour, and 24 hours for Top-K trending (e.g., K = 100 to 1,000), plus 1-minute tumbling rollups for per-campaign ad-click dashboards (queryable over recent hours/days). Arbitrary custom ad-hoc time ranges over raw events are out of scope for the online serving path.
  - **Late-arriving events:** Mobile and offline clients can send click/view events several minutes late (and occasionally hours late after regaining signal). Events arriving within a bounded watermark/grace window (e.g., 5-15 minutes) must update the corresponding event-time window; very late events beyond the grace window are reconciled via batch backfill from archived raw logs.
  - **Deduplication:** Yes - duplicate click events carrying the same `event_id` (due to mobile retries, double-clicks, or at-least-once network delivery) must be deduplicated before exact ad-click billing counts are finalized.
  - **Reprocessing / bug recovery:** Raw immutable events must be preserved so pipelines can be replayed/backfilled cleanly if aggregation logic has a bug or late data needs full reconciliation.
  - **Query freshness & QPS:** Top-K feeds and advertiser dashboards must reflect new events within 5-15 seconds, serving <100ms p99 reads (~10K-50K QPS for trending feeds, ~5K QPS for advertiser campaign dashboards).
- **Scale, Traffic & Payload Numbers**
  - **Ingest rate:** 500K events/sec average, spiking to 2M events/sec peak bursts (~40B-43B events/day).
  - **Payload & raw bandwidth:** ~250-500 bytes per event -> ~125-250 MB/s average ingest (~500 MB/s-1 GB/s peak).
  - **Raw archive storage:** ~43.2B events/day * ~300 B raw (~13 TB/day raw, ~2.6 TB/day compressed); retain raw logs 30-90 days for replay/audit.
  - **Cardinality:** ~100M unique content items / ads active per day; ~1M active advertiser campaigns; top viral item can receive 200K+ clicks/sec alone.
- **Non-Functional SLOs & Consistency**
  - **Query latency:** <100ms p99 for Top-K rolling window queries and per-campaign click dashboards.
  - **Freshness:** 5-15 seconds end-to-end event-to-dashboard lag.
  - **Accuracy:** Exact deduplicated counts for ad-click billing/reconciliation; bounded error acceptable for Top-K trending.
  - **Fault tolerance:** Survive stream-processor node crashes and broker restarts without double-counting or silently dropping aggregation windows.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Edge collection gateways globally forwarding into regional/central streaming clusters (multi-region active-active exact aggregation is out of scope).
  - **Clients:** Mobile/web client telemetry SDKs sending batched HTTPS click/view events; consumer apps querying Top-K endpoints; advertiser portal querying campaign metrics.
  - **Out of scope:** User authentication, click-fraud bot detection ML, ad-targeting pipelines, and billing invoice generation.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Approximate heavy-hitter sketches (Count-Min Sketch + Min-Heap / Space-Saving) vs. exact partitioned map-reduce / Flink aggregation:** Ask how each maps to the two different accuracy requirements (trending vs. billing) and memory footprint across 100M items.
- **Lambda architecture (streaming speed layer + periodic batch accuracy layer) vs. Kappa architecture (single replayable stream pipeline):** Ask how each handles late events, code duplication, and bug backfills.
- **Stateful stream processing framework (e.g., Flink/Spark Streaming with checkpointing) vs. custom stateless consumers writing to a KV/OLAP store:** Ask how each prevents double-counting when a worker crashes mid-window.
- **Serving store (Redis/KV cache + OLAP DB like ClickHouse/Pinot/Druid vs. relational DB):** Ask how each handles <100ms p99 reads, idempotent upserts on late updates, and sliding 5m/1h/24h rollups.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - Fast Path vs. Accurate Path:** "You have two very different products reading the same 500K/s clickstream: approximate Top-K trending over 5m/1h/24h sliding windows, and exact deduplicated per-minute billing counts per campaign. Explain how your architecture serves both cleanly, why you wouldn't run a single global exact heap for 100M items, and how sliding 24h windows avoid recomputing from scratch every second."
- **Probe 2 - Windowing, Watermarks & Late Data (Wrench: Subway Tunnel Mobile Clicks):** "A user clicks an ad at 12:01:30, enters a subway tunnel, and the mobile SDK retries and delivers the event at 12:09:45 (with `event_time = 12:01:30`). Then another batch arrives 3 hours late. Walk through event time vs. processing time, how watermarks decide when a window emits, how the 8-minute-late click updates the already-published `12:01` count without double-counting, and what happens to the 3-hour-late click."
- **Probe 3 - Hot Keys & Two-Stage Aggregation (Wrench: 200K Clicks/s Viral Item):** "Breaking news drops and a single `item_id` receives 200K clicks/sec (40% of your entire average traffic). If your stream is partitioned by `item_id`, one partition and one stream worker fall behind by minutes and OOM. How do you eliminate hot-key skew while still producing accurate per-item totals?"
- **Probe 4 - Deduplication & Checkpointing (Wrench: Stream Worker Crash Mid-Sink Write):** "A stateful stream worker processes 50,000 events for minute `12:05`, writes half the results to the serving OLAP/KV store, and crashes before committing its Kafka offset. Walk through how deduplication (`event_id` state TTL), distributed checkpoints, and idempotent upserts (`SET count = X` keyed by `(campaign_id, minute_bucket)` rather than `INCREMENT`) guarantee exact counts with zero double-counting."

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if you partition the stream directly by `item_id` when one viral item gets 200K clicks/sec, or trace what happens if a stream worker crashes after running `UPDATE counts SET c = c + 100` but before committing its offset."
- **Level 2 (Constraint/Property):** "Trending tolerates bounded approximation over 100M items while billing demands exact deduplication per `event_id`; also, `INCREMENT` is not idempotent across retries whereas overwriting a window's full count is."
- **Level 3 (Conceptual Pivot):** "Split the pipeline after a durable replayable log (plus raw object-storage archive): use local pre-aggregation / salted two-stage aggregation to absorb hot keys, combine 1-minute event-time panes into rolling windows, and write idempotent upserts backed by stateful checkpoints (and batch reconciliation for very late events)."
- **Level 4 (Direct Rescue):** "Ingest events via edge gateways into a durable partitioned log (archiving raw immutable files to object storage for replay); run two-stage salted/local pre-aggregation to avoid hot partitions; compute approximate 5m/1h/24h Top-K via Count-Min Sketch + Min-Heap (or merged 1-min pane top-K) served from Redis, while running an exact stateful event-time pipeline with `event_id` deduplication, watermarks + allowed lateness, checkpointing, and idempotent `UPSERT` into an OLAP/serving store (plus hourly/daily batch reconciliation for very late clicks)."

## Optimal Clarifying Questions (Candidate Checklist)

- **Accuracy split (trending vs. billing):** Can Top-K trending tolerate bounded approximation, while ad-click counts per campaign require exact deduplicated accuracy? Default assumption: yes - approximate Top-K (K = 100-1,000), exact deduplicated per-campaign billing counts.
- **Window semantics and late data:** What windows must we serve (e.g., rolling 5m/1h/24h for Top-K, 1m tumbling for campaigns), and should windows use event time with late-arriving mobile events? Default assumption: event-time windows, 5-15 min streaming grace window + batch backfill for hours-late events.
- **Scale, cardinality, and skew:** What is avg/peak event ingest rate, unique item/campaign cardinality, and worst-case viral hot-key traffic? Default assumption: 500K/s avg (2M/s peak), 100M unique items/day, 1M campaigns, single viral item up to 200K/s.
- **Freshness, query latency, and replayability:** What is the end-to-end lag SLO, read latency/QPS, and must we retain raw events for bug backfills? Default assumption: 5-15s freshness, <100ms p99 reads (up to 50K QPS trending, 5K QPS campaign dashboards), 30-90d immutable raw archive.
- **Out-of-scope boundaries:** Confirm click-fraud ML scoring, ad auctions, arbitrary ad-hoc SQL over raw events, and billing invoice generation are out of scope.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Event ingest writes: 500K events/s avg (~43.2B events/day), 2M events/s peak.
  - Top-K trending reads: ~20K reads/s avg, ~50K reads/s peak.
  - Advertiser campaign dashboard reads: ~5K reads/s avg, ~15K reads/s peak.
- **Bandwidth:**
  - Raw event ingest (~300 B/event): 500K/s * 300 B = 150 MB/s avg; 2M/s * 300 B = 600 MB/s peak.
  - Top-K serving egress (K = 100 items * ~100 B = ~10 KB): 50K/s * 10 KB = 500 MB/s peak (easily absorbed by Redis/CDN).
- **Storage over 30-90 Day Retention:**
  - Raw immutable event archive: 43.2B events/day * 300 B = ~13 TB/day raw -> ~2.6 TB/day compressed (Parquet/zstd, ~5x). 30 days = ~78 TB; 90 days = ~234 TB in object storage.
  - Exact 1-minute campaign rollups: assuming ~20% of 1M campaigns active per minute (~200K active/min * 1,440 min/day = ~288M rows/day * 64 B) = ~18.4 GB/day raw (~6.7 TB/year raw, ~2 TB/year compressed in OLAP store).
- **Hot Cache & Memory Estimate:**
  - Streaming `event_id` deduplication state (15-min watermark window): at 500K/s * 900 s = 450M IDs * ~24 B = ~10.8 GB (up to ~43 GB at 2M/s peak), stored in sharded Flink RocksDB state + RAM block cache across workers.
  - Approximate Top-K sketches (Count-Min Sketch depth 5 x width 200K x 4 B = ~4 MB per pane): using hierarchical panes (5 x 1m + 12 x 5m + 24 x 1h = 41 panes) = ~164 MB RAM per shard!
  - Redis serving cache: Top-K lists (<1 MB total!) + hot campaign summaries (1M campaigns * 1 KB = ~1 GB RAM).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - `POST /v1/events/batch` (Edge Collector: `{events: [{event_id, event_ts_ms, item_id, campaign_id, event_type, user_hash}]}`) -> `202 Accepted`
  - `GET /v1/trending?window=5m|1h|24h&k=100` -> `{window_end_ts, items: [{item_id, approx_count}]}`
  - `GET /v1/campaigns/{campaign_id}/metrics?start=<ts>&end=<ts>&granularity=1m` -> `{buckets: [{minute_ts, exact_clicks}]}`
- **Storage Choices & Rationale:**
  - **Partitioned Durable Log (Kafka) + Raw Object Storage (S3 Parquet):** Decouples 2M/s ingest spikes from downstream processors and provides immutable replay/backfill for late data and pipeline bug fixes.
  - **Redis for Top-K Serving:** Serves 50K QPS of tiny precomputed Top-K lists in <5ms p99.
  - **OLAP / Real-Time Analytics Store (ClickHouse / Apache Pinot / Druid) for Campaign Metrics:** Supports high-rate idempotent upserts (`ReplacingMergeTree` / upsert table) and <100ms p99 range rollups over 1-minute buckets.
- **Data Model, Keys & Partitioning:**
  - Kafka raw topic: Partitioned by `event_id` (or random round-robin for Stage 1) so even a 200K/s viral `item_id` spreads uniformly across all partitions.
  - Exact campaign rollup table (OLAP): Primary/Upsert Key `(campaign_id, minute_bucket_ts)`, columns `(exact_clicks BIGINT, version_ts)`. Sharded by `hash(campaign_id)`. Overwriting the full bucket count (`UPSERT SET exact_clicks = X`) makes retries and late-data updates strictly idempotent.
  - Redis Top-K keys: `topk:{window}` (Sorted Set or serialized JSON blob refreshed every 5s).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Mobile / Web SDKs (Batched HTTPS)
              |
              v
  +-----------------------+
  | Edge Collector Fleet  |
  +-----------------------+
              |
              v
  +-----------------------+       immutable raw archive (replay / >15m backfill)
  | Kafka Raw Event Log   | ----------------------------------------+
  | (Partition by event)  |                                         v
  +-----------------------+                                 +----------------+
       |              |                                     | S3 Parquet     |
       | Fast Path    | Accurate Path (Event-Time)          | Raw Archive +  |
       v              v                                     | Batch Backfill |
  +--------------+  +---------------------------------+     +----------------+
  | Stage 1      |  | Flink Stateful Exact Pipeline   |             |
  | Salted Pre-  |  | - Dedup by event_id (RocksDB)   |             | hourly/daily
  | Agg (CMS +   |  | - Watermarks + 15m Lateness     |             | reconcile
  | Min-Heap)    |  | - Distributed Checkpoints       |             |
  +--------------+  +---------------------------------+             |
         |                        | idempotent UPSERT               |
         v (merge 1m panes)       v (campaign_id, minute_ts)        v
  +--------------+        +-----------------------------------------+
  | Redis Top-K  |        | OLAP Serving Store (ClickHouse / Pinot) |
  +--------------+        +-----------------------------------------+
         ^                                    ^
         | <100ms p99 (50K QPS)               | <100ms p99 (5K QPS)
  Consumer Trending API                Advertiser Dashboard API
```

- **Fast Path (Approximate Top-K Trending over 5m / 1h / 24h):**
  1. Stage-1 Flink operators read Kafka partitions (spread evenly by `event_id` so viral items never create hot partitions) and perform local 1-minute pane pre-aggregation using a Count-Min Sketch + Heavy-Hitter Min-Heap (or Space-Saving / HeavyKeeper) per subtask.
  2. Every 5 seconds, Stage-2 aggregators merge the compact per-shard heavy-hitter candidates across shards and combine sliding 1-minute panes (adding the newest 1m pane, subtracting/dropping the expiring pane) to maintain 5m, 1h, and 24h Top-K without rescanning 24h of raw data.
  3. Results publish to Redis (`topk:5m`, `topk:1h`, `topk:24h`) for <10ms serving.
- **Accurate Path (Exact Deduplicated Campaign Clicks):**
  1. Exact Flink job partitions by `hash(event_id)` first for stateful `event_id` deduplication (RocksDB keyed state with TTL = watermark + allowed lateness + safety buffer, e.g., 1 hour), filtering out network retries and double-clicks.
  2. Deduplicated events undergo **two-stage salted aggregation**: Stage 1 aggregates by `(campaign_id, minute_bucket, salt=0..N-1)` to defeat hot campaigns, then Stage 2 sums partial counts by `(campaign_id, minute_bucket)`.
  3. Flink uses **event-time watermarks** (e.g., `max_seen_event_ts - 10s`) with **15 minutes of allowed lateness**: it emits early updates every 5-10s and re-emits updated full totals whenever a late click arrives within 15 minutes.
  4. Sink writes **idempotent `UPSERT`s** (`SET exact_clicks = total`) keyed by `(campaign_id, minute_bucket)` backed by Flink Chandy-Lamport distributed checkpoints.
  5. Events arriving >15 minutes late (e.g., 3 hours later) route to a side output / S3 archive; an hourly/daily Spark batch job recomputes exact deduplicated counts over the affected hour from immutable S3 raw logs and overwrites the OLAP buckets cleanly.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Hot Viral Key (200K Clicks/s):** Partitioning Kafka or Flink directly by `item_id` or `campaign_id` melts one partition. Partition raw ingest by `event_id` (uniform) and apply **two-stage local/salted pre-aggregation** (`(key, salt)` -> `key`), shrinking 200K raw events/s into ~100 tiny partial-sum updates/s before the final key-by shuffle.
- **Core Bottleneck 2 - Late Mobile Events & Exactness Without Double-Counting:** Distinguish **event time** (when the user clicked) from **processing time** (when the server received it). Watermarks + 15-min allowed lateness handle subway-tunnel retries in real time; immutable S3 raw archive + batch reconciliation handles hours-late events and code bugs (Lambda / Kappa-with-replay). Crucially, never sink via `INCREMENT count += delta` (which double-counts on crash-before-offset-commit); always sink full window totals via idempotent `UPSERT(campaign_id, minute_bucket, total)` paired with stateful checkpoints.
- **Core Bottleneck 3 - Sliding 24h Top-K Memory & Compute:** Keeping an exact heap over 100M items for 24h wastes tens of GB and stalls updates. Pairing 1-minute event-time panes with Count-Min Sketch + bounded Min-Heap (or Space-Saving) bounds memory to a few hundred MB and turns sliding-window expiry into O(1) pane eviction.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design ML click-fraud classifiers, real-time bidding ad auctions, custom Flink Raft/Paxos checkpoint storage engines, arbitrary ad-hoc SQL query planners over raw clickstreams, or multi-region active-active exact distributed counting.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Cleanly splits the architecture by requirement: approximate sketches / pane-merged Top-K for trending vs. stateful event-time exact deduplicated aggregation + batch reconciliation for billing.
  - Solves hot-key skew (200K/s viral item) via uniform raw partitioning + two-stage salted/local pre-aggregation.
  - Correctly explains event time vs. processing time, watermarks + allowed lateness, stateful checkpointing, and why idempotent `UPSERT` (full bucket value) beats non-idempotent `INCREMENT` on crash recovery.
- **Lean No Hire Signals:**
  - Partitions the stream directly by `item_id` or uses a single unsharded Redis `ZINCRBY` for 2M events/s across 100M items.
  - Uses `INCREMENT` updates to a DB without checkpointed idempotency, allowing worker crashes to double-count billing clicks.
  - Ignores late-arriving mobile events (dropping them or counting them in the wrong minute via processing time) or lacks a raw immutable archive for replay.
