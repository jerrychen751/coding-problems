# 36 - Distributed Tracing System - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Cross-service trace context propagation, span ingestion pipeline, intelligent trace sampling (retaining 100% of error and high-latency traces while keeping storage bounded), trace DAG reconstruction by `trace_id`, and basic search by service/operation/status/latency.
- **Out of scope:** Full-text log aggregation, numeric time-series metrics alerting, automated root-cause ML anomaly detection, and browser/mobile RUM SDK internals.

## Opening Prompt (Given Upfront)

Design a distributed tracing system that captures cross-service request spans across a microservices fleet, reconstructs end-to-end call graphs, and lets engineers inspect slow or failing requests without storing every request.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Each incoming user request receives a unique `trace_id`; every microservice hop emits one or more spans (`span_id`, `parent_span_id`, `trace_id`, `service`, `operation`, start timestamp, duration, status code, and small key-value tags/events).
  - Trace context must propagate across synchronous RPC/HTTP calls and asynchronous message-queue boundaries so disconnected hops stitch into one parent-child DAG.
  - Sampling requirement: keep 100% of traces containing an error or exceeding a latency threshold (e.g., total trace duration > 2 seconds or service p99 breach), plus a small baseline sample (~1%) of healthy traces for normal latency baselines. During a wide outage where error rates surge sharply (e.g., 25% of traffic failing), the platform may rate-limit error-trace retention per `(service, error_type)` to protect stability while keeping representative samples of every failure mode.
  - Core queries: look up a full trace DAG by `trace_id`, and search recent traces filtered by `service`, `operation`, `status = error`, `min_duration`, and time range (returning matching trace summaries).
  - Tracing instrumentation must never fail, block, or noticeably slow down production requests even if the tracing backend is down or overloaded.
- **Scale, Traffic & Payload Numbers**
  - Fleet size: ~2,000 microservices emitting spans across tens of thousands of hosts/containers.
  - Raw ingest rate: 10,000,000 spans/sec raw across the fleet (~1 KB average serialized span -> ~10 GB/sec raw uncompressed ingest before compression/sampling).
  - Trace shape: average trace has ~25 spans (typical range 10-50 spans, long tail up to 5,000 spans for deep fan-out requests) -> ~400,000 raw traces/sec; 99% of traces finish within 10 seconds, while async/batch traces can span up to 60 seconds.
  - Retained volume: 1-5% of spans retained after sampling (plan for ~2% avg, 5% upper bound) -> ~200,000 spans/sec avg and up to 500,000 spans/sec peak persisted (~200-500 MB/sec raw, ~17.3-43.2 TB/day uncompressed, ~4.3-10.8 TB/day compressed at ~4x; ~8,000-20,000 retained traces/sec).
  - Retention & query rate: retain sampled traces for 14 days; ~100-500 trace queries/sec steady state (spiking to ~2,000 QPS during incidents).
- **Non-Functional SLOs & Consistency**
  - Lookup latency: < 2 seconds p99 to fetch and reconstruct a complete trace by `trace_id`; < 5 seconds p95 for filtered trace search queries.
  - Ingest-to-searchable lag: < 30-60 seconds p99 (allowing time for a trace to finish and pass through sampling decisions).
  - Instrumentation overhead: < 1 ms added latency and < 2% CPU overhead on application services (non-blocking local export with bounded memory drop under pressure).
  - Consistency & availability: eventual consistency for search indexes; missing an occasional healthy span under extreme load is tolerable, but error/slow trace capture should be best-effort high reliability (99.9% ingest availability).
- **Geography, Clients & Out-of-Scope Components**
  - Regional deployment per cloud region (cross-region request traces are correlated by shared `trace_id`, though cross-region trace merging is optional/bonus).
  - Out of scope: application log search, metric alerting rules, billing/chargeback per team, and service-mesh proxy internals.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Sampling strategy (head-based sampling at ingress vs. tail-based sampling after trace completion vs. hybrid sampling):** If asked where to decide whether to keep a trace, reflect back: "Can you guarantee capturing 100% of error and slow traces with head-based sampling alone? What operational cost does tail-based sampling introduce?"
