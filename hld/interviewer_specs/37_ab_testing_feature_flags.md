# 37 - A/B Testing and Feature Flag Platform - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Flag and experiment control plane (kill-switches, percentage rollouts, attribute targeting rules, multi-variant experiments), ultra-low-latency SDK evaluation, deterministic sticky bucketing across overlapping experiments, exposure logging with deduplication, and automated guardrail metric monitoring.
- **Out of scope:** Advanced Bayesian/CUPED statistical inference proofs, multi-armed bandit auto-allocation ML, complex custom SQL BI dashboards, and enterprise SSO/RBAC admin workflows.

## Opening Prompt (Given Upfront)

Design a feature flag and A/B testing platform that lets product teams safely roll out features, run controlled user experiments, and automatically detect regressions.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Supported flag types: boolean kill-switches, gradual percentage rollouts (e.g., 1% -> 10% -> 50% -> 100%), attribute targeting rules (country, platform, app version, user allowlist/segment), and multi-variant A/B/n experiments.
  - Deterministic sticky bucketing: given the same evaluation unit (e.g., `user_id` or `device_id`) and experiment config, evaluation must always return the same variant without hitting a central database; increasing a rollout from 10% to 25% should keep existing 10% users in the treatment group (monotonic ramp-up).
  - Experiment isolation: teams run hundreds of concurrent experiments; independent experiments must not correlate user assignments, while mutually exclusive experiments (e.g., two conflicting checkout page redesigns) must ensure a user is placed in at most one of them.
  - Exposure logging and guardrails: record when a user is actually exposed to a variant, deduplicate repeated exposures, and join exposures with product/system outcome events (crashes, latency, checkout conversion) to compute guardrail metrics and trigger automatic alerts or kill-switches on severe regressions.
  - Safe fallback: if the flag platform control plane or network is unreachable, client SDKs must continue evaluating using the last known config (or hardcoded safe defaults) without throwing errors or blocking user requests.
- **Scale, Traffic & Payload Numbers**
  - Evaluation throughput: 5,000,000 flag evaluations/sec across backend microservices, edge workers, and mobile/web clients.
  - Config footprint & edits: ~50,000 total flags/experiments (~5,000 active at any time); low control-plane write QPS (~10-50 config edits/sec peak, strongly consistent with monotonic version numbers); ~10,000 backend service instances plus ~20M daily active mobile/web devices (~100M bootstrap/sync requests/day, up to ~50K-200K QPS peak on app-open bursts); full compressed active rule snapshot for a server environment is ~3 MB (range 2-5 MB, ~15-30 MB uncompressed in RAM).
  - Exposure & metric event volume: ~500,000 raw exposure events/sec (~250 B/event) before deduplication (~50K-100K unique `(user_id, exp_id, variant)` exposures/sec after ~5x-10x deduplication); outcome metric events ~1,000,000 events/sec (~250 B/event).
  - Retention: keep deduplicated experiment exposure logs and aggregated metric summaries for 1-2 years for historical audit; retain versioned flag config audit logs for 1 year.
- **Non-Functional SLOs & Consistency**
  - Evaluation latency: < 1 ms p99 for local flag evaluation in SDKs/edge; zero synchronous network calls on the request hot path.
  - Propagation latency: < 10 seconds p99 global kill-switch propagation from control-plane save to active evaluation across all backend/edge instances (mobile apps sync on startup/foreground or periodic push).
  - Guardrail freshness: automated guardrail metrics (crash spike, error rate, revenue drop) updated every 5-15 minutes; full deep statistical reports can run hourly/daily.
  - Availability: 99.999% effective evaluation availability (decoupled from control-plane uptime); 99.95% control-plane write availability.
- **Geography, Clients & Out-of-Scope Components**
  - Global fleet across multiple cloud regions (backend SDKs + edge workers + iOS/Android/Web SDKs). Note: mobile/web clients must NOT download sensitive internal targeting rules or unpublished flag configs meant for other users.
  - Out of scope: statistical hypothesis-test formula derivations, admin user authentication/RBAC, and full data-warehouse BI tooling.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Evaluation topology (local in-process SDK evaluation from synced config snapshots vs. centralized RPC evaluation service):** If asked where evaluation runs, reflect back: "Can a centralized RPC service hit < 1 ms p99 at 5M evals/sec without becoming a single point of failure, and what tradeoffs do local snapshots have for mobile vs. backend clients?"
