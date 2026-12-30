# 26 - Pastebin / Ephemeral Text Hosting - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Creating and retrieving text or code snippets via unique short URLs, configurable expiration TTLs (ephemeral or permanent), optional burn-after-read pastes, separating lightweight metadata from variable-size text payloads, expired content cleanup, and basic abuse/rate-limiting protections.
- **Out of scope:** Real-time collaborative editing, syntax-highlighting UI rendering details, full-text search across pastes, user accounts/authentication (anonymous posting is primary), and rich comment threads or social features.

## Opening Prompt (Given Upfront)

Design a Pastebin service that lets users store text or code snippets and share them via a unique short URL, with optional expiration settings.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Core operations:** Create a paste (returning a short unique URL key) and fetch a paste by its key. Pastes are immutable once created (no in-place edits).
  - **Expiration / TTL:** Users can choose a configurable TTL (for example: 10 minutes, 1 hour, 1 day, 30 days, or permanent/never expires). Default TTL if omitted is 30 days. Roughly 80% of pastes expire within 24h-30d and ~20% are permanent.
  - **Burn-after-read:** Users can optionally mark a paste as burn-after-read (~5% of pastes), meaning it must be served to at most one reader and immediately become unreadable afterward (subsequent requests return 404/410).
  - **Custom keys / privacy:** Custom vanity keys are out of scope (or nice-to-have only if time permits). Short keys should be hard to enumerate sequentially so unlisted pastes are not trivially scraped.
  - **Visibility / deletion:** No user accounts are required; optional delete-token support can be kept out of scope unless asked, while TTL expiration and burn-after-read must make expired pastes return 404/410.

- **Scale, Traffic & Payload Numbers**
  - **Write volume:** 10M pastes/day (~116 writes/s average, ~500 writes/s peak).
  - **Read volume:** 100M reads/day (~1,157 reads/s average, ~5,000 reads/s peak) -> 10:1 read-to-write ratio.
  - **Payload size:** Average paste is 10 KB (metadata ~250 bytes); maximum allowed paste size is 10 MB (UTF-8 plain text/code). Typical text/code compresses ~3:1.
  - **Storage growth:** 100 GB/day raw payload before expiration/compression (~36.5 TB/year gross raw; far less net after 80% ephemeral TTL expiry and ~3:1 compression).
  - **Key space:** Short URL key of 7 to 8 URL-safe alphanumeric characters (enough for trillions of non-colliding pastes).

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 100ms p99 for reading typical pastes (<50 KB); under 300ms p99 for creating typical pastes.
  - **Consistency:** Strong read-after-write consistency for newly created pastes (the link must work immediately once returned to the creator). Burn-after-read must strictly prevent serving the same paste twice even under concurrent reads.
  - **Expiration accuracy:** Expired pastes must never be returned to readers once their TTL has passed; reclaiming underlying storage bytes asynchronously within hours/days is acceptable.
  - **Availability & failure behavior:** 99.95% availability; read path should stay resilient during viral paste spikes, while abusive write bursts are rate-limited per IP and payloads >10 MB are rejected early with HTTP 413.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global web and CLI users (developer tools, chat links, CI logs), primarily read-heavy from North America, Europe, and Asia.
  - **Clients:** Web browsers, curl/CLI tools, and IDE plugins over HTTPS.
  - **Out of scope:** User login/OAuth, full-text search across pastes, paste revision history, syntax highlighting engines, and monetization/ads.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Metadata vs. content storage (single database vs. metadata DB + object/blob storage):** If the candidate asks whether to store the 10 MB text right inside a SQL row, bounce it back: ask how storing variable-size blobs up to 10 MB affects database cache density, replication lag, backup size, and p99 queries.
