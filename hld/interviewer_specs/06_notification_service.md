# 06 - Notification Service - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/06 - Notification Service.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Internal API for enqueuing single or bulk notifications across mobile Push, SMS, and Email; priority isolation across critical (OTP/security), transactional, and marketing traffic; evaluating per-user opt-out preferences, quiet hours, and anti-spam frequency caps before dispatch; rendering localized templates and dispatching through pluggable third-party providers with retries and fallback; and logging notification lifecycle status (accepted, throttled, sent, delivered, bounced/failed).
- **Out of scope:** Building our own mobile OS push infrastructure, cellular SMS carrier network, or SMTP MTA fleet; rich marketing campaign builder UI and A/B testing analytics; in-app chat/inbox feed UI; and user account/authentication management.

## Opening Prompt (Given Upfront)

Design a centralized multi-channel notification platform used by internal microservices to deliver mobile push notifications, SMS messages, and emails reliably without spamming users.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Notification priority tiers:** Three priority tiers exist: P0 Critical (2FA/OTP codes, security alerts), P1 Transactional (order receipts, password confirmations, shipping updates), and P2 Bulk/Marketing (promotions, breaking-news blasts). Critical traffic must never be delayed by marketing campaigns.
  - **Delivery guarantee & retry expiry:** At-least-once delivery with caller-supplied idempotency keys and deduplication so transient retries avoid sending users duplicate SMS/emails/pushes. Best-effort alone is insufficient for P0/P1. Time-sensitive P0 messages (e.g., OTPs with a 2-5 min TTL) must abort retries once expired rather than delivering stale codes late; P1/P2 retry with exponential backoff up to hours before routing to a dead-letter queue.
  - **User preferences, quiet hours, and frequency caps:** All three are in scope. Honor per-user, per-channel opt-outs (e.g., opt out of marketing email but still allow security SMS), local-timezone quiet hours (deferring non-critical marketing/low-priority messages until quiet hours end, while P0 OTP/security bypasses quiet hours), and per-day frequency caps (e.g., max 3 marketing notifications per user per day; slight approximate overshoot of 1 extra notification under rare concurrent bursts is acceptable).
  - **Third-party providers and fallback:** Must integrate with pluggable third-party vendors (APNs/FCM for Push, Twilio/Vonage-style vendors for SMS, SendGrid/SES-style vendors for Email) with automatic failover to a secondary vendor for SMS/Email when a primary provider degrades or rate-limits us.
  - **Delivery tracking, templates, and scheduled campaigns:** Lifecycle status tracking (`accepted`, `throttled`, `sent`, `delivered`, `bounced/failed`) via vendor webhooks/callbacks and localized template rendering are in scope. Full marketing campaign authoring UI and complex recurring schedules are out of scope (supporting a simple optional `deliver_at` timestamp for deferred/quiet-hour dispatch is sufficient).
- **Scale, Traffic & Payload Numbers**
  - **Daily and burst volume:** 500M notifications/day (~6K notifications/s avg across all channels; roughly ~70% Push, ~25% Email, ~5% SMS), with breaking-news or marketing bursts up to 500K notifications/s.
  - **Payload and storage assumptions:** Average notification request/rendered payload ~1-2 KB -> ~500 GB-1 TB/day of raw delivery logs (~15-30 TB for 30-day audit retention). ~100M active user preference profiles (~500 bytes each -> ~50 GB total); ~5K-10K reusable templates (~50 MB total).
  - **Retention:** Keep delivery lifecycle audit logs queryable for 30-90 days; maintain suppression lists (bounced emails, invalid/uninstalled device tokens) persistently until refreshed.
- **Non-Functional SLOs & Consistency**
  - **Latency:** <5s p99 end-to-end dispatch for P0 critical OTP/security alerts; <30s p99 for P1 transactional messages; several minutes acceptable for P2 bulk marketing blasts.
  - **Reliability & isolation:** At-least-once delivery with deduplication; strict isolation so a 10M-user marketing blast never stalls P0/P1 traffic.
  - **Availability:** 99.99% ingestion availability for internal callers (enqueue must succeed even if a downstream third-party vendor is temporarily down).
  - **Consistency:** Opt-out changes and bounce/unsubscribe suppressions should take effect within seconds; preference reads can tolerate brief caching (seconds) except for immediate compliance opt-outs.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global user base across all timezones (matters for quiet-hour calculation and regional SMS/email provider compliance); internal callers run in our primary cloud regions.
  - **Clients:** Internal backend microservices calling an HTTP/gRPC notification API (plus vendor webhook callbacks for delivery/bounce receipts).
  - **Out of scope:** Operating custom telecom/SMTP gateways, marketing campaign UI/segmentation studio, billing/cost accounting dashboards, and user registration flows.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Queueing and priority isolation:** Dedicated message queues/topics per `(channel, priority)` (e.g., Kafka vs. SQS/RabbitMQ) vs. a single priority-tagged queue -> Ask how each prevents head-of-line blocking during a 500K/s marketing burst and scales worker pools independently.
