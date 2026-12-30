# 04 - Social News Feed - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/04 - Social News Feed.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Publishing posts (text plus optional pre-uploaded media references), following and unfollowing users, fetching a paginated home feed of recent posts from followed accounts in reverse-chronological order (with a deep-dive discussion on extending to ML ranking), and deleting posts or unfollowing/blocking users so removed content stops appearing.
- **Out of scope:** Media upload/transcoding/CDN pipeline internals (treat media as pre-uploaded URLs), direct messaging, search/hashtags, ad auction serving, notification delivery, and training the ML ranking model itself.

## Opening Prompt (Given Upfront)

Design the home timeline and news feed system for a large social platform like X or Instagram where users follow accounts, publish posts, and scroll a fresh feed.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Chronological vs. ranked feed:** Design a strictly reverse-chronological home feed for the core architecture; treat ML/relevance ranking as a deep-dive extension once the baseline works.
  - **Followee limits and celebrity skew:** An average user follows ~200 accounts (hard cap of 5,000 followees per user). Follower counts are heavily skewed: most accounts have a few hundred followers, while top celebrities have 10M-50M+ followers.
  - **Post freshness:** Normal accounts' new posts should appear in followers' home feeds within <5 seconds; a few seconds of propagation lag is acceptable.
  - **Edits, deletions, blocks, and mutes:** Deleted posts and blocked/muted/unfollowed authors must stop appearing in feeds immediately (or within seconds) without waiting for stale feed entries to age out. Post edits are low-frequency and should show the latest content on read.
  - **Media upload and CDN scope:** Focus on feed assembly, fan-out, storage, and pagination. Assume media files (images/videos) are already uploaded separately to object storage/CDN and referenced by URL/ID inside each post.
- **Scale, Traffic & Payload Numbers**
  - **Users:** 300M DAU (~1B total registered accounts, many inactive on any given day).
  - **Write volume:** ~5M posts/day (~60 posts/s avg, ~500 posts/s peak).
  - **Read volume:** ~3B feed reads/day (~35K reads/s avg, ~150K reads/s peak).
  - **Payload and page size:** Average post metadata ~1 KB (post ID, author ID, text up to 500 chars, media URLs, timestamp, engagement counters). A home-feed page returns 20 posts (~20-30 KB hydrated response).
  - **Retention and cache horizon:** Persist posts indefinitely (~5 GB/day raw post text -> ~1.8 TB/year before media and indexes). Keep recent feed cache lists (e.g., top 200-500 post IDs per active user) in memory for fast initial load.
- **Non-Functional SLOs & Consistency**
  - **Latency:** <200ms p99 for initial home-feed load; <5s post visibility lag for normal accounts. Returning inactive users with a cold feed cache may fall back to an on-demand rebuild with a relaxed budget (<500ms p99).
  - **Availability & failure behavior:** 99.99% read availability (favor availability over strong global consistency for feed propagation). If the feed cache tier or an optional ranker is degraded, fall back to pulling recent posts from top followed accounts or returning a slightly stale cached page rather than failing the request.
  - **Consistency:** Eventual consistency is acceptable for normal feed fan-out; authors should see their own new post immediately (read-your-writes); deleted or blocked content must be suppressed reliably at read/hydration time.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global user base served from multiple regional PoPs/data centers.
  - **Clients:** iOS, Android, and web clients fetching paginated JSON/gRPC feeds.
  - **Out of scope:** Media upload/encoding pipelines, real-time chat/DMs, notifications, search/trends, and ML model training infrastructure.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Feed generation strategy:** Fan-out-on-write (push) vs. fan-out-on-read (pull) vs. hybrid (push for regular accounts, pull-and-merge for celebrities) -> Ask the candidate to compute fan-out write QPS for a 50M-follower celebrity and justify their threshold/strategy.
