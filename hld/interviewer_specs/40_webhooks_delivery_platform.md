# 40 - Webhooks Delivery Platform - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Internal event ingestion, tenant webhook endpoint registration and event-type subscriptions, authenticated/signed HTTP POST delivery with retries and exponential backoff, noisy-neighbor isolation (per-endpoint rate caps and circuit breakers), SSRF/DNS-rebinding security defenses, dead-letter queue (DLQ), and delivery log + replay API/UI.
- **Out of scope:** Complex tenant-defined payload transformation scripting (ETL/JQ transforms), bi-directional synchronous RPC responses from customers, global multi-region active-active event ordering, and billing/metering.

## Opening Prompt (Given Upfront)

Design a webhook delivery platform that reliably sends event notifications to external customer HTTP endpoints, handles unreliable receivers, and lets customers inspect and replay failed deliveries.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Internal platform services publish domain events (e.g., `payment.succeeded`, `invoice.failed`, `order.shipped`); each tenant configures one or more HTTPS destination URLs subscribed to specific event types.
  - Delivery semantics: at-least-once delivery. Every event carries a globally unique `event_id` (and delivery attempt ID) so customer servers can deduplicate retries idempotently; strict FIFO ordering across events is NOT guaranteed.
  - Payload signing & authenticity: every outbound request must include a cryptographic HMAC signature computed with a per-endpoint shared secret plus a timestamp header so receivers can verify payload integrity and reject replay attacks; support zero-downtime secret rotation (dual-signing grace period).
  - Failure & retry policy: HTTP `2xx` counts as success (do not follow redirects automatically); enforce a hard per-attempt connect/response timeout (e.g., 10 seconds); `5xx`, `429`, timeouts, and network errors retry with exponential backoff + jitter over 24-72 hours (e.g., up to 10-15 attempts) before moving to a dead-letter queue (DLQ); non-retryable `4xx` (except `408`/`429`) fail fast; endpoints with sustained 100% failure over 72 hours are auto-paused with a tenant notification.
  - Observability & replay: tenants can query recent delivery attempts (status code, latency, error snippet) and trigger manual replay of individual events or a failed time range (e.g., after fixing their server outage).
  - Security: because tenants supply arbitrary destination URLs, the delivery tier must strictly prevent Server-Side Request Forgery (SSRF) against internal VPC hosts, private IP ranges, loopback addresses, and cloud metadata endpoints.
- **Scale, Traffic & Payload Numbers**
  - Event & delivery throughput: ~20,000 unique published events/sec average (~65,000/sec peak), fanning out to ~1.5 subscribed endpoints per event on average -> ~30,000 webhook deliveries/sec average (~2.59B deliveries/day) and 100,000 webhook deliveries/sec peak (bursty spikes e.g., top-of-hour subscription billing batches), plus ~10% retry volume during normal operation.
  - Endpoint distribution: ~10,000 active tenant endpoints with heavily skewed traffic and wildly varying reliability/latency (top 1% of endpoints receive > 30% of volume; healthy endpoints respond in 50-300 ms, while ~5% slow or broken endpoints stall until 10s timeouts or fail continuously for hours).
  - Payload & retention: average JSON event payload ~3 KB (range 2-5 KB, hard max 64 KB); delivery attempt metadata record ~500 B; retain event payloads and delivery attempt logs for 14 days (7-14 day window) to power debugging and self-service replay (~25-50 TB compressed over 14 days).
- **Non-Functional SLOs & Consistency**
  - Delivery latency: < 2 seconds p95 from internal event publish to first delivery attempt for healthy customer endpoints.
  - Tenant isolation: a dead, rate-limited, or 30-second-timeout customer endpoint MUST NEVER delay deliveries or exhaust worker threads/queues for healthy tenants.
  - Durability: zero lost accepted events (once the internal publish API acknowledges an event, it is durably stored before async delivery; RPO = 0).
  - Availability: 99.99% event ingestion availability.