- **Span grouping mechanism for tail sampling (stateful `trace_id`-routed collector ring vs. partitioned streaming queue + stream-processing window):** Ask how their choice ensures all spans of the same `trace_id` land on the same node when collectors scale up or crash.
- **Trace storage backend (wide-column KV store keyed by `trace_id` + secondary search index vs. columnar OLAP database like ClickHouse vs. search engine like Elasticsearch):** Ask how each handles 500K spans/sec writes, < 2s `trace_id` point reads, and multi-attribute latency searches.
- **Host collection topology (in-process SDK direct export vs. per-host daemon/sidecar agent batching spans):** Ask how each affects application tail latency, network connection counts, and crash isolation.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Routing all spans of a trace for tail-based sampling (Key Challenge: head-based vs. tail-based sampling):**
  - Probe: "Spans from one request arrive from 25 different microservices over 8 seconds. How do you ensure all 25 spans reach the same sampling evaluator at 10M spans/sec, and how much RAM does that evaluator tier need?"
  - Signal: Uses a two-tier collector architecture (stateless receiver tier hashing `trace_id` -> stateful tail-sampling tier via consistent hashing or `trace_id`-keyed stream partitions), sizes buffer memory (`10 GB/sec * ~15-30s wait window` -> ~150-300 GB RAM across the collector fleet), and flushes decisions on root-span completion or timeout.
- **Context propagation across async queues and clock skew (Key Challenge: context propagation):**
  - Probe: "Service A publishes an event to a message queue and Service B consumes it 2 seconds later on a machine whose wall clock is 150 ms behind Service A. How do you preserve the trace DAG and render an accurate timeline without negative durations?"
  - Signal: Injects standard trace context headers (`traceparent`: `trace_id`, `parent_span_id`, sampling flags) into message metadata; preserves parent-child causal links via `parent_span_id` (or span links for batch consumers) and detects/adjusts child-before-parent timestamp skew at query/rendering time while keeping raw timestamps.
- **Mega-traces and collector OOM during an outage (Wrench):**
  - Probe: "A retry bug causes one broken batch job to emit 500,000 spans sharing the same `trace_id` in 10 seconds, while an incident drives error rate from 0.1% to 25% across the whole company. What breaks in your tail-sampling and storage tiers?"
  - Signal: Caps max spans buffered per `trace_id` (truncating/spilling oversized traces), enforces adaptive rate-limited error sampling (e.g., max N error traces/sec per `(service, error_type)` so a 25% outage does not 25x storage writes and OOM collectors), and sheds excess spans gracefully.
- **Storage indexing for both `trace_id` lookup and multi-filter search (Key Challenge: storage indexing):**
  - Probe: "Engineers first search `service=checkout AND status=error AND duration>2s` over the last hour, then click one result to load all 40 spans of that trace. How do you lay out tables/indexes so both queries stay fast at 500K spans/sec writes?"
  - Signal: Separates trace-summary / search index (time-partitioned, indexed on `(service, operation, status, duration)` pointing to `trace_id`) from span payload storage clustered by `(time_bucket, trace_id)` so `trace_id` fetches are a single sequential partition read.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "If Service A starts a request and decides at the edge to drop the trace, what happens when Service D fails with an unhandled exception 4 hops downstream?"
- **Level 2 (Constraint/Property):** "You cannot know whether a trace failed or ran slowly until its spans finish, yet storing 10M spans/sec raw for 14 days costs petabytes. What needs to happen between span receipt and permanent storage?"
- **Level 3 (Conceptual Pivot):** "Route every span with the same `trace_id` to the same stateful buffering node for a short decision window (10-30 seconds) so it can inspect the whole trace before deciding whether to persist or drop it."
- **Level 4 (Direct Rescue):** "Propagate `trace_id` and `parent_span_id` in RPC/queue headers; collect spans via host sidecars into a stateless gateway that hashes `trace_id` to a stateful tail-sampling collector tier (buffering ~15-30s of spans in memory across the cluster). Persist 100% of error/slow traces (rate-capped during outages) plus 1% baseline traces into time-partitioned storage clustered by `trace_id` alongside a lightweight trace-summary search index."