- **Feed cache representation:** Storing full denormalized post JSON vs. lightweight `(post_id, author_id, timestamp)` tuples with read-time hydration -> Ask how each handles memory footprint, post edits/deletes, and live like/reply counts.
- **Pagination contract:** Offset-based pagination vs. cursor-based pagination (e.g., `last_seen_post_id` / timestamp) -> Ask what happens when new posts arrive while a user scrolls from page 1 to page 2.
- **Primary storage for posts and social graph:** Sharded relational DB vs. wide-column/NoSQL store vs. graph store -> Ask about partition keys, hot-partition risks for celebrity follower lists, and range queries by author timeline.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Hybrid fan-out boundary and follow/unfollow transitions:** Probe what happens when a user crosses the celebrity threshold (e.g., 10K-100K followers), or when a user newly follows or unfollows a high-volume account (backfilling recent posts vs. filtering stale entries).
- **Wrench 1 - 50M-follower celebrity posts during peak traffic:** A celebrity with 50M followers publishes a breaking post at 150K feed reads/s. Probe how the system avoids a 50M-write fan-out storm, avoids a hot read shard on the celebrity's author timeline during pull-merge, and keeps <200ms p99 latency.
- **Wrench 2 - Inactive user memory bloat and sudden delete/block:** 700M registered accounts haven't logged in for 60 days, while an active user deletes an embarrassing post or blocks an author. Probe how they avoid wasting RAM precomputing feeds for inactive users and how deletes/blocks take effect immediately even if post IDs remain in cached feeds.
- **Extending to ML-ranked feed and graceful degradation:** Ask how the architecture changes when product replaces reverse-chronological order with a multi-stage ML ranker (candidate generation -> feature fetch -> scoring), and how the feed degrades gracefully if the ranking service or feed cache cluster fails.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Multiply 50M followers by a single celebrity post and check how long a fan-out-on-write worker takes, or trace what happens to page 2 if 5 new posts arrive while using `OFFSET 20`.
- **Level 2 (Constraint/Property):** Reads outnumber writes by ~600:1 overall, yet a tiny fraction of accounts have millions of followers and most registered users are not currently active.
- **Level 3 (Conceptual Pivot):** Split feed assembly into a hybrid push/pull path (precompute lightweight post-ID lists for active followers of regular authors, merge celebrity timelines at read time) and hydrate full post/author/block state in a separate step.
- **Level 4 (Direct Rescue):** Use async fan-out-on-write to push `(post_id, timestamp)` into per-active-user feed caches for normal authors, pull recent posts from followed celebrity timelines at read time and k-way merge with cursor pagination, then batch-hydrate post objects/counters while filtering deleted posts and blocked authors.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Chronological vs. ranked feed:** "Should the core feed be strictly reverse-chronological, or do we need ML relevance ranking from minute one?" (Default to propose: reverse-chronological baseline first, then extend cleanly to ML candidate generation + scoring.)
2. **Scale, skew, and celebrity bounds:** "What are the DAU, daily post/read volumes, average followee count, and max celebrity follower count?" (Default to propose: 300M DAU, 5M posts/day, 3B feed reads/day, ~200 avg followees capped at 5,000, celebrities up to 50M followers.)
3. **Post freshness and read-your-writes:** "How quickly must a new post appear in followers' feeds, and must authors see their own posts immediately?" (Default to propose: <5s propagation for normal accounts, immediate read-your-writes for the author.)
4. **Deletes, blocks, unfollows, and edits:** "When a post is deleted or an author is blocked/unfollowed, how fast must it vanish from feeds?" (Default to propose: immediately or within seconds at hydration/read time rather than waiting for cached entries to expire.)
5. **Media handling scope:** "Should we treat images and videos as pre-uploaded CDN URLs referenced by the post, or design the media upload/transcoding pipeline too?" (Default to propose: pre-uploaded URLs only; focus on feed generation, storage, pagination, and hydration.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Write QPS:** 5M posts/day / 86,400 s = ~58 (~60 posts/s avg); ~500 posts/s peak.
  - Regular-author fan-out writes (~200 avg followers): 60/s x 200 = ~12K cache writes/s avg (~100K writes/s peak) - very manageable asynchronously.
  - Celebrity fan-out check: 1 post by a 50M-follower celebrity = 50M cache writes; at 100K/s that stalls workers for ~500s (8+ min), proving pure fan-out-on-write breaks.
- **Read QPS:** 3B feed reads/day / 86,400 s = ~34,722 (~35K reads/s avg); ~150K reads/s peak.
- **Post metadata storage:** 5M posts/day x 1 KB = 5 GB/day -> ~1.8 TB/year raw (~9 TB over 5 years; ~35 TB with 3x replication and indexes). Media bytes live separately in object storage/CDN.
- **Bandwidth:**
  - Write ingress: 60/s x 1 KB = ~60 KB/s avg (~500 KB/s peak).
  - Read egress: 20 posts/page x ~1.25 KB hydrated JSON = ~25 KB/page -> 35K/s x 25 KB = ~875 MB/s (~7 Gbps) avg; 150K/s x 25 KB = ~3.75 GB/s (~30 Gbps) peak.
- **Hot feed cache RAM (300M active DAU only, skipping 700M inactive users):**
  - Store lightweight `(post_id: 8B, author_id: 8B, timestamp: 8B)` (~32 B/entry with Redis sorted-set overhead) x 500 entries/user = ~16 KB/user.
  - 300M DAU x 16 KB = ~4.8 TB RAM (or ~1.9 TB for 200 entries/user) -> ~48-64 cache shards (128 GB RAM each).
  - Hot post-object cache (last 48 hours of posts): ~10M posts x 1 KB = ~10 GB RAM (easily fits in a tiny replicated cache).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTP/gRPC APIs:**
  - `POST /v1/posts` (`{author_id, text, media_urls[]}`) -> `201 Created` `{post_id, created_at}` (Snowflake/time-sortable 64-bit `post_id`).
  - `DELETE /v1/posts/{post_id}` -> `204 No Content` (soft-delete flag in Post DB + evict from Post Cache).
  - `POST /v1/follows` / `DELETE /v1/follows/{followee_id}` -> updates social graph and mute/block table.
  - `GET /v1/feed/home?cursor={last_post_id}&limit=20` -> `200 OK` `{items: [HydratedPost], next_cursor}` (cursor-based pagination avoids drift/duplicates when new posts arrive mid-scroll).
- **Storage choices & rationale:**
  - **Posts DB:** Wide-column NoSQL (Cassandra/DynamoDB) or hash-sharded Postgres. Primary access patterns are point lookup by `post_id` (batch hydration) and recent-range scan by `author_id` (celebrity pull-merge & author profile).
  - **Social Graph DB:** Sharded KV/graph store maintaining both `following(user_id -> followee_id, is_celebrity)` and `followers(author_id -> follower_id, is_active)` adjacency lists, plus `blocks_mutes(user_id -> blocked_author_id)`.
  - **Feed Cache & Post Cache:** Sharded Redis Cluster holding per-active-user ZSETs (`feed:{user_id}` capped at 500 `(post_id, ts)` entries) and `post:{post_id}` blobs + `author_timeline:{celebrity_id}` ZSETs (replicated/sharded for hot celebrity reads).
- **Key schema & sharding:**
  - `posts` table: Partition Key = `post_id` (for batch `mget` hydration); plus `author_posts` materialized table with Partition Key = `author_id`, Clustering Key = `post_id DESC` (Snowflake ID embeds timestamp).
  - `followers` table: Partition Key = `(author_id, bucket_id)` (bucketed for large accounts to avoid hot single partitions during fan-out iteration).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Mobile / Web Client]
          |
          v
  [API Gateway / Load Balancer]
     |                    |
     | (POST /posts)      | (GET /feed/home?cursor=...)
     v                    v
  [Post Service]       [Feed Read & Hydration Service]
     |        |           |          |             |
     v        v           v          v             v
  [Posts DB] [Kafka    [User Feed  [Celebrity    [Post Cache +
   + Author   Post      Cache       Timeline     User/Block
   Timeline   Events]   (Redis)]    Cache]       Cache / DB]
                |           ^
                v           | (push to active followers only)
          [Fan-out Workers]-+
                |
                v
          [Social Graph DB (followers + active flags)]
