# 17 - Metrics Monitoring and Alerting - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/17 - Metrics Monitoring and Alerting.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - High-throughput ingestion of tagged numerical time-series metrics (`metric_name`, labels, timestamp, value) from hosts, services, and short-lived jobs.
  - Time-series storage with compression, tiered downsampling/retention up to 1 year, and fast range/aggregation queries (`sum`, `avg`, `p99`, `rate`).
  - Continuous alert-rule evaluation with pending/firing/resolved state transitions, hysteresis, deduplication, grouping, inhibition, and silencing.
  - High-cardinality label protection and failure isolation so monitoring stays up during production outages.
- **Out of scope:**
  - Free-text log aggregation/indexing (ELK/Splunk) and distributed request tracing (Jaeger/OpenTelemetry spans).
  - Real-time anomaly-detection ML pipelines, dashboard drag-and-drop frontend builders, and on-call shift-schedule management (assume PagerDuty/Slack webhook delivery targets).
  - Billing/metering portals and cross-cloud multi-region query federation.

## Opening Prompt (Given Upfront)

Design an infrastructure and application metrics monitoring, dashboard querying, and alerting platform that ingests tagged numerical metrics from fleets of services and notifies engineers when production issues occur.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Pull vs. push collection:** Monitored workloads include both long-lived services/hosts and short-lived batch or serverless jobs, so metrics from both must be captured reliably without losing short-lived job data. Do not dictate pull scraping vs. push agents vs. hybrid; bounce the collection model choice back to the candidate.
  - **Metric types & label cardinality:** Support counters, gauges, and histograms (bucketed distributions for percentiles like p95/p99) with arbitrary key-value labels (e.g., `service`, `env`, `az`, `status_code`). Label cardinality must be bounded and protected against accidental explosions (such as putting `user_id` or `request_id` in a label).
  - **Retention tiers & query ranges:** Retain 1 year of history with tiered resolution: raw high-resolution samples (10-15s intervals) for recent hot queries (7-14 days), downsampled medium-resolution rollups (e.g., 1m-5m) for warm history (30-90 days), and coarse rollups (e.g., 1h) for cold 1-year history.
  - **Alert evaluation speed & storm prevention:** Alert rules should evaluate continuously (every 15-60 seconds) and notify on-call targets within ~1 minute of a sustained threshold breach. Must prevent alert storms via `for`-duration hysteresis (`pending -> firing -> resolved`), alert grouping, deduplication, inhibition (suppressing downstream symptoms when a root outage fires), and silences.
  - **Logs & traces scope:** Strictly numerical time-series metrics, dashboard queries, and alerting. Log aggregation and distributed tracing are out of scope.
- **Scale, Traffic & Payload Numbers**
  - **Active series & ingest rate:** 10M active time series sampled every 10 seconds -> 1M data points/sec sustained baseline (~86.4B samples/day), bursting up to 5M data points/sec peak during production outages or high-frequency bursts.
  - **Storage math (raw vs. compressed):** Raw sample is ~16-24 bytes (`timestamp` 8 B + `float64 value` 8 B + metadata overhead -> ~1.4-2.1 TB/day raw, ~505-756 TB/year raw). With time-series compression (~2 bytes/sample -> ~173 GB/day raw-tier compressed) plus tiered downsampling (14d raw -> 90d 1m rollups -> 1y 1h rollups), 1-year storage shrinks to ~15-20 TB compressed before replication.
  - **Query traffic:** ~2K average (~5K peak) dashboard and alert-evaluator queries/sec (heavily skewed toward the last 1h-24h window, with occasional 30-day to 1-year capacity queries).
  - **Alert rules:** ~100K active alert rules evaluated every 15-60 seconds across thousands of internal service teams.
- **Non-Functional SLOs & Consistency**
  - **Query latency:** <1-2s p95 for live dashboards (last 1h-24h); <5s p95 for multi-month rollups.
  - **Availability & fate isolation:** Monitoring and alerting must remain available even when the production services or primary production cluster/AZ it monitors are failing (strict infrastructure/failure-domain isolation).
  - **Ingest freshness:** Ingested samples should become queryable within ~5-15 seconds.
  - **Consistency:** Eventual consistency across replicas is acceptable for dashboard reads; individual series samples are immutable append-only writes ordered by timestamp.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Deployed per cloud region in an isolated monitoring account/VPC (so regional production outages do not share fate with monitoring), with optional global alert routing.
  - **Clients:** Host/sidecar metric agents or scrape endpoints, engineering dashboards, and outbound webhook integrations (PagerDuty, Slack, email).
  - **Out of scope:** User SSO/RBAC management, incident-response ticketing UI, synthetic browser monitoring, and raw trace/log correlation storage.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Pull-based scraping vs. push-based ingestion vs. hybrid (pull + push gateway for batch jobs):** Ask how each handles service discovery, firewall/VPC topology, short-lived jobs, and backpressure during outages.
