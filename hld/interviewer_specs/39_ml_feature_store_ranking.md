# 39 - ML Feature Store and Real-Time Ranking Pipeline - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Online low-latency feature serving for multi-stage retrieval and ranking, dual online/offline feature storage with a unified feature registry, batch + streaming feature ingestion and freshness, point-in-time historical joins for training data generation (preventing online-offline skew and data leakage), and streaming feature backfills.
- **Out of scope:** Neural network architecture design, distributed GPU training clusters, model hyperparameter tuning/AutoML, and ad auction pricing/bidding theory.

## Opening Prompt (Given Upfront)

Design an ML feature store and real-time ranking pipeline that serves fresh user and item features to a recommendation or ads ranking system while keeping online serving consistent with offline model training.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Online serving path: given a ranking request (`user_id`, request context, and a candidate set of items returned by candidate retrieval), fetch user features, item features, and user-item cross features so the ranking model can score and order the top items.
  - Offline training path: ML engineers provide a labeled historical dataset of `(user_id, item_id, event_timestamp, label)` and request a training table containing the exact feature values that existed *as of* `event_timestamp` (point-in-time correctness, zero future data leakage).
  - Feature freshness tiers:
    - Batch features (e.g., 30-day purchase count, item category embeddings) computed hourly or daily.
    - Near-real-time streaming features (e.g., user clicks/impressions in the last 5 minutes, item trending CTR in last 10 minutes) updated continuously from live event streams.
    - Request-time / on-demand features (e.g., time of day, distance between user GPS and store) computed synchronously during the ranking call.
  - Unified feature definitions: a central feature registry tracks feature schemas, owners, transformations, TTLs, and versions so online serving and offline training compute identical logic without training-serving skew.
  - Graceful degradation: if a streaming feature pipeline lags or a non-critical feature group is temporarily unavailable, the ranking pipeline must fall back to cached or default feature values and still return ranked results rather than failing the user page.
- **Scale, Traffic & Payload Numbers**
  - Serving QPS: 200,000 ranking requests/sec peak (~80,000 QPS average).
  - Fan-out per request: candidate retrieval narrows a catalog of ~50M active items down to ~300 candidates average (range 200-500) per ranking call -> fetching 1 user entity + ~300 item entities per request (~24M avg, ~60M peak item feature lookups/sec before batching/caching; up to 100M/sec at 500 candidates).
  - Entity catalog & feature sizes: ~100M active users, ~50M active items, ~50-200 features per entity (~2 KB average feature vector per entity, range 1-4 KB -> ~300 GB raw active online feature working set, ~600-900 GB with storage/replication overhead).
  - Streaming ingest volume: ~500,000 to 1,000,000 user interaction events/sec (~750K avg, ~500 B/event) updating streaming aggregates.
  - Offline history: retain 1-2 years of timestamped feature snapshots and interaction logs (hundreds of TB to low PB compressed); typical offline training jobs join 50M-200M labeled examples over a 30-90 day window.
- **Non-Functional SLOs & Consistency**
  - Latency: < 15 ms p99 for the full feature-fetch batch (user + 200-500 candidate items) within a ~100 ms end-to-end ranking budget; feature fetches must enforce a hard per-call timeout (e.g., 10-12 ms) and return partial results with missing/stale flags rather than stalling the ranking request.
  - Freshness: streaming features reflected online within < 5-10 seconds of the user action; batch features materialized within 1-2 hours of batch job completion.
  - Consistency: online-offline parity (same transformation code and point-in-time semantics); eventual consistency of a few seconds on streaming feature writes is acceptable, while point-in-time joins offline must strictly exclude any feature timestamp greater than `event_timestamp`.
  - Availability: 99.99% for the online serving path.
- **Geography, Clients & Out-of-Scope Components**
  - Multi-region active serving (online feature stores replicated per serving region so ranking calls never cross continents); offline training lakehouse lives in a primary analytics region.
  - Out of scope: GPU inference kernel optimization, model training framework internals, and user-facing feed UI rendering.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Online store engine (in-memory KV like Redis vs. low-latency SSD-backed KV like DynamoDB / Aerospike / RocksDB):** If asked which database to use for online features, reflect back: "At 200K ranking QPS x 300 candidate items (~60M item lookups/sec) and a < 15 ms p99 budget, what tradeoffs do you see in network fan-out, RAM cost, and tail latency?"