- **Geography, Clients & Out-of-Scope Components**
  - Platform services run in 1-2 primary cloud regions; customer endpoints live anywhere on the public internet over HTTPS (TLS 1.2+).
  - Out of scope: customer-side webhook SDKs, payload schema registry governance, custom customer-written filter/transform lambdas, and multi-channel email/SMS notifications.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Queue and tenant isolation topology (shared partitioned queue + per-endpoint token bucket/virtual queues vs. separate fast-lane and slow/retry queues vs. dedicated per-tenant queues):** If asked how to structure queues for 10K endpoints, reflect back: "What happens with 10K individual queues vs. one shared FIFO queue when one endpoint takes 30 seconds to time out, and how would you prevent head-of-line blocking?"
- **Retry scheduling mechanism (delayed-delivery message queues / tiered delay topics vs. time-bucketed scheduler database vs. hierarchical timing wheels):** Ask how each handles millions of pending retries spanning 5 seconds to 48 hours plus bulk tenant replay.
- **Outbound HTTP worker design (async event-loop / non-blocking I/O workers vs. bounded thread pools with per-endpoint concurrency limits):** Ask how they size connection pools and timeouts for 100K deliveries/sec when 5% of endpoints hang for 15 seconds.
- **SSRF & egress defense (dedicated egress proxy validating resolved IPs + isolated DMZ VPC vs. in-worker DNS validation):** Ask how their design defeats DNS-rebinding attacks where a hostname resolves to a public IP during validation and a private IP milliseconds later during the HTTP request.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Noisy-neighbor slow/broken endpoint head-of-line blocking (Key Challenge: per-endpoint circuit breakers and rate caps):**
  - Probe: "Tenant X's server starts hanging for 20 seconds on every request while receiving 5,000 events/sec. Meanwhile, 9,999 healthy tenants expect sub-2-second delivery. Walk through exactly how your queues, workers, and circuit breakers keep healthy tenants unaffected."
  - Signal: Uses strict per-endpoint in-flight concurrency caps and per-endpoint rate limits (respecting `Retry-After` on `429`), short connect/response timeouts (e.g., 5-10s), per-endpoint circuit breakers (opening after sustained error/timeout rate -> demoting to a slow/retry lane or pausing delivery with periodic half-open probes), and non-blocking async HTTP workers so slow sockets never pin OS threads.
- **SSRF and DNS-rebinding attack (Key Challenge: SSRF/DNS-rebinding defenses):**
  - Probe: "A malicious tenant registers `https://evil.attacker.com/hook`. When you validate the URL at registration time, DNS returns a public IP (`93.184.216.34`). At delivery time with TTL=0, DNS flips to `169.254.169.254` (cloud metadata) or `10.0.1.5` (internal database), or returns an HTTP `302` redirect to `http://127.0.0.1:8080/admin`. How do you block every variant?"
  - Signal: Isolates webhook egress workers in a dedicated DMZ/untrusted VPC with zero private peering to internal services and IMDS blocked; resolves DNS once inside a hardened egress proxy/custom dialer, validates the resolved IP against deny-lists (RFC1918, loopback, link-local, IPv6 private/mapped ranges), dials that exact validated IP directly (pinning IP + setting TLS SNI/`Host` header so DNS is never re-resolved), and disables automatic HTTP redirects.
- **Payload signing, replay protection, and secret rotation (Key Challenge: payload signing and replay UI):**
  - Probe: "An attacker intercepts a valid signed webhook request and replays it 2 hours later, and separately a tenant wants to rotate a leaked signing secret without breaking live traffic. How do you design the signing protocol and tenant replay?"
  - Signal: Computes `HMAC-SHA256(secret, timestamp + "." + raw_body)` sent in headers (`X-Webhook-Timestamp`, `X-Webhook-Signature`) so receivers reject timestamps older than e.g. 5 minutes and deduplicate by `event_id`; supports dual-signing headers (`v1=<old_sig>, v1=<new_sig>`) during a configurable rotation window; when a tenant triggers a manual replay, generates a fresh timestamp and signature while preserving `event_id` (plus a new `delivery_id`).