- **Config distribution transport (streaming push via SSE/gRPC through regional relay proxies vs. CDN-cached ETag polling vs. pub-sub fan-out):** Ask how their transport hits < 10s global kill-switch propagation across 10K servers without melting the config database.
- **Bucketing and layer isolation (salted hash per experiment vs. mutually exclusive layer/namespace bucket ranges):** Ask how they avoid assignment correlation across experiments and preserve stickiness when traffic allocation ramps from 10% to 50%.
- **Exposure deduplication and metric join pipeline (client-side bounded LRU cache + stream-processing join vs. batch warehouse join):** Ask how each handles late-arriving conversion events and a 5-15 minute guardrail SLA.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Zero-network local evaluation vs. mobile client security (Key Challenge: streaming config snapshots):**
  - Probe: "Backend services can hold the full 3 MB rule snapshot in memory, but mobile apps cannot download 50,000 internal rules (which include unreleased product names and email allowlists) and cannot open 20M persistent SSE connections to your control plane. How do you serve both?"
  - Signal: Separates server-side SDKs (receive full environment rules via regional relay proxies / streaming diffs) from client-side mobile/web SDKs (evaluate at an edge/CDN-adjacent bootstrap endpoint for that specific `user_id` + context and return only the pre-evaluated flag values for that user, cached locally).
- **Salted hashing, ramp-up stickiness, and experiment layers (Key Challenge: salted hash bucketing across layers):**
  - Probe: "Experiment A ramps from 10% to 30% traffic, and at the same time Team B launches Experiment B on the same checkout button. How do you ensure (1) users already in A's treatment stay in treatment, (2) users in A and an unrelated Experiment C are independently distributed, and (3) no user sees both A and B?"
  - Signal: Uses deterministic `hash(salt + user_id) % 10000` with contiguous bucket ranges `[0, 1000) -> [0, 3000)` for monotonic ramp-up; uses unique per-experiment salts for orthogonal experiments; uses a shared `layer_id` salt partitioning `[0, 10000)` into disjoint sub-ranges for mutually exclusive experiments (A gets `[0, 3000)`, B gets `[3000, 6000)`).
- **Exposure event flood and Sample Ratio Mismatch (Key Challenge: exposure-event deduplication):**
  - Probe: "A hot loop evaluates a feed-ranking flag 50 times per page load per user, generating 20M raw exposure events/sec and skewing denominator counts if not deduplicated. Also, what if a bug fires exposure events before the user actually reaches the changed UI?"
  - Signal: Buffers and deduplicates `(user_id, experiment_id, variant, config_version)` in a bounded in-SDK cache (e.g., per time window) before async batch flushing, plus server-side deduplication in the ingestion stream; emphasizes lazy evaluation right before branching so unreached code paths do not log false exposures, and monitors Sample Ratio Mismatch (SRM) as a guardrail.
- **Control-plane outage during a bad feature rollout (Wrench):**
  - Probe: "A new checkout feature starts causing 15% crashes, and at the exact same moment the primary config database fails over for 60 seconds. How do you make sure the kill-switch still propagates within seconds and never leaves SDKs stuck?"
  - Signal: Discusses multi-AZ primary DB + signed immutable config snapshots stored in object storage/CDN + regional streaming relay tier that serves cached snapshots independently, plus emergency static-override path or automated guardrail circuit breaker.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "At 5M flag evaluations/sec with a < 1 ms latency budget, what happens if every flag check makes a network RPC to a central Flag Service?"
- **Level 2 (Constraint/Property):** "All 50,000 flag rules fit in just a few megabytes when compressed, and deterministic hashing requires no shared state to assign a user consistently. How can you use those two facts to eliminate hot-path network calls?"
- **Level 3 (Conceptual Pivot):** "Split the architecture into three decoupled planes: a Control Plane + Relay/CDN distribution plane that pushes versioned rule snapshots to SDKs in < 10s, a local in-process Evaluation Engine using salted hashing, and an async Exposure + Guardrail Analytics pipeline."
- **Level 4 (Direct Rescue):** "Have the Control Plane publish versioned config snapshots to object storage/CDN and push incremental diffs over regional streaming relay proxies (SSE/gRPC) so server SDKs evaluate locally in < 1 ms (and edge endpoints pre-evaluate for mobile clients). Assign variants with `hash(layer_or_exp_salt + user_id) % 10000`, batch-deduplicate exposures in SDK memory before streaming to an event queue, and join with outcome events in 5-15 minute windows for automated guardrail alerts."