- **Purpose-built TSDB (inverted label index + time-partitioned compressed blocks + object storage) vs. general-purpose SQL/NoSQL store:** Ask why general-purpose databases struggle at 5M points/sec and how time-series compression shrinks storage ~10x.
- **Ingest buffering via durable streaming queue (e.g., Kafka) vs. direct stateless ingest -> sharded TSDB ingesters:** Ask how each handles sudden regional metric spikes or TSDB ingester restarts without dropping points.
- **Query-time downsampling vs. asynchronous background compaction/rollup jobs:** Ask how each affects <5s p95 latency on a 1-year dashboard query.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - TSDB Storage & Compression:** "At 5M samples/sec, raw storage would hit hundreds of terabytes a year and random disk writes would crush a B-tree. Walk through how your storage engine maps label queries like `{service='checkout', status='5xx'}` to series IDs (inverted index), buffers recent points in memory, and compresses timestamps and floats on disk (e.g., delta-of-delta + XOR / Gorilla)."
- **Probe 2 - Ingestion Scaling & Fate Isolation (Wrench: Production AZ Outage + Retry Storm):** "A major production AZ fails, causing thousands of surviving hosts to emit 5x normal error-metric series and engineers to open hundreds of dashboards at once. How do you buffer ingest bursts, shard active time series across ingesters, and ensure the monitoring system itself does not go down with the failed production infrastructure?"
- **Probe 3 - High-Cardinality Explosions (Wrench: Rogue `user_id` Label):** "A developer accidentally deploys code that attaches `user_id` as a metric label on a 50K QPS endpoint, spawning 20M brand-new time series in 10 minutes. What breaks inside the TSDB (inverted index RAM, head-block memory, compaction)? How do you detect, isolate, and drop/throttle that tenant's rogue series before it OOMs the cluster for everyone else?"
- **Probe 4 - Downsampling & Alert Engine (Wrench: Flapping Metric + Cascading Failure):** "Explain (a) why downsampling histograms or computing `p99` over 1 year cannot simply average precomputed p99 values, and (b) how your alert engine handles a metric oscillating around a threshold (`pending -> firing -> resolved`) and prevents 500 downstream microservice alerts from paging on-call when a core database goes down."

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Calculate the storage and write IOPS if you insert 1M-5M rows/sec into a standard relational table indexed by `(metric_name, labels, timestamp)` for 1 year."
- **Level 2 (Constraint/Property):** "Timestamps for a given series arrive at regular intervals (e.g., every 10s), consecutive float values change slowly, and queries almost always filter by a few labels over a contiguous time range."
- **Level 3 (Conceptual Pivot):** "Separate the hot write/ingest path (inverted label index + in-memory head chunks + WAL, sharded by series hash) from immutable compressed time-window blocks archived to object storage with background downsampling, and add per-tenant series-cardinality limits at ingest."
- **Level 4 (Direct Rescue):** "Buffer metrics through an ingest gateway (enforcing per-tenant active-series quotas and label drop rules) into series-sharded TSDB ingesters using an inverted label index + WAL + Gorilla-compressed 2-hour blocks flushed to object storage; run async compaction/downsampling (raw -> 5m -> 1h rollups); evaluate alert rules via a dedicated isolated evaluator feeding an alert router with `for` hysteresis, grouping, inhibition, and deduplication."

## Optimal Clarifying Questions (Candidate Checklist)

- **Collection topology (long-lived vs. short-lived jobs):** Are we collecting only from long-lived hosts/services, or also short-lived batch/serverless jobs? Default assumption: both, requiring either hybrid pull scraping + push gateway or push agents.
- **Metric types and cardinality expectations:** Do we need counters, gauges, and bucketed histograms with arbitrary key-value labels, and must we protect against accidental high-cardinality label explosions (e.g., `user_id`)? Default assumption: yes to all three types plus strict per-tenant series-cardinality protection.
- **Scale, retention tiers, and query SLOs:** How many active series, samples/sec (avg vs. peak), retention duration, and dashboard p95 latency? Default assumption: 10M active series, 1M samples/s avg (5M peak), 1-year tiered retention (14d raw, 90d 1m, 1y 1h), <1-2s p95 live / <5s p95 long-range.
- **Alerting requirements and storm control:** How fast must alerts fire, and do we need hysteresis, grouping, inhibition, and silences? Default assumption: evaluate every 15-60s, notify within ~1 min of sustained breach, with full alert-storm suppression.
- **Failure isolation and out-of-scope boundaries:** Confirm logs/traces are out of scope and that the monitoring stack must stay up when the production cluster/AZ it monitors fails.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Metric sample writes: 10M active series / 10s interval = 1M samples/s avg (~86.4B samples/day), bursting 5x to 5M samples/s peak (batched into ~10K-50K ingest RPCs/s).
  - Dashboard & alert queries: ~2K queries/s avg, ~5K queries/s peak (100K alert rules evaluated every 30s = ~3,333 rule queries/s, batched/deduped by metric).