## Optimal Clarifying Questions (Candidate Checklist)

- **Sampling policy (head vs. tail):** "Do we need to retain 100% of error and slow traces while dropping ~95-99% of healthy traffic, or is random head-based sampling at ingress acceptable?" (Default to propose: keep 100% of errors and slow traces + 1% healthy baseline, with adaptive caps during wide outages.)
- **Scale & trace shape:** "What is the raw span rate, average spans per trace, trace completion duration, and retention window?" (Default to propose: 10M spans/sec raw at ~1 KB/span, ~25 spans/trace avg, 99% finish within 10s, 1-5% retained for 14 days.)
- **Propagation boundaries:** "Does trace context need to span both synchronous HTTP/RPC calls and asynchronous message queues?" (Default to propose: yes, propagate trace context across both sync RPCs and async queues.)
- **Query patterns & SLOs:** "Are engineers mainly fetching a trace DAG by `trace_id` and searching by `(service, operation, status, min_duration, time_range)`?" (Default to propose: yes, < 2s p99 by `trace_id`, < 5s p95 for filtered search, < 30-60s ingest freshness.)
- **Production isolation:** "What latency/CPU budget does the tracing SDK have on application services?" (Default to propose: < 1 ms added latency, < 2% CPU, non-blocking drop under backpressure.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Ingest & Retained Throughput:**
  - Raw span ingest: 10,000,000 spans/sec * 1 KB = **10 GB/sec raw** (~2.5 GB/sec on the wire after ~4x zstd/LZ4 compression in host agents).
  - Raw trace rate (at ~25 spans/trace avg): 10M / 25 = 400,000 traces/sec.
  - Retained spans (2% avg, 5% upper bound):
    - Avg (2%): 200,000 spans/sec = 200 MB/sec raw -> 17.3 TB/day raw, **~4.3 TB/day compressed** (at ~4x).
    - Upper bound (5%): 500,000 spans/sec = 500 MB/sec raw -> 43.2 TB/day raw, **~10.8 TB/day compressed**.
  - Retained trace summaries (~25 spans/trace): 8,000 traces/sec avg (20,000 peak) * ~200 B/summary = 1.6-4 MB/sec (~140-350 GB/day raw).
- **Storage Over 14-Day Retention:**
  - Span store (compressed, 2x replication): 4.3 TB/day * 14 * 2 ~= **120 TB** avg (up to ~302 TB at 5% retention).
  - Trace-summary search index (14 days, 2x replication): ~350 GB/day * 14 * 2 ~= **~10 TB** (small enough to stay on fast NVMe SSDs).
- **Tail-Sampling Collector Memory Sizing (Critical Bottleneck):**
  - Must buffer 100% of raw spans across the trace-completion window (e.g., 15 seconds so 99% of traces finish):
  - 10 GB/sec * 15s = **150 GB raw spans** (~250-300 GB RAM with map/index overhead; ~500-600 GB RAM for a 30s window) -> e.g., 25-40 stateful tail-sampling collector nodes with 32-64 GB RAM each.
- **Query Bandwidth:**
  - 500 QPS steady / 2,000 QPS peak * ~50 KB avg trace fetched (50 spans * 1 KB) = 25 MB/sec avg / 100 MB/sec peak (tiny compared to 10 GB/sec raw ingest).

### Core API & Data Model (Entities, Keys & Sharding)

- **Context Propagation & Ingest API:**
  - W3C Trace Context wire header propagated in every RPC header and queue message metadata: `traceparent: 00-<128-bit trace_id>-<64-bit parent_span_id>-<flags>`.
  - Span Export (SDK -> Host Agent -> Collector, OTLP over gRPC/Protobuf, compressed batches): `ExportSpans(Resource{service, host, region}, Span[]{trace_id, span_id, parent_span_id, op, start_ns, duration_ns, status, tags, links[]})`.
  - Query API:
    - `GET /v1/traces/{trace_id}` -> `{trace_id, spans[], root_span_id, clock_skew_adjusted_timeline}`
    - `POST /v1/traces/search` (`{service, operation?, status?, min_duration_ms?, start_ts, end_ts, limit}`) -> `{trace_summaries[]}`
- **Storage Engine & Data Model (Two Complementary Tables):**
  - **Span Payload Store (Wide-Column / Columnar Store like ClickHouse or Cassandra, or Tempo-style S3 Parquet blocks + memcached):**
    - Partitioned by time bucket (hourly/daily) for instant 14-day TTL drops without tombstones.
    - Clustered / sorted by `(trace_id, start_ns)` so `GET /v1/traces/{trace_id}` fetches all 10-5,000 spans of a trace in a single sequential partition read (< 2s p99).
  - **Trace-Summary Search Index (ClickHouse materialized table or Elasticsearch/OpenSearch, 14-day retention):**
    - One compact row per retained trace (or per `(trace_id, service)`): `(time_bucket, service, operation, status, duration_ms, start_ts, trace_id, root_error_msg)`.
    - Primary/sort key `(service, time_bucket, status, duration_ms)` so filtered incident queries (`service=checkout AND status=error AND duration>2s`) scan only matching index ranges and return `trace_id` pointers.
  - **Sharding Key:** Hash-partition tail-sampling collectors strictly by `trace_id` (consistent hashing ring or `trace_id`-keyed Kafka partitions) so every span belonging to a request lands on the exact same evaluator node.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  2,000 Microservices (Propagate W3C traceparent over RPC & Queues)
  +--------------------------------------+
  | App SDK (Non-blocking ring buffer)   |
  |   -> Local Host Agent (Batch + zstd) |
  +------------------+-------------------+
                     |  OTLP gRPC (2.5 GB/s compressed)
                     v
  +------------------+-------------------+
  | Stateless Collector Gateway Tier     | (Consistent-hash route by trace_id)
  +------------------+-------------------+
                     |  All spans for trace_id T -> same Stateful Collector
                     v
  +------------------+-------------------+
  | Stateful Tail-Sampling Collectors    | (In-memory 15-30s trace buffer:
  | (~30 nodes, ~300-600 GB total RAM)   |  keep 100% errors/slow [capped] + 1% OK;
  +------------------+-------------------+  drop ~95-98% right here)
                     |  200K-500K retained spans/sec -> Kafka (durability)
                     v
  +------------------+-------------------+
  | Storage Writers (Batch Bulk Insert)  |
  +---------+-------------------+--------+
            |                   |
            v                   v
  +-------------------+  +-------------------+
  | Span Payload Store|  | Trace Summary     |
  | (Clustered by     |  | Search Index      |
  |  time, trace_id)  |  | (service, op,     |
  +---------+---------+  |  status, duration)|
            ^            +---------+---------+
            |                      ^
            +----------+-----------+
                       |
  +--------------------+-----------------+
  | Query Service (DAG Builder +         |
  | Clock-Skew Adjuster, < 2s p99)       |
  +--------------------------------------+
```

- **Write & Tail-Sampling Path:**
  1. Edge gateway generates a 128-bit `trace_id` and injects `traceparent` into outbound RPC headers and async queue envelopes. Each downstream service starts a child span referencing `parent_span_id` and pushes finished spans asynchronously into an in-process bounded ring buffer (dropping spans if full so app latency stays < 1 ms).
  2. Local host agents batch, compress (zstd), and forward spans to the Stateless Collector Gateway Tier.
  3. Gateways hash `trace_id` across a consistent-hash ring (or produce to `trace_id`-keyed Kafka partitions) so all 25 spans of `trace_id = T` converge on one Stateful Tail-Sampling Collector.
  4. The collector buffers spans in RAM keyed by `trace_id` until either the trace's decision window expires (e.g., 15s since first span) or an early keep-trigger fires (e.g., an error span arrives). It evaluates sampling rules: keep if `has_error` (subject to per-`(service, error_type)` outage rate cap), `total_duration > threshold`, or `hash(trace_id) % 100 == 0` (1% deterministic baseline).
  5. Kept traces are emitted to a durable queue and batch-written to both the Span Store (clustered by `trace_id`) and the compact Trace Summary Index; ~95-98% of spans are discarded in memory without ever touching permanent storage.
- **Read & DAG Reconstruction Path:**
  1. Filtered search (`service=checkout AND status=error AND duration>2s`) queries only the small Trace Summary Index to return matching `trace_id` summaries in < 5s p95.
  2. Clicking a trace invokes `GET /v1/traces/{trace_id}`, which reads all spans for `trace_id` in one clustered partition read, links `parent_span_id -> span_id` into a DAG, and applies clock-skew adjustment (shifting child intervals if `child.start_ns < parent.start_ns` while preserving raw timestamps for inspection).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Two-Tier Routing & Memory Protection for Tail-Based Sampling:** Head-based sampling drops 99% of traces at ingress before knowing whether a downstream service will throw an error. Tail-based sampling solves this but requires assembling all spans of `trace_id` in RAM across a 15-30s wait window (~300-600 GB fleet-wide). Two-tier `trace_id` consistent hashing guarantees span co-location; to survive node scale-ups without splitting in-flight traces, use virtual nodes + short graceful drain windows (or a `trace_id`-partitioned Kafka topic feeding stateful stream processors).
- **Core Bottleneck 2 - Surviving Mega-Traces & 25% Outage Error Storms:** Two failure modes can OOM tail-samplers and melt storage: (a) a broken retry loop emitting 500,000 spans under one `trace_id` -> enforce a hard per-trace span cap (e.g., 5,000 spans max, truncating/flushing overflow immediately), and (b) a company-wide outage spiking error rate from 0.1% to 25% -> apply adaptive token-bucket rate caps per `(service, operation, error_type)` so storage writes stay within provisioned headroom while engineers still see plenty of examples of every failure.
- **Core Bottleneck 3 - Async Queue Propagation & Cross-Host Clock Skew:** Wall clocks differ by tens to hundreds of milliseconds across hosts, making naive timestamp-based parent inference impossible. Propagating explicit `parent_span_id` (and using OpenTelemetry Span Links for fan-in batch queue consumers) preserves exact causal edges independent of clock drift; the Query Service detects child-before-parent anomalies and adjusts display offsets without mutating stored raw timestamps.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Cross-region distributed trace stitching across continents (stick to regional collectors + optional federated lookup by `trace_id` on demand).
  - Automated ML root-cause analysis, critical-path service dependency graph mining, or continuous CPU profiling correlation.
  - Full zero-loss exactly-once delivery guarantees for spans (tracing is an observability tool; shedding healthy spans under extreme overload is correct behavior).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Clearly distinguishes head-based vs. tail-based sampling and designs a two-tier `trace_id`-routed collector architecture (sizing the ~150-600 GB in-memory wait buffer explicitly).
  - Separates span payload storage (time-partitioned, clustered by `trace_id` for fast single-read DAG fetch) from a lightweight trace-summary search index for multi-attribute incident queries.
  - Protects both production services (non-blocking local SDK + host agent) and the tracing backend (per-trace span caps for mega-traces + adaptive error-rate caps during 25% outages).
  - Explains W3C context propagation across both sync RPCs and async queues plus query-time clock-skew adjustment.
- **Lean No Hire signals:**
  - Uses only random 1% head-based sampling at ingress (missing 99% of errors and slow requests) or tries to persist all 10M raw spans/sec (~860 TB/day) without sampling.
  - Sends spans to random stateless collectors without `trace_id` affinity, making tail-based sampling impossible.
  - Dumps all 500K spans/sec into a single unpartitioned relational table or indexes every span tag in Elasticsearch without separating trace summaries from span payloads.
  - Lets slow tracing exports block production RPC threads or ignores outage error storms / mega-traces.