## Optimal Clarifying Questions (Candidate Checklist)

- **Evaluation latency & client types:** "Are flags evaluated on backend microservices, mobile/web apps, or both, and what is the latency/availability expectation on the hot path?" (Default to propose: both backend and mobile/web; < 1 ms p99 local evaluation with zero hot-path network calls on backend, and mobile clients must never receive raw internal rules.)
- **Kill-switch propagation SLA:** "How fast must an emergency kill-switch or config edit take effect globally?" (Default to propose: < 10 seconds p99 across all backend/edge instances.)
- **Bucketing & experiment isolation:** "Do we need deterministic sticky assignments during percentage ramp-ups (e.g., 10% -> 30%) and mutually exclusive layers for conflicting experiments?" (Default to propose: yes - monotonic sticky ramp-ups, orthogonal salts by default, and mutually exclusive layers when configured.)
- **Exposure logging & guardrails:** "How quickly do automated guardrail metrics (crash/error/revenue regressions) need to update, and how high is raw exposure/outcome volume?" (Default to propose: 500K raw exposures/sec + 1M outcome events/sec, with 5-15 minute guardrail freshness.)
- **Control-plane failure behavior:** "If the control plane or network is down, what should SDKs do?" (Default to propose: continue evaluating from the last cached snapshot or safe hardcoded fallback defaults with zero request failures.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Evaluation & Bootstrap QPS:**
  - Local evaluations: 5,000,000 evals/sec across 10,000 backend instances = ~500 evals/sec per server instance (100% in-process CPU, ~5-50 microseconds each, zero network RPCs).
  - Mobile/web edge bootstrap evaluations: 20M DAU * ~5 app opens/day = 100M requests/day (~1,150 QPS avg, ~50K-200K QPS peak during push-notification/morning bursts).
  - Control-plane writes: ~10-50 config edits/sec peak.
- **Config Distribution Bandwidth:**
  - Full compressed rule snapshot: ~3 MB (2-5 MB). Incremental kill-switch/flag diff: ~3 KB.
  - Normal kill-switch push to 10,000 backend instances: 10,000 * 3 KB = **30 MB total** across the fleet (propagates in < 1-2s via regional relays).
  - Worst-case cold reconnect storm (all 10,000 instances fetch full snapshot): 10,000 * 3 MB = 30 GB (served from CDN/object storage + regional relays without touching the config DB).
  - Mobile/web edge egress: 200K peak QPS * ~2 KB pre-evaluated flag JSON = ~400 MB/sec across global edge POPs.
- **Telemetry Ingestion & Storage (1-2 Year Retention):**
  - Raw exposures: 500,000/sec * 250 B = 125 MB/sec (~10.8 TB/day raw). After ~5x SDK/pipeline deduplication (~100K unique/sec): 25 MB/sec -> 2.16 TB/day raw, **~540 GB/day compressed** (at 4x) -> **~197 TB/year** (~395 TB over 2 years).
  - Outcome metric events: 1,000,000/sec * 250 B = 250 MB/sec -> 21.6 TB/day raw, ~5.4 TB/day compressed (owned by shared analytics lakehouse; experiment guardrail aggregates are tiny: 5,000 active experiments * 50 metrics * 24 hourly buckets/day * 1 KB ~= 6 GB/day -> ~2.2 TB/year).
- **Memory / Cache Footprint:**
  - Per backend SDK host: ~15-30 MB uncompressed rules in RAM + ~10-20 MB bounded LRU exposure-dedup cache (< 50 MB RAM total).
  - Per regional Relay Proxy: ~50 MB cached snapshots/diffs + ~5,000-10,000 persistent SSE/gRPC sockets (~1-2 GB RAM per relay node).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - Control Plane: `PUT /v1/flags/{flag_key}` (optimistic lock on `version`, writes audit log + publishes new immutable snapshot version), `POST /v1/flags/{flag_key}/kill` (priority fast-path kill-switch).
  - Server SDK Sync (Relay Proxy): `GET /v1/snapshots/{env}/latest` (ETag/CDN full bootstrap) + `StreamDiffs(env, since_version)` (SSE / gRPC server-streaming).
  - Mobile/Web Edge Bootstrap: `POST /v1/client/evaluate` (`{user_id, device_id, attributes, sdk_key}`) -> `{config_version, flags: {flag_key: evaluated_value}}` (returns ONLY evaluated values for that user, zero internal targeting rules!).
  - SDK In-Process API: `getVariant(flag_key, user_context, default_value)` (pure local evaluation + async deduplicated exposure emission).
  - Telemetry Ingest: `POST /v1/events/exposures` (gzipped batches of `{user_id, exp_id, variant, config_version, exposed_at}`).
- **Data Model & Storage Choices:**
  - **Control Plane DB (Multi-AZ PostgreSQL):** Strongly consistent source of truth for `flags`, `experiments`, `layers`, `segments`, and append-only `config_audit_log`. Low write QPS (< 50/sec) fits a single primary relational DB cleanly.
  - **Snapshot Store (S3/GCS + CDN):** Immutable versioned JSON/Protobuf bundles `snapshots/<env>/v<N>.pb.zst` (signed checksums) so relays and SDKs can bootstrap even if the primary DB is failing over.
  - **Rule Schema (inside snapshot):**
    - `FlagRule`: `{flag_key, enabled, version, salt, layer_id?, layer_range?: [start, end), targeting_rules[], rollout_buckets: [{variant, start_bucket, end_bucket}]}` (buckets on `[0, 10000)` for 0.01% precision).
  - **Analytics / Guardrail Store:** Kafka ingest -> stream processor (Flink) for 5-15 min windowed guardrail joins -> ClickHouse/Druid for real-time guardrail dashboards + Parquet/Iceberg lakehouse for 1-2 year historical queries.
  - **Sharding Strategy:** Control plane DB needs no sharding (50K flags is tiny); Kafka exposure/outcome topics and stream processors are partitioned strictly by `user_id` so a user's exposures and outcome events co-locate on the same stream shard for windowed metric joins.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Product Engineers / Guardrail Auto-Kill
       |  PUT /v1/flags (10-50 QPS)
       v
  +------------------+     Immutable Signed     +--------------------+
  | Control Plane    |-----Snapshot (3 MB)----->| Object Store + CDN |
  | API + Postgres   |                          +---------+----------+
  +--------+---------+                                    | Cold Bootstrap
           | Versioned Diffs (~3 KB)                      v
           v                                    +---------+----------+
  +------------------+   SSE / gRPC Push        | Edge Evaluation    |<-- 20M Mobile/Web
  | Regional Relay   |=========================>| Workers (200K QPS) |    (Evaluated map
  | Proxy Tier       |   (< 10s global SLA)     +--------------------+     only, no rules)
  +--------+---------+
           | SSE / gRPC Push (10K Backend Hosts)
           v
  +--------+------------------------------------+
  | Backend Service Host (5M evals/sec total)   |
  | - In-process SDK (30 MB RAM rules, <1ms)    |
  | - Bounded LRU Exposure Dedup -> Async Batch |
  +------------------+--------------------------+
                     |  Exposures (100K/s deduped)        Outcome Events (1M/s)
                     v                                             |
  +------------------+---------------------------------------------+---+
  | Kafka (Partitioned by user_id) -> Flink (5-15m Window Join + SRM)  |
  +------------------+---------------------------------------------+---+
                     |                                             |
                     v                                             v
  +------------------+--------+                       +------------+-----------+
  | Real-Time Guardrail Store |---- Auto-Alert / ---->| Control Plane Kill API |
  | & 1-2 Yr Lakehouse        |     Circuit Breaker   +------------------------+
  +---------------------------+
```

- **Config Publish & Kill-Switch Propagation Path:**
  1. Engineer (or automated guardrail alert) updates a flag in the Control Plane. Postgres commits the edit with monotonic `config_version = V+1` and writes an audit record.
  2. Snapshot Publisher builds the new signed snapshot `v(V+1)` in S3/CDN and publishes the small ~3 KB delta (`V -> V+1`) onto a regional pub-sub fan-out bus.
  3. Regional Relay Proxies validate the signature, apply the delta to their in-memory snapshot, and push the 3 KB diff over open SSE/gRPC streams to all 10,000 backend SDK instances and Edge Evaluation Workers within 1-3 seconds (< 10s p99 SLO).
  4. Each SDK atomically swaps an immutable in-memory pointer to the new rule table (lock-free reads); if disconnected, it keeps serving the last valid snapshot or falls back to hardcoded defaults.
- **Evaluation & Exposure Path:**
  1. Application code calls `getVariant(flag_key, ctx, default)` right before branching (lazy evaluation, preventing false exposures on unreached code paths).
  2. SDK evaluates attribute targeting rules locally in RAM; if the user enters an experiment, it computes `bucket = hash_murmur3(salt + ":" + user_id) % 10000` and maps the bucket to a variant in < 0.1 ms.
  3. SDK checks its bounded local LRU dedup cache for `(user_id, exp_id, variant, version, time_bucket)`; if unseen in the current window, it enqueues a compact exposure event into an async background buffer flushed every few seconds to Kafka.
  4. Flink consumes both exposure and outcome streams partitioned by `user_id`, performs server-side dedup + time-windowed joins (exposure before outcome), checks Sample Ratio Mismatch (SRM), and updates guardrail metrics every 5-15 minutes.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Deterministic Sticky Bucketing & Experiment Layers:** Using `hash(exp_salt + user_id) % 10000` guarantees zero-network determinism and uncorrelated assignments across unrelated experiments (unique salts). Assigning contiguous ranges `[0, 1000)` -> `[0, 3000)` guarantees monotonic ramp-up stickiness (all original 10% users remain in `[0, 3000)`). For mutually exclusive experiments touching the same UI (e.g., two checkout redesigns), place them in a shared **Layer** using `hash(layer_salt + user_id) % 10000` with disjoint sub-ranges (Exp A gets `[0, 3000)`, Exp B gets `[3000, 6000)`), then re-hash with each experiment's own salt inside its slice to split control vs. treatment cleanly.
- **Core Bottleneck 2 - Backend vs. Mobile Security Split & Control-Plane Resilience:** Backend SDKs safely hold the full 3 MB environment rule snapshot in memory. Mobile/web clients cannot receive raw rules (leaks unreleased features and email allowlists) and cannot open 20M persistent SSE connections to relays; instead, Edge Evaluation Workers sync the same snapshot from relays and pre-evaluate only the requesting user's flag values on app launch/foreground. Publishing immutable signed snapshots to CDN/S3 decouples evaluation and relay failover from Postgres outages; a separate emergency static-override path ensures kill-switches work even during DB failover.
- **Core Bottleneck 3 - Exposure Floods, Late Conversions & SRM Guardrails:** Evaluating a flag 50 times per page load would flood telemetry and corrupt conversion denominators. Two-tier deduplication (bounded in-SDK LRU cache per 1-5 min window + keyed deduplication in Flink) cuts exposure volume 5x-10x. Streaming joins handle 5-15 min crash/latency guardrails in Flink, while an hourly/daily batch job on the lakehouse handles longer attribution windows (24h-7d purchase conversions) and runs Sample Ratio Mismatch (chi-square) checks to flag broken bucketing or biased exposure logging.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Deriving statistical hypothesis formulas (Welch's t-test, CUPED variance reduction, sequential testing alpha-spending) or multi-armed bandit RL allocators.
  - Complex custom SQL BI dashboard builders or multi-tenant enterprise RBAC approval workflows.
  - Real-time push-notification invalidation of flags into 20M backgrounded mobile phones within 10s (mobile syncs on foreground/polling; backend/edge enforces the 10s SLA).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Eliminates hot-path network calls via local in-process SDK evaluation backed by immutable versioned snapshots + SSE/gRPC incremental diffs through regional relay proxies (< 1 ms eval, < 10s propagation, zero runtime dependency on control plane).
  - Separates backend SDK evaluation (full rule snapshot) from mobile/web client evaluation (edge pre-evaluation returning only that user's flag values to prevent rule leaks and 20M persistent sockets).
  - Nails deterministic salted hashing (`hash(salt + user_id) % 10000`), contiguous ranges for monotonic ramp-up stickiness, and shared-salt disjoint layer ranges for mutual exclusion.
  - Designs two-tier exposure deduplication, `user_id`-partitioned exposure-to-outcome streaming joins for 5-15m guardrails, and mentions lazy evaluation + Sample Ratio Mismatch checks.
- **Lean No Hire signals:**
  - Makes a synchronous network RPC to a central Flag Evaluation Service on every one of the 5M evals/sec (violating < 1 ms and creating a catastrophic SPOF).
  - Sends the entire 50,000-flag rule config directly to untrusted mobile/web clients, or opens 20M direct SSE connections from phones to the database.
  - Stores per-user experiment assignments in a database table or hashes `user_id` without per-experiment/per-layer salts (correlating all experiments and breaking ramp-up stickiness).
  - Emits raw undeduplicated exposure events synchronously on the request path or ignores how exposures join with outcomes for guardrails.