```

- **Write path (`POST /v1/posts`):**
  1. Post Service generates a time-ordered 64-bit Snowflake `post_id`, writes the post to `posts` and `author_posts`, updates the `post:{post_id}` cache, and pushes `(post_id, author_id)` to the author's own `feed:{author_id}` immediately (read-your-writes).
  2. Emit `{post_id, author_id, ts}` to Kafka and return `201 Created`.
  3. **Hybrid Fan-out Workers** consume the event:
     - Check `author_id`'s follower count/flag. If **celebrity** (e.g., >50K followers), do NOT fan out to followers; only append `(post_id, ts)` to `author_timeline:{celebrity_id}` in Redis (replicated across multiple read copies for hot reads).
     - If **regular author**, page through `followers(author_id)` filtered to **active users** (e.g., active in last 14-30 days) and pipeline `ZADD` + `ZREMRANGEBYRANK` (keep top 500) into each active follower's `feed:{follower_id}` ZSET.
- **Read path (`GET /v1/feed/home?cursor=C&limit=20`):**
  1. Feed Service fetches the next `~20-40` `(post_id, author_id)` entries strictly older than `cursor` from `feed:{user_id}` in Redis. (If cache miss for a returning inactive user, rebuild on demand by querying recent posts from followed accounts.)
  2. In parallel, fetch the user's followed celebrities list (typically 0-20 accounts) and pull recent posts `< cursor` from each `author_timeline:{celebrity_id}` cache.
  3. **K-way merge** the precomputed feed list and celebrity lists in reverse-chronological order, deduplicating by `post_id`.
  4. Filter out any `author_id` present in the user's cached `blocks_mutes` or recently unfollowed set.
  5. **Batch-hydrate** the top 20 `post_id`s from `Post Cache` (falling back to `Posts DB` on miss), dropping any post whose `status == DELETED` (and fetching extra candidates if needed to fill 20 items). Return hydrated posts + `next_cursor = last_post_id`.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Hybrid fan-out threshold and celebrity hot-read shard:** Pushing to 50M followers causes massive write lag; pulling from 200 regular accounts on every read destroys <200ms p99. Hybrid push (regular authors <50K followers) + pull-merge (celebrities >=50K followers) gets the best of both worlds. Because 150K feed reads/s may all read the same celebrity's `author_timeline:{celeb_id}`, replicate celebrity timelines across multiple Redis read replicas and/or local L1 caches on Feed Read servers (2-5s TTL).
- **Core Bottleneck 2 - Inactive user RAM waste & instant deletes/blocks:** Precomputing feeds for 700M inactive users wastes ~11 TB of RAM. Maintain a `last_active_ts` bitset/flag so fan-out workers skip inactive accounts (returning users trigger a lazy cold-rebuild). Because feed caches store **only `(post_id, author_id, ts)`** instead of denormalized JSON, deleting a post removes/tombstones it in `Post Cache` once and suppresses it at hydration time for all 50M followers instantly; blocks/unfollows filter via the viewer's small cached block/unfollow set at merge time.
- **Core Bottleneck 3 - Extending cleanly to ML ranking & graceful degradation:** To add ML ranking, expand step 1-3 to pull ~200-500 candidate `post_id`s (push + celebrity + out-of-network), fetch lightweight user/post features from a Feature Store, score via a stateless Ranker service (with a strict 50-80ms timeout), and hydrate only the top 20. If the ranker or feed cache degrades, fall back cleanly to reverse-chronological order or direct top-followee pull.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not design the ML training pipeline, real-time ad auction, or media transcoding/CDN pipeline; do not attempt cross-region strong consistency for feed ordering (eventual consistency within <5s is the right contract).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Proves mathematically why pure push fails on a 50M-follower celebrity and pure pull fails on 150K reads/s, then designs a clean hybrid push/pull architecture with celebrity timeline caching.
  - Stores lightweight `(post_id, author_id, ts)` in active-user-only feed caches with read-time batch hydration, immediately solving RAM sizing, post edits/deletes, and live engagement counters.
  - Uses cursor-based pagination (explaining why `OFFSET` breaks under live inserts) and handles inactive-user cold starts and block/unfollow suppression cleanly.
- **Lean No Hire signals:**
  - Chooses pure fan-out-on-write or pure fan-out-on-read without quantifying celebrity skew or read amplification.
  - Denormalizes full post JSON into every follower's feed cache (creating massive RAM bloat and broken deletes/edits), or precomputes feeds for all 1B registered accounts.
  - Uses SQL `OFFSET/LIMIT` pagination or queries `JOIN posts ON follows` against a single unsharded relational DB at 150K reads/s.