- **Offline store format (columnar lakehouse like Parquet/Iceberg vs. cloud data warehouse):** Ask how each handles petabyte-scale point-in-time ASOF joins and schema evolution across 1-2 years of feature history.
- **Online-offline sync pattern (dual-write from streaming engine vs. materialize from offline store + streaming overlay vs. log-serving-values for training):** Ask how each prevents training-serving skew and handles historical backfills when a new streaming feature is invented.
- **Retrieval-to-ranking handoff (two-stage ANN retrieval -> feature hydration -> heavy ranker vs. co-located item feature cache on ranking servers):** Ask where the network bottleneck hits first when fetching 500 candidate feature vectors per request.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **60M item-feature lookups/sec within 15 ms p99 (Key Challenge: two-stage retrieval + ranking & online KV scaling):**
  - Probe: "Your candidate generator returns 300 item IDs per request at 200K QPS. That is 60 million item lookups per second! If the ranking service makes 300 separate KV calls, tail latency explodes. How do you hit < 15 ms p99 and avoid hot-item meltdowns?"
  - Signal: Uses batched multi-get (`MGET`) grouped by shard, packs features by feature-group/entity into compact binary blobs (e.g., Protobuf/FlatBuffers) instead of per-feature keys, exploits Zipfian item popularity with an in-process L1 cache (or co-located read-only item-feature replicas) on ranking hosts for hot items, and applies a lightweight L1 ranker before hydrating heavy features for the top 50 candidates.
- **Point-in-time joins and preventing online-offline skew (Key Challenge: dual online/offline stores & point-in-time joins):**
  - Probe: "An ML engineer trains a new ranking model by joining yesterday's click labels with today's latest item-CTR table. Offline AUC looks amazing, but online revenue crashes in production. What went wrong, and how does your feature store prevent it systematically?"
  - Signal: Diagnoses target/future data leakage and transformation drift; enforces point-in-time ASOF joins (`feature_ts <= label_ts` with max TTL lookback) over immutable timestamped offline feature logs, shares versioned transformation code (or logs exact online feature vectors served at inference time as an immutable training log) so online and offline values match bit-for-bit.
- **Backfilling a brand-new streaming feature (Key Challenge: streaming feature backfills):**
  - Probe: "A data scientist invents a new real-time feature: `user_clicks_in_last_10_minutes`. They need 6 months of historical values to train a model before launching, plus live updates online once launched. How do you backfill 6 months of sliding-window streaming features without writing two diverging codebases?"
  - Signal: Replays raw historical event logs from object storage through the exact same unified windowed transformation engine (e.g., unified batch/stream framework or shared UDFs) in bounded time-range partitions to populate the offline store, then runs a one-time bulk load / warm-up of the recent window into the online store before cutting over live streaming ingestion.
- **Streaming pipeline lag spike during peak traffic (Wrench):**
  - Probe: "During Black Friday, the streaming feature pipeline falls 20 minutes behind, leaving `clicks_last_5m` stale or expired. How do you detect this silently degrading model quality and degrade gracefully?"
  - Signal: Attaches `event_ts` / `updated_at` metadata per feature group, monitors feature freshness and distribution drift (null rate / mean shift), skips or substitutes neutral defaults / last-known-good values past TTL rather than feeding stale/corrupt features blindly, and falls back to a simpler batch-only ranking model if streaming features breach staleness SLOs.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Multiply 200K ranking QPS by 300 candidate items per request, and also trace what happens if offline model training reads directly from the mutable online key-value store."
