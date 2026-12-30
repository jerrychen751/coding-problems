# 01 - URL Shortener - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/01 - URL Shortener.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Creating short URLs for valid long URLs (with optional custom alias and optional TTL expiration), redirecting `GET /{short_code}` to the original destination (returning 404 for unknown, disabled, or expired codes), deleting or disabling an existing link, and recording basic asynchronous click counts without slowing down redirects.
- **Out of scope:** User account signup/billing flows, rich analytics dashboards (per-country, referrer, or device breakdowns), link preview cards, custom branded domains, and deep ML phishing classification pipelines (mention a hook for abuse checks only).

## Opening Prompt (Given Upfront)

Design a global URL shortening service like Bitly or TinyURL where users submit long URLs and receive compact short links that redirect visitors to the original destination.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Duplicate long URLs:** Generate a distinct short code on each creation request rather than deduplicating to a shared code, so independent callers can track clicks, set TTLs, or disable their own links without affecting others.
  - **Custom aliases and expiration:** Both are in scope. Users may optionally supply a custom URL-safe alias (3-32 characters from `A-Z`, `a-z`, `0-9`, `-`, `_`; rejected with 409 Conflict if already taken) and an optional expiration timestamp/TTL (default retention 5 years if omitted).
  - **Redirect behavior and click tracking (301 vs. 302):** Product requires accurate total click counts across repeat visits and wants disabled or expired links to stop redirecting promptly; leave the HTTP status code choice (301 vs. 302) and browser-caching tradeoff to the candidate.
  - **Analytics granularity:** Total click count per short link only (eventual accuracy within 1-5 minutes is fine). Per-country, referrer, device, and time-series dashboards are out of scope.
  - **Link deletion/disabling:** Link owners or admins can disable/delete an active short code, after which redirects return 404 (or 410) globally within 60 seconds.
  - **Accounts, rate limiting, and malicious-link scanning:** Assume authenticated callers pass an API key or user ID for ownership and basic creation rate limiting (exact auth flow out of scope). Basic URL validation (valid `http`/`https` scheme, length <= 2,048 chars) and a lightweight denylist/safe-browsing hook on creation are nice to note, but building an anti-abuse engine is out of scope.
- **Scale, Traffic & Payload Numbers**
  - **Write volume:** 100M new URLs/month (~40 writes/s avg, ~200 writes/s peak).
  - **Read volume:** 10B redirects/month (100:1 read:write ratio; ~4,000 reads/s avg, ~20,000 reads/s peak; viral hot-link spikes can reach 100K reads/s on a single code).
  - **Retention and total active links:** 5-year retention window (~6B active URLs stored over 5 years).
  - **Short-code format:** Up to 7-8 URL-safe alphanumeric characters (`A-Z`, `a-z`, `0-9`), non-predictable enough that competitors cannot trivially enumerate sequential links.
  - **Payload and storage assumptions:** Long URLs up to 2,048 characters; average record ~500 bytes (short code, long URL, owner ID, timestamps, status) -> ~3 TB raw data over 5 years before indexes and replication. Traffic is heavily skewed (top ~1-5% of links drive the majority of redirects).
- **Non-Functional SLOs & Consistency**
  - **Latency:** <20ms p99 for redirects; <150ms p99 for link creation.
  - **Availability & failure behavior:** 99.99% for redirects; prioritize redirect availability over analytics freshness. If the click-tracking pipeline is down or lagging, redirects must still succeed normally (buffer or drop click events rather than failing `GET /{short_code}`).
  - **Consistency:** Newly created links must be immediately resolvable (read-your-writes for creation). Click counts and link-disable cache propagation can be eventually consistent (seconds to a few minutes).
  - **Durability:** Created active mappings must not be lost across single-node or single-AZ failures.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global user base (North America, Europe, APAC) with low-latency redirects worldwide; link creation can route to a regional or primary write tier.
  - **Clients:** Standard web browsers, mobile apps, and external API callers over HTTPS.
  - **Out of scope:** Billing, user management/OAuth, custom vanity domains, rich BI dashboards, and full phishing ML pipelines.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Short-code generation strategy:** Counter/range allocator (Base62 + obfuscation) vs. random generation with collision retry vs. pre-generated Key Generation Service (KGS) vs. hash truncation -> Ask how each handles collisions, DB round-trips, horizontal scaling, and predictability.