- **Deduplication and rate-cap state store:** Distributed in-memory cache/store with TTL vs. relational DB unique constraints -> Ask how each handles 500K/s burst checks, TTL expiry, and crash recovery without duplicate sends.
- **Deferred / quiet-hour scheduling mechanism:** Delayed-delivery queue vs. time-bucketed DB poller vs. dedicated scheduler service -> Ask how each handles millions of messages waking up simultaneously at 8:00 AM in a major timezone.
- **Template rendering placement:** Render at ingestion API vs. render inside channel dispatch workers -> Ask how each impacts ingestion latency, queue payload size, and bulk campaign fan-out efficiency.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Priority isolation under a 10M-user marketing blast:** Marketing launches a 10M-user promo at 500K/s while users request 2FA login SMS codes. Probe every shared bottleneck (API gateway, preference DB, queue, worker pool, vendor rate limits) to verify P0 stays under 5s p99.
- **Wrench 1 - Third-party vendor timeout and duplicate SMS risk:** Twilio accepts an SMS request and sends the text, but times out before returning HTTP 200 to our dispatch worker. Probe how retries interact with provider idempotency, how we avoid texting the user 5 identical OTP codes, and when we route to a dead-letter queue (DLQ) or fail over to a secondary SMS provider.
- **Wrench 2 - Mass 8:00 AM quiet-hour wake-up and provider rate limits:** 5M marketing notifications deferred overnight in US Eastern Time all become eligible at 8:00 AM, far exceeding SendGrid/FCM rate limits. Probe how they smooth/pace dispatch (token-bucket per provider, jittered release) and protect provider reputation by suppressing hard-bounced emails and uninstalled device tokens.
- **Preference, quiet-hour, and frequency-cap evaluation at 500K/s:** Probe how the system checks opt-outs, user timezone quiet hours, and rolling 24-hour frequency caps at 500K/s without melting the user-profile database.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens to a 2FA SMS code if it enters the same queue right behind 10M marketing notifications, or trace what happens if a vendor sends the SMS but the HTTP response times out.
- **Level 2 (Constraint/Property):** Ingestion bursts hit 500K/s while third-party providers enforce strict rate limits and occasionally hang; critical P0 latency (<5s) cannot share queues or worker threads with P2 bulk traffic.
- **Level 3 (Conceptual Pivot):** Decouple fast ingestion/validation from channel-and-priority-isolated queues and worker pools, cache user preferences/frequency caps with atomic counters, and wrap vendor calls in circuit breakers with provider failover and DLQs.
- **Level 4 (Direct Rescue):** Put a stateless Notification API in front of separate queues per `(priority, channel)` so P0 OTP workers never contend with P2 marketing; deduplicate on `idempotency_key` in a fast store before dispatch; check cached preferences, quiet hours (deferring non-P0 to a time-bucketed scheduler), and per-user frequency caps; and dispatch via rate-limited channel workers with exponential backoff, secondary vendor failover, DLQs, and bounce/token-invalidation webhook handlers.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Priority tiers and latency SLOs:** "Do we need separate latency guarantees for critical OTP/security alerts versus transactional receipts and bulk marketing blasts?" (Default to propose: three tiers - P0 Critical <5s p99, P1 Transactional <30s p99, P2 Bulk minutes - with strict isolation so marketing never delays P0.)
2. **Delivery semantics and duplicate prevention:** "Is at-least-once delivery with idempotency deduplication required, and how should expired OTP retries behave?" (Default to propose: at-least-once with caller `idempotency_key` dedup, aborting P0 retries past TTL.)
3. **User controls (opt-outs, quiet hours, frequency caps):** "Must we enforce per-channel opt-outs, local-timezone quiet hours, and daily anti-spam caps before sending?" (Default to propose: yes for all three, with P0 OTP/security bypassing quiet hours and marketing caps.)
4. **Volume, channel mix, and burstiness:** "What daily volume, Push/Email/SMS breakdown, and peak burst rate should we size for?" (Default to propose: 500M/day avg ~6K/s across ~70% Push, 25% Email, 5% SMS, with bursts up to 500K/s.)
5. **Third-party providers and lifecycle tracking:** "Are we dispatching through external providers with failover and tracking delivery/bounce webhooks?" (Default to propose: pluggable Push/SMS/Email vendors with secondary failover for SMS/Email, webhook status logging, and suppression lists.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Average QPS:** 500M notifications/day / 86,400 s = ~5,787 (~6K notifications/s avg):
  - Push (~70%): ~350M/day (~4.2K/s avg).
  - Email (~25%): ~125M/day (~1.5K/s avg).
  - SMS (~5%): ~25M/day (~300/s avg).
- **Peak burst QPS:** Up to 500K notifications/s during breaking-news or marketing blasts (~85x avg).
- **Storage:**
  - Delivery audit logs (30-90 day retention): 500M/day x 1-2 KB = ~500 GB - 1 TB/day raw -> ~15-30 TB for 30 days (~45-90 TB for 90 days before replication/compression).
  - User preference & suppression profiles: 100M active users x ~500 B = ~50 GB total.
  - Reusable templates: 5K-10K templates = ~50 MB total (fits entirely in worker local memory).
- **Bandwidth:**
  - Average: 6K/s x 2 KB = ~12 MB/s (~96 Mbps).
  - Burst: 500K/s x 2 KB = ~1 GB/s (~8 Gbps) internal ingestion/queue bandwidth.
- **Hot cache RAM:**
  - User preferences + opt-out/suppression cache: ~50 GB raw (~75 GB with Redis overhead) -> fits cleanly in a small replicated Redis cluster.
  - 24h idempotency dedup & daily frequency-cap counters: 500M keys/day x ~64 B = ~32 GB RAM (TTL = 24-48h).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Internal APIs (HTTP/gRPC):**
  - `POST /v1/notifications` (`{idempotency_key, user_id, channel, priority: P0|P1|P2, template_id, template_vars, deliver_at?, expires_at?}`) -> `202 Accepted` `{notification_id, status: "ACCEPTED"}` (or returns existing `notification_id` if `idempotency_key` already seen).
  - `POST /v1/notifications/bulk` (campaign batch referencing `segment_id` or `user_ids[]`, `priority: P2`, `template_id`) -> `202 Accepted` `{batch_id}` (expanded asynchronously by campaign fan-out workers so ingestion stays fast).
  - `PUT /v1/users/{user_id}/preferences` -> updates channel opt-outs, timezone, and quiet-hour window (synchronously invalidates preference cache).
  - `POST /webhooks/{provider}` -> ingests async delivery, bounce, spam-complaint, and invalid-device-token callbacks.
- **Storage choices & rationale:**
  - **Queue / Bus:** Kafka (or separate SQS queues) with **physically isolated topics/queues per `(priority, channel)`** (e.g., `notif.p0.sms`, `notif.p0.push`, `notif.p1.email`, `notif.p2.push`) so P2 bursts can never cause head-of-line blocking on P0.
  - **User Preferences & Suppression Store:** Sharded relational DB or DynamoDB (50 GB total, low write rate, strong consistency for immediate opt-out compliance) fronted by Redis cache (read-through + write-through invalidation).
  - **Dedup & Frequency Caps:** Sharded Redis Cluster (`SETNX dedup:{idempotency_key} EX 86400` and atomic `INCR`/`EXPIRE` on `cap:{user_id}:{category}:{yyyy-mm-dd}`).
  - **Delivery Audit Logs:** Wide-column NoSQL (Cassandra/DynamoDB) or partitioned time-series table keyed by `(notification_id)` + GSI `(user_id, created_at DESC)` with 30-90 day TTL.
  - **Deferred / Quiet-Hour Scheduler:** Time-bucketed DB table (`Partition Key = bucket_minute_ts + shard_id`, `Clustering Key = deliver_at, notification_id`) polled per minute by scheduler workers with paced release.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Internal Microservices]
             |
             v
  [Stateless Notification API] --(1) Dedup check--> [Redis: Dedup / Prefs / Caps]
             |
             +--(2) Route by (priority, channel) to ISOLATED queues
             |
             +--> [P0 Queues: sms / push / email] --> [Dedicated P0 Workers]
             +--> [P1 Queues: sms / push / email] --> [P1 Workers]
             +--> [P2 Queues: sms / push / email] --> [P2 Workers (Paced)]
                                                          |
                +-----------------------------------------+
                | (3) Check Prefs, Suppression, Quiet Hrs, Freq Cap, Render Template
                |
                +--(if quiet hours & non-P0)--> [Deferred Time-Bucket Store]
                |                                  (re-enqueues w/ jitter at wake-up)
                v
  [Provider Adapter + Per-Vendor Token Bucket + Circuit Breaker]
      |                    |                    |
      v                    v                    v
  [APNs / FCM]     [Twilio -> Vonage]    [SendGrid -> SES]
      |                    |                    |
      +--------------------+--------------------+
                           | (async delivery / bounce / invalid token webhooks)
                           v
                  [Webhook Ingestor] --> [Audit Log DB & Suppression List]
