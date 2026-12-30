# 02 - Distributed Rate Limiter - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/02 - Distributed Rate Limiter.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Enforcing configurable per-client, per-endpoint, and per-tier rate limits across distributed gateway nodes; supporting both bursty token-based quotas and rolling-window quotas; returning HTTP 429 with standard quota headers (`X-RateLimit-Remaining`, `X-RateLimit-Reset`, `Retry-After`); hot-reloading rule configurations within seconds without redeploying gateways; and defining fail-open vs. fail-closed behavior during state-store failures.
- **Out of scope:** DDoS L3/L4 packet scrubbing, billing/metered invoicing, self-serve customer admin UI, complex ML bot/fraud detection, and per-tenant SLA reporting dashboards.

## Opening Prompt (Given Upfront)

Design a distributed rate limiting service that protects public APIs and internal microservices from traffic spikes, abuse, and noisy tenants.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Deployment placement (gateway vs. sidecar vs. RPC service):** The limiter must protect both external public APIs and internal service calls across ~50 stateless edge/gateway nodes without bloating request latency; leave exact placement (API gateway middleware vs. sidecar vs. centralized RPC service) to the candidate.
  - **Quota dimensions:** Support limiting by user ID, API key, client IP, and API endpoint (or combinations like `(api_key, endpoint)`), with tier-based limits (free vs. pro vs. enterprise). Weighted request cost (e.g., expensive search costs 5 tokens) is a nice-to-have extension if time allows, not required for baseline.
  - **Quota algorithms / shapes:** Must support at least two product behaviors: bursty quotas (allow short spikes up to a burst cap while enforcing a sustained average rate) and smoother rolling-window quotas (avoid boundary-burst spikes at minute rollovers).
  - **Rejection response and headers:** Rejected requests return HTTP 429 Too Many Requests with `Retry-After` and quota headers (limit, remaining, reset timestamp); allowed requests also include remaining/reset headers when feasible.
  - **Dynamic rule updates:** Product and SRE teams must be able to update or add rate-limit rules and have changes take effect across all enforcement nodes within seconds (~5-10s) without restarting or redeploying gateways. If the rule configuration store becomes temporarily unreachable, gateways must keep enforcing their last known good rules from local memory.
  - **Fail-open vs. fail-closed policy:** Configurable per endpoint criticality. Default to fail-open for general read/product APIs (availability beats temporary overshoot), and fail-closed (or local strict fallback) for sensitive endpoints like login/OTP/password reset. If a state-store check exceeds a strict timeout budget (e.g., 5-10ms), trip the fallback immediately rather than blocking gateway worker threads.
- **Scale, Traffic & Payload Numbers**
  - **Throughput:** 500K rate-limit checks/s avg globally across ~50 stateless gateway instances (~10K checks/s avg per gateway), with traffic bursts up to ~1.5M checks/s peak across autoscaled gateways.
  - **Active keys and rules:** ~10M active client keys in any rolling hour (peak ~20M during spikes), ~2,000-5,000 configured rule definitions (~1-5 MB total rule config).
  - **Per-key state payload:** ~100-200 bytes per active `(client_id, rule_id)` counter entry -> ~1.5-2 GB of hot state memory avg (~4 GB at 20M peak keys) before replication.
  - **Retention:** Counter state is ephemeral and expires automatically once idle past its window/refill period (TTL seconds to hours); rule configs are persisted durably with version history.
- **Non-Functional SLOs & Consistency**
  - **Latency:** <2ms p99 added overhead on the request hot path.
  - **Availability:** 99.99%; the rate limiter must never become a cascading failure point that takes down upstream APIs.
  - **Global accuracy / consistency:** Small bounded overshoot (e.g., 5-10% during cross-region sync or brief bursts) is acceptable across regions; false rejections of legitimate users well under quota should be minimized.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Multi-region footprint (US, EU, APAC), with users typically routed to their nearest region but occasionally failing over or hitting multiple regions with the same API key.
  - **Clients:** Public API consumers (web/mobile/partner API keys) and internal microservice callers.
  - **Out of scope:** L3/L4 network DDoS mitigation, customer billing/metering pipelines, UI dashboard for rule authoring, and WAF signature scanning.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Deployment model:** In-process gateway middleware vs. sidecar proxy vs. dedicated centralized rate-limiter RPC service -> Ask how each affects network hops, the <2ms p99 latency budget, language heterogeneity, and operational rollout.