- **Primary database choice:** Relational DB (sharded SQL) vs. distributed key-value/NoSQL store -> Ask how their choice fits a simple key-value lookup pattern, 6B rows, unique custom-alias enforcement, and multi-region reads.
- **HTTP 301 vs. 302 redirects:** Permanent browser-cached redirect vs. temporary server-hit redirect -> Ask how each impacts origin load, click-count accuracy, and the ability to disable or expire links early.
- **Click-analytics ingestion path:** Synchronous DB increment vs. in-memory batch aggregation vs. async event stream -> Ask what happens to the <20ms p99 redirect budget and hot-link contention under each option.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Short-code generation without SPOFs or predictable enumeration:** Probe how their ID generator avoids collisions across multiple write nodes, survives a generator crash without duplicate codes, and prevents scraping sequential links.
- **Wrench 1 - Viral celebrity link (100K redirects/s in one region):** A single short link goes viral on social media and spikes to 100K redirects/s from one region. Ask what breaks first (hot cache shard, NIC, analytics write lock) and how they protect the system without slowing down other links.
- **Wrench 2 - Cache miss storm on invalid codes (cache penetration):** A botnet floods `GET /{random_7_char}` with 50K/s of non-existent short codes. Probe how they prevent every miss from hammering the primary database (negative caching, bloom filter, edge rate limiting) and how they handle a newly created custom alias colliding with a negatively cached key.
- **Expiration, abuse takedown, and multi-region reads:** Probe how expired links are both blocked on read and reclaimed from storage over 5 years, how an emergency phishing takedown propagates to global edge/cache tiers, and how multi-region read replicas handle write propagation lag.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens on every redirect if a link gets 100K hits/s, or trace how many keys you need over 5 years versus your short-code character space.
- **Level 2 (Constraint/Property):** Redirects outnumber writes 100:1 and must stay under 20ms p99, whereas click counts and storage cleanup do not need to finish before the HTTP response leaves.
- **Level 3 (Conceptual Pivot):** Decouple the read redirect path (edge/cache-first lookup with async click emission) from write-side key allocation and background expiration cleanup.
- **Level 4 (Direct Rescue):** Use pre-allocated non-overlapping ID ranges (or a KGS) encoded in Base62 for collision-free writes, put a distributed cache (with local L1 cache for hot keys and short-TTL negative caching for misses) in front of a partitioned key-value store, return 302 for tracked links, and emit click events asynchronously to a queue/aggregator.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Duplicate long URLs and custom aliases:** "Should submitting the same long URL twice return the same short link or a new one, and do we support user-chosen custom aliases and link expiration?" (Default to propose: distinct short codes per request so owners control TTL/deletion/clicks independently, plus optional custom aliases and optional TTL with 5-year default.)
2. **Traffic scale and read/write ratio:** "What read and write volume should we size for, and how long do links stay active?" (Default to propose: read-heavy ~100:1, ~100M new URLs/month and ~10B redirects/month over a 5-year retention window.)
3. **Redirect semantics and click analytics:** "Do we need accurate click counts and fast link disabling, and what analytics granularity is in scope?" (Default to propose: total click count only with eventual consistency over a few minutes, which pushes us toward HTTP 302 rather than browser-cached 301.)
4. **Short-code format and predictability:** "Is there a maximum short-code length, and must codes be hard to enumerate sequentially?" (Default to propose: 7-8 alphanumeric Base62 characters, non-sequential/obfuscated so scrapers cannot walk IDs.)
5. **Latency, availability, and consistency targets:** "What p99 latency and availability SLOs apply to redirects vs. creation, and must newly created links resolve immediately?" (Default to propose: <20ms p99 and 99.99% availability on redirects, immediate read-your-writes on creation, eventual propagation on deletes and click counts.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Write QPS:** 100M new URLs/month / 2,592,000 s/month = ~39 (~40 writes/s avg); at 5x peak = ~200 writes/s peak.
- **Read QPS:** 10B redirects/month / 2,592,000 s/month = ~3,858 (~4,000 reads/s avg); at 5x peak = ~20,000 reads/s peak (single viral hot link can burst to 100K reads/s in one region).
- **Short-code keyspace:** 7-char Base62 (`[0-9a-zA-Z]`) gives `62^7 = 3.52 trillion` unique codes, covering 6B links over 5 years at <0.2% capacity (8 chars gives `218 trillion`).
- **Storage (5-year retention):** 100M/month x 60 months = 6B active links. At ~500 bytes/record -> 3.0 TB raw data; with 3x replication and index overhead (~1.3x) -> ~12 TB total DB storage.
- **Bandwidth:**
  - Write ingress: 40/s x 500 B = ~20 KB/s avg (~100 KB/s peak).
  - Read egress: 4,000/s x 500 B (HTTP 302 + `Location` header) = ~2 MB/s (~16 Mbps) avg; 20,000/s x 500 B = ~10 MB/s (~80 Mbps) peak (100K/s viral spike = ~50 MB/s / ~400 Mbps).
- **Hot working-set cache RAM:** Top 1% of 6B links = 60M links x 500 B = ~30 GB raw (~50 GB with cache overhead); top 5% = 300M links x 500 B = ~150 GB raw (~220 GB with overhead). Fits comfortably in a 4-8 node regional Redis cluster (64 GB RAM/node).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTP APIs:**
  - `POST /api/v1/urls` (headers: `Authorization` / API key; body: `{long_url, custom_alias?, expires_at?}`) -> `201 Created` `{short_code, short_url, expires_at}` (or `409 Conflict` if `custom_alias` already exists, `400 Bad Request` on invalid scheme/length > 2,048).
  - `GET /{short_code}` -> `302 Found` with `Location: <long_url>` and `Cache-Control: private, max-age=0, no-store` (or `404 Not Found` / `410 Gone` if missing, disabled, or expired).
  - `DELETE /api/v1/urls/{short_code}` (owner/admin auth) -> `204 No Content` (soft-disables record and broadcasts cache invalidation).
  - `GET /api/v1/urls/{short_code}/stats` -> `200 OK` `{short_code, total_clicks, status, expires_at}`.
- **Primary database choice & rationale:** Partitioned distributed key-value / wide-column store (e.g., DynamoDB or Cassandra, or hash-sharded Postgres) keyed directly on `short_code`. Access pattern is 99% point lookups by `short_code` with no multi-table joins, 6B rows (~12 TB replicated) fits cleanly across 8-16 shards, and conditional writes (`attribute_not_exists(short_code)`) enforce custom-alias uniqueness atomically without distributed locks.
- **Data model & keys:**
  - `urls` table: Partition Key = `short_code` (VARCHAR(32)); columns = `long_url` (VARCHAR(2048)), `owner_id`, `created_at`, `expires_at`, `status` (`ACTIVE` | `DISABLED`), `is_custom`. No cross-shard lookup needed on the read path.
  - Secondary index (optional, only for owner portal/listing): GSI on `(owner_id, created_at DESC)` if owners list their links; expiration cleanup uses native table TTL or a time-bucketed background sweeper (`expires_at_day` partition).
  - `url_click_counts` table (separate from `urls` to isolate write churn): Partition Key = `short_code`, column = `total_clicks` (BIGINT), updated in periodic batches by analytics consumers.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Client / Browser]
          |
          v
  [Global DNS / Edge CDN + Rate Limiter]
          |
          +-------------------------------+
          | (Read: GET /{short_code})     | (Write: POST / DELETE)
          v                               v
  [Redirect Service + Tiny L1 Cache]    [URL Write Service]
      |         |            |             |         |
      | (miss)  | (async)    | (hit)       |         v
      v         v            |             |   [Range Allocator / KGS]
  [Regional   [Kafka / SQS   |             |     (e.g., ZooKeeper/etcd
   Redis]      Click Topic]  |             |      100K-ID leases)
      |            |         |             v
      | (miss)     v         |      [Primary KV Store (urls)]
      v       [Aggregator]   |        (replicated globally)
  [Regional Read Replica]    |             |
      |            |         |             | (on DELETE/takedown)
      v            v         |             v
  [urls DB]  [url_click_     |      [Cache Invalidation Pub/Sub]
              counts DB]     |
