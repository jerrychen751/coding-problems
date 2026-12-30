# 35 - Distributed Log Aggregation and Search - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Host/container log collection agents, resilient ingestion pipeline with buffering and parsing, indexed search across structured fields and log text, tiered retention lifecycle (hot/warm/cold), and basic time-series count histograms for troubleshooting.
- **Out of scope:** Distributed tracing span assembly, numeric Prometheus-style metrics monitoring, SIEM security threat detection rules, and rich dashboard/RBAC web UI authoring.

## Opening Prompt (Given Upfront)

Design a distributed log aggregation and search system that collects application logs from thousands of microservices and lets engineers query them during incidents.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Collect structured JSON logs and semi-structured plain-text logs from microservices running across VMs and containers, enriching each event with host, service, environment, region, and timestamp metadata.
  - Core query patterns: filter by time range + structured metadata (`service`, `env`, `level`, `host`, `request_id`), search keywords/phrases in the message body, paginate matching log lines in reverse-chronological order, and display match counts bucketed over time (histogram).
  - Real-time tailing (`live tail`) for a single service is nice-to-have; prioritize reliable indexed search during outages first.
  - Log collection must never crash, block, or exhaust CPU/disk on the host application even if the central logging backend is completely down.
  - Support rehydrating/querying older archived logs on demand for compliance or postmortems.
- **Scale, Traffic & Payload Numbers**
  - Fleet size: ~5,000 microservices running across ~50,000 hosts/containers (~1 GB/host/day average, ~12 KB/sec/host avg, up to ~10 MB/sec burst on top-talker edge proxies).
  - Ingestion volume: 50 TB/day of raw uncompressed logs (~580 MB/sec average, spiking 5x to ~2.9 GB/sec peak during major outages when error logging surges).
  - Event rate & size: average log event ~750 B (range 500 B to 1 KB) -> ~50B-100B log lines/day (~600K-1.2M lines/sec avg, ~3M-5M lines/sec peak).
  - Retention tiers: 30 days directly searchable (7 days fast hot tier + 23 days lower-cost warm tier) plus 365-day (1-year) cold archive for compliance/rehydration (raw logs typically compress 5x-10x, ~7x average).
  - Query traffic: ~100-200 concurrent engineer queries/sec steady state, spiking to ~1,000 QPS during major incidents; 90%+ of queries target the last 1-24 hours.
- **Non-Functional SLOs & Consistency**
  - Freshness: < 30 seconds ingest-to-searchable lag at p99 under normal load.
  - Query latency: p95 < 2 seconds for time-bounded queries against the hot tier (last 24 hours); 10-30 seconds acceptable for warm-tier queries; async/minutes acceptable for cold archive rehydration.
  - Delivery & durability: at-least-once delivery for normal operation (minor duplicates acceptable if deduplicated or tolerable in search); under extreme sustained backend outage, bounded host ring-buffer drop (shedding `DEBUG`/`INFO` first and incrementing a visible drop-counter metric) is preferable to crashing or blocking the production microservice.
  - Availability: 99.9% for ingestion and search; the logging system must stay usable specifically when production services are throwing errors.