- **Tenant outage recovery and 10M-event replay storm (Key Challenge: exponential backoff + DLQ & replay):**
  - Probe: "A major customer's endpoint was down for 6 hours, accumulating 10 million failed events in the DLQ. They fix their server and click 'Replay all failed events'. How do you replay 10M events without knocking their server back offline or starving other tenants?"
  - Signal: Runs replay asynchronously via a separate low-priority replay queue/cursor reading from durable event storage, throttled by the endpoint's configured rate cap and adaptive concurrency/AIMD controller (slowly ramping up while watching latency and `429`/`5xx` rates) rather than blasting all 10M events at once.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens to a single shared FIFO delivery queue and 1,000 synchronous worker threads if just 5 customer endpoints start timing out after 30 seconds."
- **Level 2 (Constraint/Property):** "Unlike internal RPCs, webhook destinations are untrusted external servers you do not control: they can be slow, broken, rate-limited, or malicious. What two protections do you need per endpoint and at the network egress layer?"
- **Level 3 (Conceptual Pivot):** "Decouple durable event ingestion from delivery using tiered fast/slow/retry lanes guarded by per-endpoint rate caps and circuit breakers, route all outbound traffic through an SSRF-hardened isolated egress proxy that pins validated IPs, and persist events + attempts for signed retries and rate-limited DLQ replay."
- **Level 4 (Direct Rescue):** "Persist incoming events durably and fan out per-endpoint delivery tasks to async non-blocking workers partitioned into fast-lane and slow/retry queues. Enforce per-endpoint concurrency limits, token-bucket rate caps, and circuit breakers; schedule exponential backoff with jitter via a delayed retry tier before moving failures to a DLQ; sign every request with `HMAC-SHA256(secret, timestamp + payload)` through a DMZ egress proxy that blocks private/metadata IPs after DNS resolution and disables redirects; and throttle self-service DLQ replays via a separate low-priority lane."

## Optimal Clarifying Questions (Candidate Checklist)