- **Rate-limiting algorithm:** Token Bucket vs. Leaky Bucket vs. Fixed Window vs. Sliding Window Log vs. Sliding Window Counter -> Ask how each balances memory per key, burst allowance, and boundary-spike accuracy.
- **Shared state store and atomicity mechanism:** In-memory store with atomic scripts/CAS vs. local in-memory counters with periodic sync vs. sharded stateful limiter nodes -> Ask how each prevents read-modify-write races and scales to 500K checks/s.
- **Multi-region coordination strategy:** Sticky routing per tenant vs. local quota slices with async gossip/sync vs. central state store -> Ask how each trades cross-region RTT against global overshoot bounds.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Atomicity under concurrent requests:** Two gateways receive requests for the same API key at the exact same millisecond when 1 token remains. Probe how the design avoids a read-modify-write race without introducing coarse locks that ruin throughput.
- **Wrench 1 - Single noisy tenant floods 200K req/s:** One malicious or misconfigured tenant sends 200K req/s on a single API key, pinning one shard of the rate-limit state store. Ask how the system isolates that hot key so healthy tenants on the same shard stay under 2ms p99 (local short-circuiting of already-blocked keys, local batching, shard isolation).
- **Wrench 2 - Central state store slows down or becomes unreachable:** The regional state store starts timing out at 50ms instead of 1ms. Probe how gateways avoid piling up blocked threads (strict timeouts, circuit breakers), how fail-open vs. fail-closed applies by endpoint, and whether local fallback counters keep login endpoints protected.
- **Multi-region global quota enforcement:** A single enterprise API key sends traffic concurrently to US, EU, and APAC. Probe how the system enforces a shared 1,000 req/min quota without adding a 100ms cross-region RTT to every request.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens when two gateway instances read `tokens = 1` from the shared store at the same time, or check the latency budget if every check makes a cross-region round-trip.
- **Level 2 (Constraint/Property):** You have a <2ms p99 budget and 500K checks/s, so state checks must stay in-memory within the local region, and a non-atomic read-then-write will double-spend tokens under concurrency.
- **Level 3 (Conceptual Pivot):** Move the check-and-decrement logic into a single atomic server-side operation on the partitioned in-memory store, and separate fast in-region enforcement from asynchronous cross-region sync and local hot-key short-circuiting.
- **Level 4 (Direct Rescue):** Run the limiter as gateway middleware backed by a partitioned regional in-memory store executing an atomic script (Token Bucket or Sliding Window Counter) with key TTLs; cache rules locally via push/poll from a config store; short-circuit rejected hot keys locally for the remaining window; and use circuit breakers with per-endpoint fail-open/fail-closed local fallback.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Quota dimensions and algorithm shapes:** "What keys are we limiting on (user, API key, IP, endpoint), and do we need to allow short bursts or enforce smooth rolling windows?" (Default to propose: composite `(client_id, endpoint)` with tier limits supporting both Token Bucket for bursty quotas and Sliding Window Counter for smooth rolling limits.)
2. **Traffic scale and latency budget:** "What check QPS and active key cardinality should we design for, and what latency overhead is acceptable on the hot path?" (Default to propose: 500K checks/s avg / 1.5M peak across ~50 gateways, ~10M active keys/hour, and <2ms p99 added overhead.)
3. **Failure policy (fail-open vs. fail-closed):** "If the shared rate-limiter state store slows down or goes offline, should we let traffic through or reject it?" (Default to propose: configurable per endpoint - fail-open for general read/product APIs, fail-closed or strict local fallback for auth/OTP endpoints.)
4. **Global multi-region accuracy vs. latency:** "Can a single API key hit multiple regions concurrently, and how much quota overshoot is tolerable?" (Default to propose: keep enforcement strictly in-region for <2ms latency and tolerate 5-10% bounded global overshoot via async cross-region sync.)
5. **Dynamic rule updates and client response contract:** "How fast must rule edits propagate without redeploys, and what headers should responses return?" (Default to propose: 5-10s dynamic propagation without restarts, returning HTTP 429 with `Retry-After` and `X-RateLimit-*` headers.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Throughput:** 500K checks/s avg across ~50 stateless gateways (~10K checks/s avg per gateway); ~1.5M checks/s peak (3x burst across autoscaled gateways).
- **Hot counter state RAM:** ~10M active `(client_id, rule_id)` keys per rolling hour (peak ~20M). At ~150 bytes/entry (key + token count + refill timestamp + Redis hash/TTL overhead): 10M x 150 B = ~1.5 GB avg; 20M x 200 B = ~4 GB peak (~8-10 GB total RAM with 2x replication). Memory is tiny; CPU QPS and tail latency are the real constraints.
- **Rule config storage & RAM:** 2,000-5,000 rules x ~1 KB = ~2-5 MB total. Fits entirely in local process memory on every gateway node.
- **Internal cluster bandwidth:** Each state-store check is ~200 B request + ~100 B reply = ~300 B round-trip -> 500K/s x 300 B = ~150 MB/s (~1.2 Gbps) avg; 1.5M/s x 300 B = ~450 MB/s (~3.6 Gbps) peak.
- **State-store shard count:** One Redis primary sustains ~80K-100K atomic Lua script ops/s with <1ms p99 -> 1.5M checks/s peak needs ~18-24 primary shards globally (e.g., 6-8 shards per region across US/EU/APAC, each with 1 failover replica).

### Core API & Data Model (Entities, Keys & Sharding)

- **Enforcement interface (Gateway middleware / internal check):**
  - `Allow(client_id, endpoint, tier, cost=1) -> {allowed: bool, limit: int, remaining: int, reset_epoch_ms: int, retry_after_ms: int}`
  - HTTP response on allowed request: forward upstream + attach `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
  - HTTP response on rejected request: `429 Too Many Requests` + `Retry-After: <seconds>` + `X-RateLimit-*` headers.
- **Control-plane Rule Admin API:**
  - `PUT /internal/v1/rules/{rule_id}` (`{match_endpoint, key_dimension, tier, algorithm, capacity, refill_rate_per_sec, window_sec, fail_policy}`) -> validates, persists with monotonic `version`, and publishes update event.
- **Storage choices & rationale:**
  - **Hot counters:** Regional Redis Cluster (in-memory, sub-millisecond p99, native TTL expiry, single-threaded Lua scripts give lock-free atomic read-modify-write per key).
  - **Rule definitions:** Durable relational DB (Postgres) or strongly consistent KV/config store (etcd/Consul) with versioned history, pushed/polled to gateway local memory every 5s.
- **Key schema & sharding:**
  - **Token Bucket key:** `rl:tb:{rule_id}:{client_id}` (Redis Hash: `{tokens, last_refill_ms}`, TTL = `ceil(capacity / refill_rate) * 2`).
  - **Sliding Window Counter key:** `rl:sw:{rule_id}:{client_id}:{window_bucket_ts}` (Redis Integer counter, TTL = `2 * window_sec`), combining weighted previous bucket + current bucket in one Lua script.
  - **Sharding:** Hash-partitioned by `{rule_id}:{client_id}` across regional Redis Cluster hash slots so all state for one client+rule lives on one shard (single-shard Lua atomicity).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [API Client / Internal Caller]
                 |
                 v
  +-----------------------------------------------+
  | Stateless API Gateway (x50+ per region)       |
  |  [Local Rule Cache]  [Local Hot-Key Block /   |
  |   (5 MB, ~5s sync)    Circuit Breaker +       |
  |                       Local Fallback Counter] |
  +-----------------------------------------------+
        |  (1) Rule watch/poll       |  (2) Atomic Lua check (<1ms)
        v                            v
  [Config Service +            [Regional Redis Cluster
   Rules DB (etcd/PG)]          (6-8 shards + replicas)]
                                     |  (3) Async delta sync (every 1-2s)
                                     v
                               [Cross-Region Sync Workers
                                <-> Other Regions (US/EU/APAC)]
```

- **Hot check path (every API request):**
  1. Gateway middleware extracts `(client_id, endpoint, tier)` and resolves matching rules from its in-process **Local Rule Cache** (zero network hop).
  2. Check a tiny **Local Hot-Key Block Cache** (e.g., if `(client_id, rule_id)` was already rejected and `now < reset_epoch_ms`, immediately return `429` locally without hitting Redis).
  3. Issue a pipelined/single-RTT **atomic Lua script** to the owning regional Redis shard (with strict 3-5ms socket timeout). The script computes refilled tokens (or weighted sliding-window count), decrements if allowed, refreshes TTL, and returns `{allowed, remaining, reset_ts}` in one atomic step.
  4. On `allowed == false`, cache the block locally until `reset_ts` (bounded to e.g. 1-5s) and return `429` with `Retry-After`. On `allowed == true`, forward to upstream service with quota headers.
  5. If Redis times out or the circuit breaker opens, apply the rule's `fail_policy`: immediately allow (`fail-open`) for general APIs, or check a conservative per-gateway local token bucket (`limit / active_gateways`, `fail-closed`) for sensitive endpoints like login/OTP.
- **Dynamic rule update path:**
  1. SRE updates a rule via the Control Plane API -> committed to durable Config DB with incremented `version`.
  2. Config Service pushes a lightweight invalidation/diff over a watch stream (or gateways long-poll every 5s with `?since_version=V`), swapping the immutable in-memory rule table atomically inside each gateway within <5-10s.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Concurrency races without coarse locks:** A naive `GET -> compute -> SET` lets two gateways read `tokens = 1` simultaneously and double-spend. Running Token Bucket or Sliding Window Counter inside a single-key Redis Lua script (or Redis single-threaded command pipeline) executes atomically with zero lock contention and ~0.3-0.5ms latency.
- **Core Bottleneck 2 - Noisy tenant flooding 200K req/s on one key:** A single abusive key saturates one Redis shard and hurts unrelated healthy tenants hashed to the same slot. Fix in two layers: (a) **Local short-circuiting** on gateways - once a key exhausts its bucket, gateways cache `{blocked_until}` locally and drop subsequent requests in-process with zero Redis calls; (b) **Local micro-batching** for legitimate ultra-high-quota enterprise keys (reserve e.g. 50 tokens at a time in gateway memory, flushing unused/spent counts periodically).
- **Core Bottleneck 3 - Multi-region global quotas without 100ms cross-region RTT:** Never make synchronous cross-region Redis calls on the hot path. Keep enforcement strictly in-region: either use DNS/geo sticky routing so a client hits one region, or let each region enforce local Redis counters while async sync workers exchange per-key usage deltas every 1-2s (bounding overshoot to `sync_interval x burst_rate`, well inside the 5-10% tolerance).
- **45-Min Scope Boundary (Over-engineering to skip):** Do not build custom Paxos/Raft consensus across regions for strict global rate-limit counts (breaks the <2ms SLO), do not implement full L3/L4 SYN-flood DDoS mitigation, and do not build a self-serve rule authoring UI or billing metering pipeline.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Justifies algorithm choice cleanly (Token Bucket for bursts vs. Sliding Window Counter for boundary-spike mitigation and O(1) memory per key, rejecting Sliding Window Log for memory blowup at 10M keys).
  - Solves the concurrent read-modify-write race explicitly (atomic server-side Lua script / CAS) and proves the state fits in a few GB of RAM while QPS drives shard count.
  - Designs concrete failure isolation: strict client timeouts, circuit breakers, per-endpoint fail-open vs. local-fallback fail-closed, and local short-circuiting against 200K/s hot-key floods.
- **Lean No Hire signals:**
  - Uses a relational database or non-atomic `GET` + `SET` for counters on a <2ms, 500K/s hot path, or stores full per-request timestamp logs in memory for every client.
  - Places a synchronous cross-region state check on every request or has no answer when Redis stalls at 50ms.
  - Restarts/redeploys gateways to update rules, or overlooks hot-key shard saturation under a single abusive API key.