- **Geography, Clients & Out-of-Scope Components**
  - Deployed per cloud region (logs stay regional for egress cost and data residency, with optional cross-region query federation out of scope unless asked).
  - Out of scope: numeric time-series alerting/metrics, distributed tracing, log-based billing/metering, and fine-grained per-field PII redaction pipelines (mentioning PII scrubbing briefly at ingest is fine, but not a primary deep dive).

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Indexing strategy (full-text inverted index like Elasticsearch/OpenSearch vs. label-only index with compressed log chunks like Grafana Loki):** If asked how to index logs, reflect back: "What tradeoffs do you see in storage/RAM cost, write throughput, and arbitrary keyword search latency at 50 TB/day, and which would you recommend?"
- **Ingestion transport & buffering (host agent -> partitioned streaming queue like Kafka -> indexers vs. direct HTTP push from agents to ingest nodes):** Ask how each handles a 5x incident log storm or an indexer cluster maintenance restart.
- **Agent backpressure policy (bounded local disk ring buffer + drop oldest/debug logs vs. blocking stdout writes):** Ask what failure mode happens on production hosts under each policy.
- **Index rollover & sharding strategy (time-based daily/hourly rollover vs. size-based rollover e.g. 50 GB/shard, and shard key choice):** Ask how they avoid tiny-shard explosion or oversized unmovable shards across 50 TB/day.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Incident error-log storm and backpressure (Key Challenge: agent backpressure & buffering):**
  - Probe: "A bad config push causes 100 microservices to log stack traces at 10x normal volume, pushing ingress from 600 MB/sec to 5 GB/sec. Your indexing tier cannot keep up. Trace how backpressure propagates without dropping critical `ERROR` logs from unrelated services or crashing app hosts."
  - Signal: Uses local disk-backed agent buffers with hard CPU/disk caps, decoupled partitioned streaming queue (absorbs bursts for hours), per-tenant/per-service ingestion rate quotas, priority shedding (drop `DEBUG`/`INFO` before `ERROR`), and dynamic log sampling.
- **Storage cost explosion at 50 TB/day (Key Challenge: index lifecycle rollover & cold-storage cost control):**
  - Probe: "Your CFO flags that storing 30 days of 50 TB/day with full-text inverted indexes and 2x replication is costing millions per month. How do you cut storage and compute cost by 3x-5x without breaking the <2s recent-search SLO?"
  - Signal: Implements Index Lifecycle Management (ILM): rolls over indices by size/age (e.g., 50 GB shards), keeps only 3-7 days on NVMe hot nodes, force-merges and moves days 8-30 to warm nodes (cheaper disks, 1 replica, read-only), archives compressed Parquet/gzip chunks directly from the ingest stream to object storage for 1-year cold retention, and compares selective field indexing or label-indexed chunks vs. indexing every token.
- **Mapping explosion from dynamic JSON fields (Key Challenge: full-text vs. log-label indexing):**
  - Probe: "A developer starts logging a dynamic JSON object where user UUIDs or request IDs are JSON keys (`{"user_98123": {...}}`). Within an hour, your search cluster metadata explodes to 100,000 fields and cluster state updates stall. How do you prevent one bad log schema from taking down the platform?"
  - Signal: Enforces strict per-index field-count caps, flattens unknown/nested attributes into a non-indexed or flattened payload field, validates/normalizes schema at the ingestion parser tier, and isolates high-risk/noisy tenants onto separate indices.
- **Out-of-order timestamps and hot shard skew (Wrench):**
  - Probe: "One giant edge-proxy service produces 40% of all logs (20 TB/day). If you shard by `service_name`, one shard melts; if you shard randomly, every single-service query fans out to every node. How do you shard and route queries?"
  - Signal: Combines time-bucketed rollover indices with dedicated index/tier isolation for top-talker services (or salted `(service, bucket)` routing), keeping shard counts bounded so queries prune by time range + service metadata before scanning.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Compute the raw storage needed for 30 days at 50 TB/day before and after indexing overhead; can a single flat storage tier hold all of it affordably?"
- **Level 2 (Constraint/Property):** "90%+ of queries hit the last 24 hours, while 5x traffic spikes happen specifically during production incidents when the logging system is needed most. What two architectural separations follow from those facts?"
- **Level 3 (Conceptual Pivot):** "Decouple log producers from indexers using a local bounded-disk agent plus a durable streaming queue, and split storage into a hot/warm/cold lifecycle with dual-writing raw compressed logs directly to cheap object storage."
- **Level 4 (Direct Rescue):** "Run lightweight host agents (bounded local disk buffer, batch + gzip) pushing to a partitioned streaming queue (Kafka) with per-service quotas. Fork two consumers: one writes compressed time-partitioned raw logs directly to object storage for the 1-year cold archive, and one parses and indexes into a hot/warm search cluster (or label-indexed chunk store) managed by ILM rollover (hot NVMe -> warm HDD -> delete after 30 days)."