- **Delivery guarantees & ordering:** "Are webhooks at-least-once with idempotent `event_id` deduplication on the receiver side, and is strict FIFO ordering required?" (Default to propose: at-least-once with globally unique `event_id`, best-effort ordering, strict FIFO not required.)
- **Scale & endpoint failure skew:** "What are average and peak delivery rates, how many active tenant endpoints exist, and how slow or unreliable can bad customer endpoints be?" (Default to propose: 30K avg / 100K peak deliveries/sec across 10K endpoints; ~5% slow/broken endpoints hanging up to 10s timeouts.)
- **Retry, DLQ & replay policy:** "What is the retry backoff window, what HTTP status codes retry vs. fail fast, and how long must payloads and logs be retained for self-service replay?" (Default to propose: retry `5xx`/`429`/timeouts with exponential backoff + jitter up to 24-72h then DLQ; fail fast on non-429 `4xx`; 14-day retention.)
- **Security & authentication:** "How do customers verify webhook authenticity (and rotate secrets), and must we defend against SSRF / DNS-rebinding from arbitrary customer URLs?" (Default to propose: HMAC-SHA256 over `timestamp + raw_body` with dual-signing rotation, plus strict SSRF + redirect + DNS-rebinding protection.)
- **Latency & tenant isolation SLOs:** "What is the delivery latency target for healthy tenants, and must broken tenants be strictly isolated from healthy ones?" (Default to propose: < 2s p95 first-attempt delivery for healthy endpoints; zero head-of-line blocking from broken endpoints.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Event & Delivery Throughput:**
  - Unique events published: ~20,000/sec avg (~1.73B/day), ~65,000/sec peak.
  - Deliveries (~1.5 subscribed endpoints/event avg): 30,000/sec avg (~2.59B/day), **100,000/sec peak**.
  - Retries (~10% failure/retry rate): ~3,000 retry deliveries/sec avg (higher during customer outages).
- **Storage Over 14-Day Retention:**
  - Unique event payloads (~3 KB avg): 1.73B/day * 3 KB = 5.18 TB/day raw -> 14 days = 72.6 TB raw -> **~24 TB compressed** (at ~3x JSON compression).
  - Delivery attempt logs (~1.1 attempts/delivery -> ~2.85B attempts/day * 500 B): 1.43 TB/day raw -> 14 days = 20 TB raw -> **~7 TB compressed**.
  - Combined 14-day storage: ~93 TB raw, **~31 TB compressed** (fits cleanly inside the 25-50 TB envelope).
  - Endpoint & subscription config metadata: 10,000 active endpoints * 2 KB = **20 MB** (fits completely in memory on every router and worker!).
- **Outbound Network Bandwidth:**
  - 30,000/sec * ~3.5 KB (headers + JSON body) = 105 MB/sec avg; 100,000/sec * 3.5 KB = **350 MB/sec peak** (~2.8 Gbps).
- **Open Socket Concurrency (Little's Law - Why Async I/O Is Mandatory):**
  - Healthy 95% peak traffic: 95,000/sec * 0.2s avg RTT = 19,000 concurrent TLS sockets.
  - Slow/hanging 5% tail: 5,000/sec * 10s timeout = **50,000 concurrent hung sockets**.
  - Total peak in-flight sockets: **~69,000 concurrent connections** -> synchronous thread-per-request workers collapse immediately, whereas ~70-100 async non-blocking event-loop workers (~1K sockets and ~2-4 GB RAM each) handle it comfortably.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - Internal Event Publish: `POST /internal/v1/events` (`Idempotency-Key`, `{tenant_id, event_type, occurred_at, payload_json}`) -> `{event_id}` (acks only after durable write, RPO = 0).
  - Endpoint Management: `POST /v1/endpoints` (`{tenant_id, url, subscribed_event_types[], rate_limit_rps?}`), `POST /v1/endpoints/{id}/rotate-secret` (adds `secondary_secret` with 24-48h grace window).
  - Observability & Self-Service Replay:
    - `GET /v1/endpoints/{id}/attempts?status=&start_ts=&end_ts=&cursor=` -> recent delivery attempts + HTTP status + truncated response body.
    - `POST /v1/endpoints/{id}/replay` (`{event_ids[] | {start_ts, end_ts, status: FAILED}}`) -> `{replay_job_id}` (async rate-limited replay).
- **Outbound Webhook HTTP Format:**
  - `POST <customer_url>` with headers `X-Webhook-Id: <event_id>`, `X-Delivery-Id: <attempt_id>`, `X-Webhook-Timestamp: <unix_sec>`, `X-Webhook-Signature: v1=<hmac_primary>[,v1=<hmac_secondary>]`, where `hmac = HMAC-SHA256(secret, timestamp + "." + raw_body)`.
- **Storage Choices & Sharding:**
  - **Config DB (PostgreSQL, cached in memory/Redis):** `endpoints` (`endpoint_id, tenant_id, url, active_secret_enc, prev_secret_enc, prev_secret_expires_at, max_rps, max_concurrency, circuit_state, status`) and `subscriptions` (`tenant_id, event_type -> endpoint_ids[]`). Tiny (~20 MB), cached aggressively with pub-sub invalidation.
  - **Durable Event & Attempt Log Store (Time-Partitioned Cassandra / ClickHouse / DynamoDB + S3 payload store):**
    - `events`: PK `(tenant_id, event_id)` -> `event_type, payload_compressed, created_at` (14-day TTL).
    - `delivery_attempts`: PK `(endpoint_id, day_bucket)`, Clustering `(created_at DESC, attempt_id)` -> `event_id, status_code, latency_ms, error_snippet, next_retry_at, dlq_flag`. Partitioning by `(endpoint_id, day_bucket)` serves tenant debugging UI and time-range DLQ replays cleanly and expires 14-day partitions in O(1).
  - **Delivery Queues (Multi-Lane Kafka / Partitioned Queue + Redis Endpoint State):**
    - Separate **Fast Lane** (healthy endpoints), **Slow/Retry Lane** (tiered delay topics or time-bucketed retry scheduler for 10s -> 1m -> 5m -> 30m -> 2h -> 12h backoff), and **Low-Priority Replay Lane** (bulk DLQ replays) so degraded/replaying tenants never delay healthy tenants.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Internal Services (20K events/s avg, 65K peak)
       |  POST /internal/v1/events
       v
  +------------------+     Sync Durable Write     +--------------------+
  | Event Ingest API |--------------------------->| Event Store +      |
  | (Fan-out Router) |   (10K endpoint config     | Durable Ingest Log |
  +--------+---------+    cached in RAM)          +---------+----------+
           |                                                |
           | Route healthy -> Fast Lane                     | Bulk DLQ Replay
           | Route degraded -> Slow/Retry Lane              v (Low Priority)
           v                                      +---------+----------+
  +--------+----------------------------------+   | Replay Worker      |
  | Tiered Delivery Queues                    |<--| (AIMD Rate-Capped) |
  | [Fast Lane]  [Delayed Retry Tier]  [DLQ]  |   +--------------------+
  +--------+----------------------------------+
           |  Per-endpoint concurrency & rate cap (Redis/local token bucket)
           v
  +--------+----------------------------------+
  | Async Non-Blocking Delivery Workers       | (Sign HMAC-SHA256,
  | (Circuit Breaker per endpoint, 10s TO)    |  write attempt logs)
  +--------+----------------------------------+
           |  HTTP POST (Internal VPC -> Isolated DMZ)
           v
  +--------+----------------------------------+
  | Hardened DMZ Egress Proxy (Zero VPC Peer) | (Resolve DNS once, block
  | (Pin Validated Public IP + No Redirects)  |  RFC1918/169.254.169.254)
  +--------+----------------------------------+
           |  HTTPS POST (TLS 1.2+, 350 MB/s peak)
           v
  External Customer Webhook Endpoints (10,000 endpoints)
```

- **Event Ingest & Delivery Path (Write Path):**
  1. Internal service posts an event to the Ingest API; Ingest writes the event durably to the Event Store + Kafka ingest log before returning `202 Accepted` (RPO = 0).
  2. Fan-out Router looks up subscribed `endpoint_ids` in its in-memory config cache (~20 MB) and emits one lightweight delivery task `{event_id, endpoint_id, attempt=1}` per subscription (storing payload once in Event Store or passing inline if <= 8 KB).
  3. Tasks for healthy endpoints enter the **Fast Lane**; tasks for endpoints whose circuit breaker is `OPEN` go straight to the **Delayed Retry / Slow Lane** so they never touch Fast Lane workers.
  4. Async Delivery Workers check per-endpoint in-flight concurrency caps and token-bucket rate limits (honoring `Retry-After` on `429`), compute `HMAC-SHA256(secret, timestamp + "." + raw_body)` (dual-signing if rotation is active), and dispatch through the isolated **DMZ Egress Proxy** with a 10s hard timeout and redirects disabled.
  5. On `2xx`, worker logs success asynchronously to `delivery_attempts`. On `5xx`/`429`/timeout, worker updates the endpoint's sliding-window circuit breaker and schedules attempt `N+1` into the Delayed Retry Tier with exponential backoff + full jitter (up to 15 attempts / 72h), moving exhausted deliveries to the DLQ. Non-retryable `4xx` fails immediately.
- **Debugging & Replay Path (Read + Replay Path):**
  1. Tenant queries `GET /v1/endpoints/{id}/attempts`, hitting the `(endpoint_id, day_bucket)` partition of `delivery_attempts` for fast reverse-chronological inspection.
  2. When a tenant clicks "Replay failed events", a Replay Job streams matching `event_id`s from `delivery_attempts`/DLQ into the separate **Low-Priority Replay Lane**, paced by an AIMD / token-bucket throttle per endpoint (generating fresh timestamps and HMAC signatures while preserving original `event_id` so the customer deduplicates safely).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Zero Head-of-Line Blocking From Broken Tenants:** With 10K endpoints, creating 10K dedicated Kafka clusters is unmanageable, while one shared FIFO queue lets a single 10s-timeout tenant stall all 9,999 healthy tenants. The winning design combines: (a) non-blocking async I/O workers so hung sockets never pin OS threads, (b) strict per-endpoint concurrency caps + token-bucket rate limits (excess tasks for a capped endpoint are immediately deferred to the delay tier instead of blocking the worker), and (c) per-endpoint circuit breakers that trip after sustained errors/timeouts, shunting that endpoint's traffic onto the Slow/Retry lane while sending periodic half-open probes until recovery.
- **Core Bottleneck 2 - Bulletproof SSRF & DNS-Rebinding Defense:** Validating URLs only at registration time is defeated by `TTL=0` DNS rebinding (`evil.com` resolves to public IP at check time, then `169.254.169.254` at connect time) or HTTP `302` redirects to `http://127.0.0.1`. Defense-in-depth requires: (a) placing Egress Proxies in a physically/network-isolated DMZ VPC with zero peering to internal subnets and cloud IMDS blocked at the host firewall, (b) a custom dialer inside the proxy that resolves DNS once, rejects any IP in private/loopback/link-local/carrier-grade-NAT/IPv6-mapped ranges, and dials that exact validated IP directly (setting TLS SNI and `Host` header manually so DNS is never re-resolved), and (c) disabling automatic HTTP redirect following.
- **Core Bottleneck 3 - Replay Attacks, Zero-Downtime Secret Rotation & 10M-Event Replay Storms:** Signing `timestamp + "." + raw_body` (not just body) prevents captured requests from being replayed hours later (receivers reject timestamps > 5 min old and deduplicate by `event_id`). During secret rotation, workers emit both `v1=<old_sig>` and `v1=<new_sig>` in the signature header until the customer swaps keys. For 10M-event DLQ replays, running an async cursor through a low-priority lane with adaptive AIMD concurrency control (ramping up smoothly on `2xx`, halving rate on `429`/`5xx`) prevents knocking the customer's freshly recovered server back offline.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Tenant-authored serverless JS/JQ payload transformation sandboxes or bi-directional synchronous webhook RPC responses.
  - Strict global FIFO ordering across all retries for an endpoint (turns every transient failure into complete head-of-line stalling; explicitly confirm FIFO is out of scope).
  - Multi-region active-active webhook delivery deduplication across continents or full billing/metering ledgers.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Uses Little's Law to expose the ~70K concurrent socket problem under slow endpoints and combines async non-blocking workers + tiered Fast/Slow/Replay lanes + per-endpoint concurrency caps & circuit breakers to eliminate noisy-neighbor head-of-line blocking.
  - Solves SSRF, DNS rebinding, and `302` redirect bypasses cleanly (isolated DMZ egress proxy, resolve-validate-pin single dial, private/IMDS CIDR deny-list, no redirects).
  - Designs complete HMAC signing with timestamp replay protection, dual-signature secret rotation, exponential backoff with jitter + DLQ, and rate-limited/AIMD async bulk replay.
  - Separates tiny in-memory endpoint config (~20 MB) from time-partitioned 14-day event/attempt storage (~31 TB compressed) for fast debugging and O(1) TTL cleanup.
- **Lean No Hire signals:**
  - Puts all 10K tenants in a single FIFO queue consumed by synchronous blocking HTTP worker threads with no per-endpoint limits or circuit breakers.
  - Validates destination URLs only once at registration time (vulnerable to DNS rebinding and HTTP redirects) or sends outbound customer HTTP requests directly from inside the core internal VPC.
  - Signs only the raw payload without a timestamp (vulnerable to replay attacks) or forgets zero-downtime secret rotation and idempotent `event_id`s.
  - Replays 10M DLQ events by dumping them all back into the main delivery queue at full speed, DDoSing both the customer and the fast lane.