- **Bandwidth:**
  - Binary protobuf/Snappy wire ingest (~24 B/sample raw, ~8-10 B/sample batched/compressed): ~24 MB/s raw (~10 MB/s compressed) avg; ~120 MB/s raw (~50 MB/s compressed) peak.
  - Internal replicated ingest (N = 3): ~72 MB/s raw avg (~360 MB/s peak).
- **Storage over 1-Year Tiered Retention:**
  - Uncompressed baseline: 86.4B samples/day * 16-24 B = ~1.4-2.1 TB/day (~505-756 TB/year raw).
  - Gorilla compressed (~2 B/sample): `86.4B * 2 B = ~173 GB/day` raw-resolution compressed.
  - Tiered 1-year storage in object storage (single durable copy):
    - Hot raw tier (10s resolution, 14 days): `14 * 173 GB = ~2.42 TB`.
    - Warm 1m rollup tier (storing min/max/sum/count = 4 values/min vs 6 raw/min -> ~115 GB/day * 90 days): ~10.4 TB.
    - Cold 1h rollup tier (4 values/hr vs 360 raw/hr -> ~1.92 GB/day * 365 days): ~0.7 TB.
    - Total 1-year compressed footprint: ~13.5 TB (+ inverted label indexes & block metadata -> ~20 TB in object storage).
- **Hot Cache & Memory Estimate (TSDB Ingesters):**
  - In-memory 2-hour head chunks: 10M series * 720 samples * 2 B = ~14.4 GB compressed samples.
  - In-memory inverted label index + series metadata (~2 KB/series): 10M * 2 KB = ~20 GB.
  - Total active hot memory: ~35-40 GB logical (~105-120 GB at 3x replication) across ~25-30 ingester nodes (64 GB RAM/node gives ample headroom for 5x outage bursts).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - `POST /v1/write` (Snappy-compressed Prometheus Remote Write / protobuf batch: `tenant_id, series[{labels{}, samples[(ts_ms, float64)]}]`)
  - `GET /v1/query_range?query=<expr>&start=<ts>&end=<ts>&step=<s>` -> `{series: [{labels, values[]}]}`
  - `POST /v1/alerts/rules` (`tenant_id, expr, for_duration_s, severity, routing_labels`)
- **Storage Choices & Rationale:**
  - **Purpose-Built Distributed TSDB (Prometheus/Mimir/Thanos-style) + Object Storage (S3):** General SQL/B-tree databases melt under 5M random timestamp inserts/s and cannot compress float/timestamp streams 10x. A TSDB appends to an in-memory head block + WAL and flushes immutable 2-hour compressed blocks to cheap, durable S3.
- **Data Model, Indexing & Sharding:**
  - **Series identity:** `series_id = hash(tenant_id, metric_name, sorted(label_k=label_v))`.
  - **Sharding key:** `hash(tenant_id, series_id)` on a consistent hash ring across TSDB ingesters (N = 3 replicas across 3 AZs), ensuring all samples for one series land on the same 3 ingesters for sequential chunk compression.
  - **Inverted label index (per 2-hour block):** Maps `(label_name, label_value) -> sorted posting list of series_ids` (e.g., `service="checkout" -> [102, 415, ...]`). Query `{service="checkout", status="5xx"}` intersects posting lists in milliseconds, then fetches only the matching time-range chunks.
  - **Time-series compression (Gorilla):** Delta-of-delta encoding on regular 10s timestamps (typically 1 bit/sample) + XOR encoding on slowly changing `float64` values -> ~1.5-2 bytes/sample total.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Prod Hosts/Services] (Pull Scrapers)  +  [Batch/Serverless] (Push Agents)
                             |
                             v (Isolated Monitoring Account / VPC)
                 +-------------------------+
                 | Ingest Gateway /        | <-- Per-Tenant Active-Series Quota
                 | Cardinality Guard       |     & Label Drop Rules
                 +-------------------------+
                             | hash(tenant, series_id), N=3
                             v
                 +-------------------------+       flush 2h blocks
                 | Sharded TSDB Ingesters  | ----------------------+
                 | (WAL + Head + Inv Index)|                       v
                 +-------------------------+             +-------------------+
                        ^                                | Object Storage    |
                        | hot last 2h                    | (2h Raw -> 1m ->  |
                 +-------------------------+             |  1h Blocks)       |
                 | Query Frontend & Engine | <---------- +-------------------+
                 | (Split, Cache, Merge)   |    warm/cold          ^
                 +-------------------------+    via Store GW       | async compaction
                    ^                  ^                     +--------------+
                    |                  |                     | Compactor &  |
           +------------+      +---------------+             | Downsampler  |
           | Dashboards |      | Alert Rule    |             +--------------+
           +------------+      | Evaluator     |
                               +---------------+
                                       | pending -> firing -> resolved
                                       v
                               +---------------+
                               | Alert Router  | -> PagerDuty / Slack / Email
                               | (Group/Inhib) |
                               +---------------+