- **Level 2 (Constraint/Property):** "Online ranking needs sub-15 ms point/batch lookups of the *latest* feature values, whereas offline training needs massive sequential scans of *historical* feature values at exact past timestamps. Can one single database satisfy both cleanly?"
- **Level 3 (Conceptual Pivot):** "Adopt a dual-store architecture governed by one Feature Registry: a low-latency online KV store (plus local hot-item caching and batched reads) for inference, an append-only columnar offline lakehouse supporting point-in-time joins for training, and shared batch/streaming ingestion pipelines feeding both."
- **Level 4 (Direct Rescue):** "Run two-stage retrieval -> ranking where the ranker fetches 1 user + batched candidate item feature blobs from a sharded online KV store (with in-memory L1 cache for hot items and Protobuf-packed feature groups) in < 15 ms p99. Feed both the online KV store and a time-partitioned Parquet/Iceberg offline lakehouse from unified batch + streaming pipelines (plus optional inference-time feature logging) so offline training runs leak-free point-in-time ASOF joins."

## Optimal Clarifying Questions (Candidate Checklist)

- **Serving QPS & candidate fan-out:** "What is the peak ranking QPS, how many candidate items are hydrated per request, and what is the feature-fetch latency budget?" (Default to propose: 200K peak QPS, ~300 candidates/request -> 60M item lookups/sec before caching, < 15 ms p99 feature-fetch budget.)
- **Feature freshness tiers:** "Do we need batch features (hourly/daily), near-real-time streaming aggregates (5-10s lag), and request-time on-demand features?" (Default to propose: yes, all three tiers governed by one feature registry.)
- **Offline training & parity:** "Must the platform generate point-in-time correct historical training datasets without future data leakage, and support backfilling newly invented streaming features?" (Default to propose: yes - strict point-in-time ASOF joins and unified streaming backfill.)
- **Entity scale & payload size:** "How many active users and items exist, and how large is each entity's feature vector?" (Default to propose: 100M users, 50M items, ~2 KB average feature vector -> ~300 GB raw working set.)
- **Degradation behavior:** "If the streaming pipeline lags or a feature group is unreachable, should ranking fail or degrade gracefully?" (Default to propose: degrade gracefully with strict 10-12 ms timeouts, stale/default fallbacks, and freshness alerts.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Online Lookup Fan-Out (The Core Scaling Bottleneck):**
  - Ranking requests: 80,000 QPS avg, 200,000 QPS peak.
  - User feature lookups: 80K/sec avg, 200K/sec peak.
  - Raw item feature lookups (~300 candidates/request): 24M/sec avg, **60M/sec peak** (up to 100M/sec at 500 candidates).
  - Naive network bandwidth without local caching: 60M items/sec * 2 KB = **120 GB/sec (960 Gbps)** -> proves why in-process L1 hot-item caching + compact binary packing is mandatory!
  - With Zipfian in-process L1 cache on ranking hosts (top 1M hot items * 2 KB = **2 GB RAM per ranker**, capturing ~80% of candidate lookups) + compact ~1 KB binary-packed item features: online KV misses drop 5x to **~4.8M/sec avg, ~12M/sec peak** (~4.8 GB/sec avg, ~12 GB/sec peak cluster bandwidth).
- **Streaming Ingest & Online Write Rate:**
  - Raw interaction events: 750K events/sec avg (1M peak) * 500 B = 375 MB/sec avg (500 MB/sec peak).
  - After 5-second micro-batch / windowed aggregation in stream processors: ~100K-300K online KV updates/sec (~200-600 MB/sec).
- **Storage Over Retention Window:**
  - **Online KV Store (per serving region):** (100M users + 50M items) * 2 KB avg = **300 GB raw** (~600-900 GB per region with 2x-3x replication + index overhead; easily fits on 15-30 NVMe/RAM KV nodes per region).
  - **Offline Lakehouse (1-2 years):**
    - Raw interaction logs: 375 MB/sec * 86,400 = 32.4 TB/day raw -> ~8.1 TB/day compressed (at 4x) -> **~3.0 PB/year** (~5.9 PB over 2 years).
    - Timestamped feature snapshots + streaming change logs: ~1-2 TB/day compressed -> ~365-730 TB/year (~0.7-1.5 PB over 2 years).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - Online Feature Serving (gRPC / Protobuf): `GetOnlineFeatures(feature_view_versions[], entity_keys: {user_id, item_ids[]}, request_ctx)` -> `{user_features, item_features_map, freshness_flags[]}`
  - Offline Training Dataset Generation (Async Batch Job): `GetHistoricalFeatures(entity_df_uri, feature_refs[], max_ttl)` -> `{job_id, output_parquet_uri}` (executes point-in-time ASOF join)
  - Feature Registry Control Plane: `RegisterFeatureView(name, version, entity_type, schema, transform_spec, ttl, online_enabled)`
- **Storage Engines & Data Model:**
  - **Online Store (Low-Latency Sharded KV: Redis Cluster for ultra-hot user/streaming features + Aerospike/DynamoDB/RocksDB-backed KV on NVMe for full 300 GB entity set):**
    - **Key Layout:** Pack features by **Feature Group** (not 1 key per feature!) into compact versioned binary blobs (Protobuf/FlatBuffers) keyed by `(entity_type, entity_id, feature_group_id)` -> `{encoded_feature_blob, event_ts, schema_version}`.
    - **Sharding:** Hash-partition by `entity_id`. Client SDK groups the 300 candidate `item_ids` by destination shard and issues parallel batched `MGET` RPCs (e.g., 10-20 shard RPCs instead of 300 sequential calls).
  - **Offline Store (Columnar Lakehouse: Iceberg/Parquet on S3/GCS):**
    - Append-only time-partitioned tables per feature group: `(dt, hr, entity_id, event_ts, feature_cols...)`, sorted by `(entity_id, event_ts)` inside partitions for efficient point-in-time ASOF joins.
  - **Feature Registry (PostgreSQL + Git-backed specs):** Stores feature schemas, versioned transformation code/UDFs, owners, TTLs, and online/offline table pointers so both paths stay locked to the same definition.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  User Request (200K QPS peak)
       |
       v
  +------------------+     1. ANN Retrieval     +--------------------+
  | Ranking Service  |------------------------->| Candidate Service  |
  | (Stateless)      |<--- 300 item_ids --------| (50M -> 300 items) |
  |                  |                          +--------------------+
  |  2. Check L1     |
  |  Item Cache      |     3. Batched Shard MGET (60M -> 12M misses/s)
  |  (2 GB RAM, 80%) |------------------------->+--------------------+
  |                  |<--- Packed Protobuf -----| Online Feature KV  |
  |  4. On-Demand    |     (< 15 ms p99)        | (Redis / Aerospike |
  |  Features +      |                          |  ~300 GB/region)   |
  |  Model Inference |                          +---------+----------+
  +--------+---------+                                    ^
           | 5. Async Log Served Feature Vectors          | Dual Materialize
           |    + User Interaction Events (750K/s)        | (Batch + 5s Stream)
           v                                    +---------+----------+
  +--------+---------+     Unified Transform    | Batch (Spark) &    |
  | Kafka Event Bus  |------------------------->| Stream (Flink)     |
  +--------+---------+     (Feature Registry)   +---------+----------+
           |                                              | Append Timestamped
           v                                              v Snapshots
  +--------+----------------------------------------------+----------+
  | Offline Feature Lakehouse (S3 + Iceberg/Parquet, 1-2 Yr History) |
  |  -> Point-in-Time ASOF Join Engine -> Training Datasets          |
  +------------------------------------------------------------------+
```

- **Online Ranking & Feature Hydration Path (Read Path, < 15 ms p99):**
  1. Ranking Service receives `(user_id, request_ctx)` and calls Candidate Retrieval (ANN vector index / inverted index) to narrow 50M items down to ~300 candidate `item_ids`.
  2. Ranking Service checks its local in-process **L1 Item Feature Cache** (~2 GB RAM holding top 1M hot items refreshed every 30-60s via TTL or push stream), resolving ~80% of candidate items locally with zero network I/O.
  3. For `user_id` plus the remaining ~60 cache-miss `item_ids`, the Feature Client groups keys by shard and fires parallel batched `MGET` RPCs with a hard 10-12 ms timeout to the regional Online KV Store.
  4. On-demand request-time transforms (e.g., distance from user GPS, hour-of-day) run inline; expired or timed-out feature groups are marked stale and filled with neutral defaults.
  5. Model Inference scores the candidates (optionally using a fast L1 ranker on cheap features to prune 300 -> top 50 before hydrating heavy cross-features), returns top items, and asynchronously logs `(user_id, item_id, ts, served_feature_vector)` to Kafka.
- **Ingestion & Offline Point-in-Time Join Path (Write / Training Path):**
  1. **Batch pipelines (Spark):** Compute daily/hourly aggregates from the lakehouse, write timestamped Parquet partitions to the Offline Store, and bulk-materialize the latest values into each region's Online KV Store.
  2. **Streaming pipelines (Flink):** Consume interaction events from Kafka (750K/sec), compute sliding-window aggregates (`clicks_5m`, `trending_ctr_10m`) using registry-defined transformations, upsert into Online KV every 5s (meeting < 5-10s freshness), and append changelog records to the Offline Store.
  3. **Offline Training Join:** Given labeled examples `(user_id, item_id, event_ts, label)`, the Spark/Iceberg engine executes a point-in-time **ASOF join** selecting the latest feature row with `feature.event_ts <= label.event_ts` and `label.event_ts - feature.event_ts <= feature_ttl` (or reads logged online inference vectors directly for exact bit-for-bit serving parity).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Surviving 60M Lookups/Sec Within 15 ms p99:** Four stacked optimizations make 200K QPS * 300 items feasible: (a) pack features by feature group into compact binary blobs (Protobuf/FlatBuffers) instead of per-feature KV keys, (b) exploit Zipfian item popularity with an in-process L1 item cache on ranker hosts (2 GB RAM cuts KV lookups 5x from 60M/s to 12M/s), (c) group KV misses by shard for parallel batched `MGET`s (eliminating 300 serial RTTs), and (d) optionally run a lightweight two-pass ranker (hydrate heavy features only for top 50 after coarse scoring).
- **Core Bottleneck 2 - Eliminating Online-Offline Skew & Target Leakage:** Training against today's mutable online table leaks future clicks into yesterday's labels, inflating offline AUC while crashing production CTR. Enforcing immutable timestamped offline tables with strict `feature_ts <= label_ts` ASOF joins eliminates leakage, while sharing versioned transformation definitions via the Feature Registry (and/or logging exact served feature vectors at inference time for training) eliminates code/computation skew.
- **Core Bottleneck 3 - Backfilling New Streaming Features & Handling Pipeline Lag:** To backfill 6 months of a brand-new `user_clicks_last_10m` feature without writing two diverging codebases, replay raw historical event logs from S3 through the exact same unified windowed transformation engine (e.g., Flink batch mode or shared UDF library) in bounded time partitions into the Offline Store, then bulk-load the most recent 10-minute state into Online KV before turning on live streaming. When streaming lags during Black Friday, `event_ts` metadata on every feature blob lets the serving layer detect TTL breaches, substitute neutral defaults (or fall back to a batch-only ranking model), and alert on null-rate/mean-shift drift.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Neural network model architectures (deep-and-cross, transformers), GPU TensorRT kernel batching, or distributed training parameter servers.
  - Real-time ad auction pacing/bidding theory or multi-armed bandit exploration algorithms.
  - Building a custom distributed KV engine from scratch instead of specifying key packing, batching, caching, and sharding on an existing KV tier.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Computes the 60M item lookups/sec fan-out early and designs concrete mitigations: feature-group binary packing, in-process L1 hot-item caching (Zipfian distribution), and shard-grouped batched `MGET`s.
  - Adopts a dual online/offline store governed by a unified Feature Registry, clearly diagnosing future data leakage and explaining point-in-time ASOF joins (plus inference-time feature logging as an extra parity check).
  - Separates batch, streaming (< 5-10s), and on-demand feature tiers, and explains how to backfill a brand-new streaming feature over 6 months without diverging codebases.
  - Builds in graceful degradation: hard per-fetch timeouts, `event_ts` staleness checks, default fallbacks, and batch-model fallback during streaming lag.
- **Lean No Hire signals:**
  - Makes 300 individual sequential KV/SQL lookups per ranking request (or queries the offline warehouse during online serving), blowing the 15 ms SLO by orders of magnitude.
  - Uses one single mutable online database for both serving and historical training (causing catastrophic future data leakage and OLAP scan contention).
  - Proposes writing completely separate Python/SQL offline scripts and Java/C++ online pipelines with no parity, registry, or backfill strategy.
  - Fails the entire ranking response when a single non-critical streaming feature group lags or times out.