## Optimal Clarifying Questions (Candidate Checklist)

- **Log formats & query patterns:** "Do we need arbitrary full-text keyword search across unstructured message bodies, or primarily structured label/metadata filtering (`service`, `level`, `request_id`) plus time-bucketed count histograms?" (Default to propose: both structured metadata filters and keyword search in messages, plus time-bucketed histograms.)
- **Ingestion volume & incident burst:** "What is the daily raw log volume, average event size, and worst-case surge multiplier during a major outage?" (Default to propose: 50 TB/day raw, ~750 B/event, 5x surge during incidents.)
- **Retention & query recency:** "How long must logs stay hot/searchable vs. archived for compliance, and what fraction of queries hit recent logs?" (Default to propose: 7 days hot + 23 days warm searchable + 1-year cold archive; 90%+ queries target last 24h.)
- **Host failure isolation:** "If the central logging backend goes down, should host agents block the application or shed logs under bounded CPU/disk budgets?" (Default to propose: never block or OOM the app host; bounded local disk ring buffer with priority shedding of `DEBUG`/`INFO` before `ERROR`.)
- **Freshness & latency SLOs:** "What ingest-to-searchable lag and query latency are expected?" (Default to propose: < 30s ingest freshness, < 2s p95 query latency on hot tier.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Ingestion Rate & Bandwidth:**
  - Raw throughput: 50 TB/day / 86,400s ~= 580 MB/sec avg; 5x outage peak ~= 2.9 GB/sec raw.
  - Wire bandwidth (after ~5x zstd/gzip batch compression in host agents): ~116 MB/sec avg; ~580 MB/sec peak.
  - Event rate (at ~750 B avg): ~67B lines/day ~= 770K lines/sec avg; ~3.9M lines/sec peak (range 600K-1.2M avg, 3M-5M peak).
- **Query QPS:** 100-200 QPS steady state; ~1,000 QPS peak during major incidents (90%+ targeting last 1-24h).
- **Storage Across Tiers:**
  - **Streaming ingest buffer (24h outage absorption):** 50 TB/day / 5x compression = 10 TB/day * 3x replication = ~30 TB broker disk.
  - **Hot searchable tier (7 days, full-text inverted index + compressed source ~0.8x raw = 40 TB/day * 2x replication):** ~80 TB/day * 7 = **~560 TB** on NVMe SSDs. (Alternative label-only chunk store like Loki: ~8 TB/day compressed * 2x * 7 = ~112 TB - a ~5x cost savings when full-text indexing is traded for scan-on-query.)
  - **Warm searchable tier (23 days, force-merged read-only, 1 replica, ~25-30 TB/day):** ~575-690 TB on dense HDD/cheaper SSD.
  - **Cold archive (365 days raw compressed at ~7x -> ~7.1 TB/day):** 7.1 TB/day * 365 ~= **~2.6 PB** in object storage (S3/GCS).
- **Hot Cache / Memory Sizing:**
  - Hot search nodes keep inverted-index term dictionaries/FSTs and OS page cache for the last 1-24h (~5-10 TB aggregate RAM across ~150-200 hot nodes with 64 GB RAM and ~4 TB NVMe each).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - Ingest (Host Agent -> Collector): `POST /v1/logs/batch` (gRPC or HTTP/2 with `Content-Encoding: zstd`, sending compressed batches of 500-2,000 enriched log events).
  - Query: `POST /v1/logs/search` (`{start_ts, end_ts, filters: {service, env, level, host, request_id}, query_text, limit, cursor}`) -> `{hits[], next_cursor, histogram_buckets[]}`.
  - Archive Rehydration: `POST /v1/logs/rehydrate` (`{start_ts, end_ts, service, filter}`) -> `{job_id, status}` (loads matching cold partitions into a temporary searchable index).
- **Storage & Index Data Model:**
  - **Hot/Warm Search Store (Elasticsearch/OpenSearch style, or Grafana Loki for cost-optimized label indexing):**
    - Time- and size-rolled indices: `logs-<tier>-<service_group>-<YYYY.MM.DD>-<seq>` rolled over at ~50 GB per shard (or 24h max age) to avoid tiny-shard metadata bloat and huge unmovable shards.
    - Structured fields (`timestamp`, `service`, `env`, `level`, `host`, `request_id`) stored as keyword/doc-values for fast filtering and histogram aggregation; `message` tokenized into an inverted index; arbitrary nested JSON keys flattened into a non-indexed or `flattened` field with a strict cap (e.g., max 500 fields/index) to prevent mapping explosion.
  - **Cold Archive Store (S3/GCS):** Parquet or zstd-compressed NDJSON files partitioned by `s3://logs-archive/region=<r>/dt=<YYYY-MM-DD>/hr=<HH>/service=<s>/part-<n>.parquet` for cheap 1-year retention and pruned rehydration.
  - **Sharding Strategy:** Partition Kafka ingest topics by `(service, hash_salt)` to prevent one noisy service from saturating a single partition; isolate top-talker services (e.g., edge proxy generating 20 TB/day) into dedicated rollover index streams so single-service queries prune by time range + index name before scanning shards.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  50,000 App Hosts / Containers
  +--------------------------------------+
  | App -> stdout -> Local Log Agent     | (Bounded disk ring buffer,
  |        (Fluent Bit / Vector)         |  batch + zstd, drop DEBUG first)
  +------------------+-------------------+
                     |  HTTP/2 / gRPC (116 MB/s avg, 580 MB/s peak)
                     v
  +------------------+-------------------+
  | Stateless Ingest Gateways            | (Auth, per-service rate quotas,
  | (Schema normalize + PII scrub)       |  drop/sample abusive bursts)
  +------------------+-------------------+
                     |
                     v
  +------------------+-------------------+
  | Partitioned Streaming Queue (Kafka)  | (24h buffer, ~30 TB disk)
  +---------+-------------------+--------+
            |                   |
            v                   v
  +-------------------+  +--------------------------+
  | Stream Indexers   |  | Cold Archive Sink        |
  | (Parse, cap fields|  | (Batch -> zstd/Parquet)  |
  |  bulk index)      |  +------------+-------------+
  +---------+---------+               |
            |                         v
            v                  +------+-------------+
  +---------+---------+        | Object Storage     | (1-yr cold, ~2.6 PB)
  | Search Cluster    |        | (Rehydrate on req) |
  | Hot NVMe (7d)     |        +--------------------+
  | -> ILM Rollover ->|
  | Warm HDD (23d)    |
  +---------+---------+
            ^
            |  Query Coordinator (Prune by time + service, scatter-gather)
  +---------+---------+
  | Engineers / UI    |  (100-1,000 QPS, < 2s p95 hot)
  +-------------------+
```

- **Write / Ingestion Path:**
  1. Microservices write JSON/text to stdout or local files; a lightweight host daemon (Fluent Bit / Vector) tails files, attaches host/pod/service/region metadata, compresses batches with zstd, and flushes every 1-2s or 1 MB.
  2. If upstream stalls, the agent spills into a bounded local disk ring buffer (e.g., 2 GB cap); if full, it sheds `DEBUG`/`INFO` logs first, preserves `ERROR` logs, and increments a local drop metric without blocking app writes.
  3. Stateless Ingest Gateways enforce per-service rate quotas and push raw compressed batches into Kafka (decoupling 5x outage bursts from indexers).
  4. Two independent consumer groups read Kafka: the **Archive Sink** writes compressed time+service-partitioned files directly to object storage (guaranteeing 1-year retention even if search falls behind), while **Stream Indexers** validate/flatten dynamic JSON keys and bulk-index into active hot-tier rollover shards.
- **Read / Query Path:**
  1. Query Coordinator parses the time range and `service` filter, prunes indices to only matching time buckets (e.g., last 2 hours in hot tier, skipping 99% of stored data), and scatters sub-queries to target shards.
  2. Each shard executes inverted-index + doc-value filters, returns top-K matching doc IDs sorted by `timestamp DESC` plus per-bucket histogram counts.
  3. Coordinator merges the top-K streams (k-way merge) and fetches full log payloads only for the final paginated page (2-phase query-then-fetch).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Surviving 5x Outage Log Storms Without Taking Down Apps:** Logging peaks precisely during outages. Four layered defenses hold the line: (a) non-blocking host agents with hard CPU/RAM/disk caps and priority shedding (`DEBUG` -> `INFO` -> `WARN` before `ERROR`), (b) per-service token-bucket quotas at ingest gateways so one runaway service cannot starve others, (c) a 24-hour Kafka buffer decoupling ingest from slower indexing, and (d) adaptive dynamic sampling on repetitive identical stack traces.
- **Core Bottleneck 2 - Controlling Storage & Indexing Costs at 50 TB/Day:** Indexing 30 days on hot NVMe with 2x replication costs millions. Dual-writing compressed raw logs straight from Kafka to S3 handles the 1-year archive cheaply (~2.6 PB), while Index Lifecycle Management (ILM) rolls shards at ~50 GB, keeps only 7 days on hot NVMe, force-merges days 8-30 onto 1-replica warm HDD nodes, and deletes after 30 days. Calling out the tradeoff between full-text inverted indexes (fast arbitrary keyword search, high RAM/disk) vs. label-only compressed chunk stores like Loki (5x cheaper, slower unscoped regex scans) is a strong senior signal.
- **Core Bottleneck 3 - Mapping Explosion & Hot Service Skew:** Unbounded dynamic JSON keys (`{"user_98123": ...}`) blow up cluster schema metadata. Enforcing strict field-count caps per index and storing unknown keys in a flattened/non-indexed JSON column stops cluster-state stalls. Isolating top-talker services (e.g., edge proxy producing 40% of volume) onto dedicated index streams with salted partitions prevents one service from starving queries for all other services.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Building a custom inverted-index storage engine (Lucene segment merging, skip lists, FST internals) from scratch instead of treating the search engine as a managed tier with rollover/sharding rules.
  - Complex ML anomaly detection, SIEM security rule correlation, or cross-region multi-cluster search federation.
  - Full-blown PII redaction NLP pipelines (mentioning regex scrubbing at the ingest parser is plenty).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Protects application hosts first (bounded async host agent, never blocks stdout) and decouples 5x incident bursts from indexers via a durable partitioned streaming buffer + per-service quotas/priority shedding.
  - Designs a concrete hot/warm/cold storage lifecycle (ILM size/time rollover + direct Kafka-to-object-storage archive) backed by storage math showing why 30d/1yr on one hot tier is unaffordable.
  - Explains time- and service-based index pruning plus two-phase scatter-gather pagination so queries over the last 24h stay under 2s p95.
  - Handles real operational failure modes: dynamic JSON mapping explosion and top-talker hot-shard skew.
- **Lean No Hire signals:**
  - Has microservices synchronously POST logs over HTTP directly to the search cluster or a relational database.
  - Stores 30 days (or 1 year) of 50 TB/day uncompressed on a single homogeneous database/index tier with no rollover, compression, or tiering math.
  - Has no backpressure, quota, or shedding mechanism for a 5x-10x error storm during an outage.
  - Ignores sharding by time (causing every query to scan all 30 days) or forgets how cold-archive rehydration works.