- **Short-key generation (random with collision check vs. pre-generated key pool vs. hash of content):** Ask how each approach handles uniqueness, non-enumerability, burn-after-read semantics, and identical pasted content from two users.
- **Expiration handling (lazy check on read vs. background sweep vs. native storage lifecycle policies):** Ask how they separate read-path correctness at the exact TTL boundary from actually reclaiming gigabytes of expired storage.
- **Caching strategy (cache metadata only vs. cache small payloads + CDN vs. handling burn-after-read):** Ask what happens if a burn-after-read paste gets cached at a CDN or in a read-through cache.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Concurrent burn-after-read race condition:** Two recipients click a burn-after-read link at the exact same millisecond (or a chat app's link-preview bot hits the URL right before the human clicks it). How do you guarantee at most one reader retrieves the paste body, and how does caching interact with burn-after-read?
- **Storage bloat and TTL cleanup at scale:** 80% of pastes expire within 24 hours, while 20% are permanent. If you store metadata in a database and bodies in object storage, how do you reliably delete both metadata rows and orphaned blobs without causing massive database table scans or tombstones?
- **Viral paste traffic spike (hot key):** Someone posts a leaked config or game patch notes in a 500 KB paste and 200K people open it within 60 seconds. Where does your read path bottleneck (DB, cache network interface, blob egress), and how do you keep the rest of the service healthy?
- **Abuse, spam, and credential-dump floods:** A botnet begins submitting 10 MB random payloads at 500 req/s from rotating IPs, trying to exhaust your storage and key space, while other attackers scrape keys sequentially. Walk through your rate-limiting, payload-size enforcement, key-unpredictability, and takedown strategy.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** What happens to your database's buffer pool, replication bandwidth, and disk IOPS if 10M pastes/day - some up to 10 MB - are stored inline in the same table as paste metadata?
- **Level 2 (Constraint/Property):** Notice two distinct concerns: metadata lookups by short key are tiny (~200 bytes) and need atomic checks for TTL and burn-after-read, whereas paste bodies are immutable, compressible, and up to 10 MB.
- **Level 3 (Conceptual Pivot):** Split storage into a metadata store (key -> blob pointer, `expires_at`, `burn_after_read`, `consumed` flag) and an immutable blob/object store for compressed paste bodies; enforce expiry/burn atomically on metadata reads, bypass caching for burn-after-read, and clean up expired blobs asynchronously.
- **Level 4 (Direct Rescue):** Generate unpredictable Base62 keys via a pre-allocated key-generation service or CSPRNG + unique constraint, compress and store paste text in object storage (optionally inlining tiny <4 KB pastes only if justified), store metadata in a partitioned KV/SQL DB with atomic compare-and-delete for burn-after-read, serve regular pastes via cache/CDN with `expires_at` checks, and pair object-store lifecycle rules with a time-bucketed background garbage collector.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before choosing storage layout or key generation:

1. **Immutability, TTLs, and burn-after-read:** "Are pastes immutable after creation, what expiration options do we need, and must burn-after-read strictly prevent two concurrent readers from both seeing the paste?"
   - *Optimal default to propose:* Immutable pastes, configurable TTL (10m to permanent, default 30d), and strict single-read atomicity for burn-after-read.
2. **Traffic, payload limits, and key format:** "What daily create/read volumes, average and maximum paste sizes, and short-key length / non-enumerability rules apply?"
   - *Optimal default to propose:* 10M writes/day, 100M reads/day (10:1), 10 KB avg / 10 MB max UTF-8 text, 7-8 char unpredictable Base62 keys.
3. **Consistency and expiry precision:** "Must a newly created paste be immediately readable (strong read-after-write), and can expired bytes be cleaned up asynchronously as long as expired pastes never serve?"
   - *Optimal default to propose:* Strong read-after-write, strict read-time TTL enforcement (`404/410` immediately past `expires_at`), and async background storage reclamation.
4. **Auth, search, and abuse scope:** "Is anonymous posting the main flow (no accounts/full-text search), and should we guard against bot spam or 10 MB payload floods?"
   - *Optimal default to propose:* Anonymous posting, no full-text search; enforce per-IP rate limiting and strict 10 MB size caps at the gateway.
5. **Latency SLOs:** "What p99 latency targets apply for reading and creating typical pastes?"
   - *Optimal default to propose:* <100ms p99 reads, <300ms p99 writes for typical (<50 KB) pastes.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **QPS:**
  - Writes: `10M / 86,400 = ~116 writes/s` average; `~500 writes/s` peak (~4.3x).
  - Reads: `100M / 86,400 = ~1,157 reads/s` average; `~5,000 reads/s` peak (10:1 R:W).
- **Key Space:**
  - `8`-char Base62 key (`[0-9a-zA-Z]`): `62^8 = 218.3 trillion` keys (`7`-char = `3.52 trillion`). At `3.65B` pastes/year (`10M/day x 365`), even after 10 years (`36.5B` gross pastes, or `~7.5B` active keys after TTL expiry), an 8-char random key has only a `~1.7 x 10^-4` (~0.017%) gross per-insert collision probability (`~3.5 x 10^-5` against active keys, easily resolved by retry on unique-key insert) and cannot be sequentially scraped.
- **Storage Over 5 Years:**
  - Gross raw payload: `10M/day x 10 KB = 100 GB/day` -> `36.5 TB/year` -> `182.5 TB` over 5 years.
  - Net compressed active storage (~3:1 zstd/gzip compression, 20% permanent + 80% expiring within <=30 days):
    - Permanent compressed growth: `0.20 x 36.5 TB/yr / 3 = ~2.43 TB/year` -> `~12.2 TB` over 5 years.
    - Rolling 30-day ephemeral window compressed: `0.80 x 100 GB/day x 30 days / 3 = ~800 GB` steady state.
    - Total net blob storage at Year 5: `~13 TB` (dramatically smaller than gross raw thanks to compression + GC!).
  - Metadata (`250 B/paste`): `10M/day x 250 B = 2.5 GB/day` -> `~0.91 TB/year` gross (`~0.91 TB` permanent over 5 years + `~60 GB` active ephemeral).
- **Bandwidth:**
  - Write ingress: `116/s x 10 KB = 1.16 MB/s` (`~9.3 Mbps`) avg; `500/s x 10 KB = 5 MB/s` (`~40 Mbps`) peak (bursts of 10 MB uploads can spike locally, capped by per-IP rate limits).
  - Read egress: `1,157/s x 10 KB = 11.6 MB/s` (`~92.6 Mbps`) avg; `5,000/s x 10 KB = 50 MB/s` (`~400 Mbps`) peak.
- **Hot Cache Memory:**
  - Caching the hottest 20% of daily pastes (or hot working set ~2M pastes x 10 KB): `~20 GB` RAM (easily fits in a small 2-3 node Redis Cluster with 64 GB RAM total; viral pastes also cached at CDN for non-burn pastes).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTP API:**
  - `POST /v1/pastes` body `{ content_utf8, ttl_seconds?: int, burn_after_read?: bool, syntax_hint?: str }` -> returns `201 Created { key, url, expires_at }`.
  - `GET /v1/pastes/{key}` -> returns `200 OK { content_utf8, created_at, expires_at, syntax_hint }` (sets `Cache-Control: public, max-age=<remaining_ttl>` for normal pastes, and `Cache-Control: no-store` for burn-after-read), or `404/410` if missing, expired, or already burned.
  - Note for burn-after-read link previews: browsers render a lightweight HTML confirmation button (`POST /v1/pastes/{key}/reveal`) so Slack/Discord/iMessage unfurl bots hitting `GET` do NOT accidentally consume the paste before the human clicks!
- **Storage Split & Data Model:**
  - **Object / Blob Storage (S3/GCS):** stores zstd-compressed paste bodies keyed by `s3://pastes/{ttl_bucket}/{key}.zst` (e.g., `ttl_bucket` = `1d/`, `30d/`, `perm/` so native bucket lifecycle rules auto-delete short-TTL prefixes for free!). Rationale: keeps up-to-10 MB blobs out of the database buffer pool, WAL, and replicas.
  - **Metadata DB (DynamoDB or Sharded PostgreSQL, partitioned by `paste_key`):**
    - Rationale: Single-key O(1) point lookups with strong consistency and atomic conditional updates for burn-after-read.
    - Table `pastes_meta`: `PK: paste_key` (8-char CSPRNG Base62), columns: `blob_uri, size_bytes, compressed_size_bytes, content_sha256, created_at, expires_at (nullable), burn_after_read (bool), consumed (bool), expiry_bucket (YYYY-MM-DD-HH)`.
    - Secondary index (for async GC sweep of custom/burned blobs): GSI on `(expiry_bucket, paste_key)` or a time-bucketed expiry queue table so GC never runs full-table scans.
  - **Read-Through Cache (Redis + CDN):** caches immutable normal paste metadata and small bodies (`<=64 KB`) with TTL = `min(default_cache_ttl, expires_at - now)`. **Never caches burn-after-read pastes.**

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Client / CLI] --> [CDN (Normal Pastes Only)] --> [API Gateway (Rate Limit, 10MB Cap)]
                                                              |
                                                              v
                                                     [Paste Service (Stateless)]
                                                       /        |          \
                      (Normal pastes <=64KB)          /         |           \
                                                     v          v            v
                                              [Redis Cache] [Metadata DB]  [Object Storage (S3)]
                                                            (Strong CAS)   (zstd blobs by TTL prefix)
                                                                |                 ^
                                                                v                 |
                                                        [Expiry GC Workers] ------+
                                                         (Time-bucket sweep + S3 lifecycle)