```

- **Write path (`POST /api/v1/urls`):**
  1. Validate `long_url` (scheme, length <= 2,048) and run lightweight denylist/safe-browsing check.
  2. If `custom_alias` is omitted, pop the next integer from this app server's in-memory pre-allocated range (e.g., a 100K-ID lease obtained from ZooKeeper/etcd or a dedicated Key Generation Service), scramble it via a reversible bijective permutation (e.g., 42-bit Feistel cipher) so codes are non-sequential, and encode as 7-char Base62.
  3. Write `(short_code, long_url, owner_id, expires_at, ACTIVE)` to the primary KV store with a conditional `PutIfAbsent` check (prevents custom-alias collisions -> `409 Conflict`).
  4. Write-through (or invalidate any negative cache entry for `short_code`) in regional Redis so the newly created link resolves immediately (read-your-writes), then return `201 Created`.
- **Read path (`GET /{short_code}`):**
  1. Edge layer enforces basic IP rate limits; Redirect Service checks an in-process L1 LRU cache (holds top ~10K ultra-hot keys with 10-30s TTL to absorb 100K/s viral spikes).
  2. On L1 miss, query Regional Redis. If cached as a sentinel `NOT_FOUND` (short 30-60s negative cache TTL), return `404` immediately without touching the DB.
  3. On Redis miss, query the regional DB read replica (or primary if recently created and replica lags). If missing, `DISABLED`, or `expires_at < now`, store a short negative-cache entry (for missing) and return `404`/`410`.
  4. Populate Redis with TTL = `min(24h, expires_at - now)`, asynchronously emit `{short_code, ts}` to a buffered in-memory batcher -> Kafka/SQS (drop/buffer on analytics outage; never block the redirect), and immediately return `302 Found` with `Location: <long_url>`.
  5. Background analytics workers aggregate clicks per `short_code` over 10-60s windows and issue batched `UPDATE url_click_counts SET total_clicks = total_clicks + delta` writes.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Collision-free, non-predictable short codes without a write SPOF:** Each write server leases disjoint counter blocks (e.g., 100K IDs at a time) from an atomic coordinator (etcd/ZooKeeper/SQL sequence). Range leasing takes zero DB round-trips per write, loses at most one unused block on server crash (negligible against 3.52T codes), and applying a keyed bijective permutation (Feistel network or multiplicative inverse mod `62^7`) before Base62 encoding guarantees zero collisions while making sequential enumeration infeasible.
- **Core Bottleneck 2 - Viral hot link (100K reads/s) and cache penetration storm (50K/s random misses):**
  - Viral hot link: A single Redis shard saturates around ~80K-100K ops/s. A tiny in-process L1 cache on each stateless Redirect Service node (5-30s TTL) absorbs 99%+ of viral reads locally with zero Redis hops; buffered per-node click counters (flush deltas every few seconds to Kafka) prevent analytics hot-key storms.
  - Penetration attack: Combine edge IP rate limiting + short-TTL negative caching in Redis (e.g., 30-60s for `NOT_FOUND`, invalidated synchronously if a user claims that exact `custom_alias`) + optional Bloom filter in front of Redis for generated codes.
- **Core Bottleneck 3 - Fast takedowns and expiration cleanup:** Enforce `expires_at` lazily on every read (never serve an expired cached record) and reclaim DB rows via native TTL or a daily background sweeper. For emergency abuse takedowns (`DELETE`), publish an invalidation event over regional pub/sub to purge Redis immediately and cap L1 TTL at <= 30s so global redirects stop within <60s.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not design multi-master CRDT conflict resolution for custom aliases across regions (route writes to a primary region or single-region leader with async global read replicas), do not design a custom ML phishing classifier, and do not build an exact-once streaming analytics pipeline (at-least-once batched counters with a 1-5 min lag meet the bar).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Computes 62^7 keyspace, 3 TB 5-year storage, and 100:1 read/write QPS accurately, then lets those numbers drive a cache-first read path and lightweight key allocation.
  - Explicitly contrasts HTTP 301 vs. 302 against the product's click-tracking and fast-disable requirements, and decouples click counting asynchronously off the <20ms p99 critical path.
  - Proactively solves non-predictable collision-free ID generation (range allocator + permutation or KGS), viral hot-key shielding (L1 local cache), and cache penetration (negative caching + alias invalidation).
- **Lean No Hire signals:**
  - Uses `MD5(long_url)[:7]` without realizing duplicate long URLs break independent ownership/TTL, or uses a single auto-increment SQL primary key that leaks sequential codes and creates a write bottleneck.
  - Increments `click_count` synchronously in the primary DB on every redirect, or picks HTTP 301 without noticing browsers bypass the server and break click counts and takedowns.
  - Misses hot-key or negative-cache failure modes when probed on the viral celebrity link or random-code flood.