```

- **Write / Ingest Path:**
  1. Regional pull scrapers (via service discovery) collect from long-lived services; batch/serverless jobs push via a push gateway/agent. All telemetry enters an **isolated monitoring VPC/account** so production AZ outages do not kill monitoring.
  2. Ingest Gateway authenticates `tenant_id`, checks per-tenant active-series and sample-rate quotas, drops disallowed high-cardinality labels, and routes each sample by `hash(tenant_id, series_id)` to N = 3 ingesters (write quorum W = 2).
  3. Each ingester appends to its local WAL, updates its in-memory inverted index (if new series) and Gorilla-compressed head chunk, and flushes immutable 2-hour blocks to object storage.
- **Read / Query Path:**
  1. Query Frontend splits long queries into aligned time slices, checks a query-result cache, and fans out sub-queries to the Query Engine.
  2. Query Engine fetches the last ~2 hours from TSDB ingesters (R = 2) and older blocks from Store Gateways (which cache S3 block indexes in memory/NVMe), selects the appropriate resolution tier (raw vs. 1m vs. 1h), merges/deduplicates series, and runs PromQL-style aggregations (`rate`, `sum`, `histogram_quantile`).
- **Alert Path:**
  1. Isolated Alert Evaluators run rules every 15-60s against the Query Engine, tracking `pending -> firing -> resolved` state in a replicated state store (`for: 5m` suppresses brief flaps).
  2. Firing alerts flow to the Alert Router, which deduplicates across HA evaluators, groups related alerts into one page, applies silences, and suppresses downstream symptom alerts via inhibition rules (e.g., if `CoreDBDown` fires, inhibit `Checkout5xx`).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - High-Cardinality Explosion (`user_id` Label):** A rogue `user_id` label spawns 20M new series, bloating the inverted index and head-block RAM until ingesters OOM. Defend in depth: (a) enforce strict **per-tenant active-series quotas** and ingest rate limits at the Ingest Gateway (rejecting or dropping excess new series with a loud cardinality alert to that tenant while preserving existing series), (b) support emergency dynamic relabel/drop rules at the gateway without waiting for a service rollback, and (c) isolate large tenants into dedicated ingester rings (shuffle sharding) so one tenant can never OOM the whole fleet.
- **Core Bottleneck 2 - Downsampling Histograms & Alert Storms:** Never average precomputed `p99` values across time windows (mathematically invalid). Instead, store cumulative histogram bucket counts (or DDSketch/TDigest mergeable sketches) and downsample by summing/taking deltas of the raw bucket counters, computing `histogram_quantile(0.99, ...)` at query time. Prevent alert storms via `for`-duration hysteresis, alert grouping by `(service, cluster)`, inhibition rules linking root-cause alerts to downstream symptoms, and HA Alert Router gossip deduplication.
- **Core Bottleneck 3 - Fate Isolation During Production Outages:** Run the entire monitoring pipeline in a separate cloud account/VPC across 3 AZs with independent DNS, auth, and storage. Use shuffle sharding so an outage-induced 5x error-metric spike from one service only touches a subset of ingesters.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design full-text log inverted engines (Lucene/ELK), OpenTelemetry trace sampling/span storage, ML anomaly detection pipelines, PromQL parser/AST compilers, or multi-cloud global query federation.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Justifies a purpose-built TSDB (inverted label index + WAL + Gorilla compression -> ~2 B/sample + immutable 2-hour object-storage blocks) and quantifies tiered 1-year downsampling math cleanly.
  - Solves the high-cardinality `user_id` bomb with per-tenant active-series quotas, shuffle sharding, and gateway label drop rules.
  - Explicitly addresses fate isolation (separate monitoring account/VPC), why `avg(p99)` is wrong when downsampling histograms, and alert-storm suppression (`for` hysteresis, grouping, inhibition, silences).
- **Lean No Hire Signals:**
  - Stores 5M samples/s in a general-purpose SQL/NoSQL table without time-series compression or inverted label indexing.
  - Averages precomputed percentiles during downsampling or ignores how a rogue label OOMs the index for every tenant.
  - Runs the monitoring cluster inside the exact same production cluster it monitors, or sends a raw PagerDuty page on every single threshold crossing without hysteresis or grouping.