```

- **Write Path (`POST /v1/pastes`):**
  1. API Gateway enforces per-IP/token-bucket rate limits and rejects payloads `>10 MB` (`413 Payload Too Large`) before buffering in app memory.
  2. Paste Service generates an 8-char cryptographically random Base62 `paste_key`, compresses the body with zstd/gzip, and uploads the blob FIRST to Object Storage under `/{ttl_bucket}/{paste_key}.zst`.
  3. Only after durable blob write succeeds, Paste Service inserts the metadata row into `pastes_meta` with a unique-key condition (`attribute_not_exists(paste_key)`). If the ultra-rare collision happens, generate a fresh key and retry; because metadata is written last, no caller can ever observe a dangling metadata pointer, and strong write returns immediately ready for reads.
- **Read Path (`GET /v1/pastes/{key}`):**
  1. For normal pastes: CDN -> Redis cache -> Metadata DB fallback. On any hit, verify `expires_at == null || now < expires_at`; if expired, return `410 Gone` and evict from cache. Fetch compressed blob from cache (if `<=64 KB`) or Object Storage, decompress (or stream compressed with `Content-Encoding: gzip`), and return.
  2. For burn-after-read pastes (`burn_after_read == true`): bypass CDN and Redis (`Cache-Control: no-store`). Execute a single **atomic conditional update** on Metadata DB:
     `UPDATE pastes_meta SET consumed = true WHERE paste_key = :k AND consumed = false AND (expires_at IS NULL OR expires_at > :now) RETURNING blob_uri`
     Only the ONE winning request gets the row back, fetches the blob, returns it, and enqueues async blob deletion. Every concurrent or subsequent request gets 0 rows updated -> `410 Gone`.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Atomic Burn-After-Read & Link-Preview Bot Trap:**
  - Solved via a single atomic DB compare-and-set (`consumed: false -> true`) on the strongly consistent primary/leader, combined with explicit cache bypass (`Cache-Control: no-store`, never stored in Redis/CDN).
  - Real-world polish: separate human view (`GET /{key}` renders an empty shell page with a "Reveal Paste" button -> `POST /{key}/reveal`) from raw CLI API (`GET /raw/{key}`) so Slack/WhatsApp link-preview scrapers do not silently burn the paste before the recipient opens it.
- **Core Bottleneck 2 - Expiration Correctness vs. Orphaned Blob Cleanup:**
  - Decouple **logical expiry** (enforced strictly at read time by checking `expires_at > now`) from **physical reclamation** (async).
  - Put preset TTLs (`10m/1h/1d/30d`) into matching Object Storage lifecycle prefixes (`s3://pastes/1d/...`, `s3://pastes/30d/...`) so S3 deletes 80% of expired blobs automatically with zero DB scans. For burned pastes and custom TTLs, index metadata by hourly `expiry_bucket` (or use DynamoDB TTL Streams) so background GC workers batch-delete expired blobs cleanly without tombstones or full table scans.