```

- **Send / dispatch path:**
  1. Caller sends `POST /v1/notifications` with `idempotency_key`. API validates schema, executes atomic `SETNX dedup:{idempotency_key}` in Redis (returning `202` with cached ID on duplicate), persists initial `ACCEPTED` audit record asynchronously, publishes to the isolated `(priority, channel)` queue, and returns `202 Accepted` immediately (99.99% ingestion availability even if vendors are down).
  2. Dedicated channel+priority worker consumes the message, checks `expires_at` (dropping expired P0 OTPs), and reads cached user preferences + suppression list (hard-bounced emails / uninstalled push tokens).
  3. If opted out or suppressed, log `THROTTLED/SUPPRESSED` and ACK. If non-P0 and inside the user's local quiet hours, write to the **Deferred Scheduler** with a jittered wake-up time (`quiet_end + random(0, 15 min)`) and ACK.
  4. For marketing/P2, atomically check-and-increment `cap:{user_id}:{category}:{day}` in Redis; drop if cap exceeded.
  5. Render template from local worker cache (keeping queue payloads tiny: template ID + JSON vars instead of rendered HTML).
  6. Acquire a permit from the per-provider token-bucket rate limiter and call the primary vendor adapter passing `notification_id` as the vendor's idempotency/request ID. Update audit log to `SENT`.
- **Retry, failover, and webhook feedback path:**
  1. On retryable 5xx/429/timeout from primary vendor, exponential backoff retries (within `expires_at`); if primary vendor's circuit breaker opens (e.g., error rate >20% over 30s), automatically route SMS/Email to the secondary vendor. Exhausted messages move to a DLQ for alerting/replay.
  2. Vendor webhooks hit `/webhooks/{provider}`, updating audit status to `DELIVERED` or `BOUNCED`, and immediately adding hard-bounced emails or unregistered APNs/FCM tokens to the Suppression List to protect sender reputation.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Priority isolation during a 500K/s marketing blast:** Every shared layer must isolate P0 from P2: separate API rate-limit pools (reserve capacity for P0), physically separate queues/topics per `(priority, channel)`, separate worker auto-scaling pools, and **separate vendor sub-accounts / API keys** (so a P2 marketing burst exhausting SendGrid/Twilio quotas never throttles P0 OTPs).
- **Core Bottleneck 2 - Vendor timeout and duplicate SMS hazard:** Twilio sends the SMS but times out before returning HTTP 200. Mitigate in two layers: (a) pass a deterministic provider-side idempotency token when supported; (b) record a durable `DISPATCH_ATTEMPTED` state before calling the vendor, and for P0 SMS use short tight timeouts + bounded retries with explicit expiry (`expires_at`) rather than blind infinite retries; fail over to secondary vendor only on confirmed pre-send errors (503/connect timeout) or tripped circuit breaker rather than ambiguous post-write read timeouts whenever possible.
- **Core Bottleneck 3 - 8:00 AM quiet-hour wake-up thundering herd:** 5M deferred US-East notifications waking at 08:00:00 crush vendor rate limits. Solve by (a) adding **deterministic per-user jitter** (e.g., spread wake-up over 08:00-08:30 via `hash(user_id) % 30 min`) when writing to time buckets; (b) pacing scheduler re-enqueue into the P2 queue; and (c) enforcing per-vendor token-bucket rate limiters inside P2 workers.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not build custom SMTP mail servers or telecom SMPP carrier integrations, do not design a drag-and-drop marketing segmentation/A/B-test studio, and do not try to guarantee strict mathematical exactly-once delivery across uncooperative third-party networks (at-least-once + idempotency key + bounded retry is the real-world standard).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Enforces end-to-end priority isolation across queues, worker pools, AND vendor rate-limit budgets so a 500K/s P2 blast never threatens P0 <5s p99.
  - Renders templates in workers (not ingestion), caches 50 GB user preferences + 24h dedup/frequency-cap keys in Redis, and handles hard-bounce/invalid-token webhooks via a suppression list.
  - Reasons cleanly through ambiguous vendor timeouts, secondary provider failover with circuit breakers, P0 OTP expiration, and jittered wake-up for the 8:00 AM quiet-hour spike.
- **Lean No Hire signals:**
  - Puts P0 OTPs and P2 marketing into one shared queue or calls third-party providers synchronously inside the ingestion API.
  - Queries the primary user-profile SQL database directly at 500K/s for preferences/frequency caps, or has no deduplication on retries.
  - Ignores vendor rate limits, provider failover, or the 8:00 AM quiet-hour thundering herd when probed.