- **Core Bottleneck 3 - Viral Paste Spike & Botnet Abuse:**
  - Viral 500 KB paste (200K reads in 60s = `~3,333 req/s` = `~13.3 Gbps`): CDN edge caching absorbs 99%+ of traffic (`Cache-Control: public, max-age=min(3600, remaining_ttl)`), and request coalescing inside Redis/origin protects Object Storage from hot-key egress amplification.
  - Botnet 10 MB floods: enforce streaming size cutoffs at the L7 gateway, token-bucket rate limits by IP/subnet + proof-of-work/CAPTCHA step-up for anonymous bursts, and CSPRNG 8-char Base62 keys to defeat sequential scraping.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design a custom distributed Key Generation Service (KGS) with pre-allocated database ranges and ZooKeeper leases unless discussing it as an optional tradeoff - 8-char CSPRNG Base62 with unique-key insert retry is far simpler, stateless, non-enumerable, and collision-free at `116 writes/s`. Also skip syntax-highlighting compilers, real-time collaborative editing, and full-text search.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Splits small mutable metadata (DB) from variable up-to-10 MB compressed text bodies (Object Storage) and writes blob-before-metadata for clean consistency.
  - Solves burn-after-read concurrency with a single atomic DB compare-and-set (`consumed = false -> true`), explicitly bypasses CDN/Redis caching for burned pastes, and notes link-preview bot protection.
  - Separates strict read-time TTL enforcement from async garbage collection (e.g., S3 lifecycle prefixes + time-bucketed sweep / TTL streams, zero full-table scans).
  - Chooses unpredictable 7-8 char Base62 keys (not auto-increment integers) and backs storage/bandwidth/compression math cleanly.
- **Lean No Hire / No Hire Signals:**
  - Stores up to 10 MB paste bodies directly inside a relational DB row alongside metadata without recognizing buffer-pool and replication bloat.
  - Implements burn-after-read with a racy `SELECT` then `DELETE` across two round-trips, or accidentally caches burn-after-read responses in Redis/CDN.
  - Uses sequential auto-increment IDs encoded in Base62 (trivially enumerable/scrapable) or hashes content directly (breaks identical pastes with different TTLs/burn flags).
  - Runs `DELETE FROM pastes WHERE expires_at < NOW()` as a giant periodic full-table scan or forgets to clean up orphaned blobs in Object Storage.
