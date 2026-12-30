# 10 - Search Autocomplete - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/10 - Search Autocomplete.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Returning the top-5 ranked query completions for any typed prefix (up to ~50 characters) as the user types each keystroke; continuously ingesting completed search queries asynchronously to update suggestion rankings over time (including surfacing breaking-news trends within minutes); filtering blocked, unsafe, or policy-violating suggestions before they reach users; and supporting basic regional/language partitioning.
- **Out of scope:** Fuzzy typo-correction / edit-distance matching and mid-string substring matching (focus on strict prefix matching first), deep per-user ML personalization models, full search-results ranking after submission, and spell-check "Did you mean?" pipelines.

## Opening Prompt (Given Upfront)

Design a search autocomplete (typeahead) system like Google Search or Amazon product search that returns top query completions as a user types.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Strict prefix vs. typos/mid-string matching:** Strictly prefix-based matching from the start of the query (case-insensitive, trimmed whitespace) for the core 45-min design. Fuzzy typo tolerance and mid-string matches are out of scope (candidate may briefly mention normalized/common-typo aliases as an extension).
  - **Suggestion count and prefix length:** Return top-5 ranked completions per request; support prefixes up to ~50 characters (ignore or skip autocomplete beyond ~50 chars).
  - **Ranking criteria:** Primarily driven by historical query frequency/popularity blended with recency weighting so fresh trends can rise quickly. Deep per-user personalization is out of scope for baseline (candidate can mention blending a tiny client-side recent-history list if asked).
  - **Breaking-news freshness:** Normal long-term popularity updates can lag by hours (e.g., hourly/daily index refresh), but sudden breaking-news spikes (e.g., major sports event or breaking news) should surface in suggestions within ~5-15 minutes.
  - **Multi-language, regional results, and policy filtering:** All in scope. Partition or scope suggestions by `(region, language)` (e.g., `en-US`, `en-GB`, `es-MX`), and filter out hate speech, profanity, PII, and legally blocked terms; emergency takedowns of newly flagged harmful suggestions must take effect within minutes without waiting for a full index rebuild.
  - **Synchronous vs. asynchronous index updates:** Completed searches do not need to synchronously update the live serving index on every query; asynchronous aggregation (batch/streaming) is preferred so read serving stays ultra-fast. Leave the exact batch vs. streaming pipeline design to the candidate.
- **Scale, Traffic & Payload Numbers**
  - **Traffic volume:** 100M DAU x ~10 searches/day x ~5 keystrokes/search -> ~5B prefix calls/day (~50K-60K QPS avg, ~200K QPS peak). Completed searches logged: ~1B/day (~12K writes/s avg, ~50K/s peak).
  - **Corpus and memory sizing:** ~100M unique historical queries indexed across major regions/languages (~15-20 bytes average query length -> ~2 GB raw query strings; precomputing top-5 suggestions per prefix node expands memory to tens of GB across all prefixes/regions).
  - **Payload size:** Tiny JSON response (~5 strings x ~25 bytes + metadata -> ~200-500 bytes per response).
  - **Retention:** Keep aggregated query counts over a rolling multi-week window (e.g., 30 days with exponential time decay) plus short-window counts (5-15 min) for trending spikes; raw search logs can be sampled/aged out after aggregation.
- **Non-Functional SLOs & Consistency**
  - **Latency:** <50ms p99 end-to-end (client-to-server-to-client) so suggestions feel instantaneous between keystrokes (implies <10-15ms server-side serving latency).
  - **Availability & failure behavior:** 99.99%; must degrade gracefully (client aborts/hides the suggestion dropdown silently if a call exceeds ~100-150ms or errors) without ever blocking main search submission.
  - **Consistency:** Eventual consistency is fine for suggestion rankings; emergency policy/profanity blocklist updates must propagate globally within <2 minutes without waiting for a full index rebuild.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global users served from regional PoPs/data centers close to users to stay within the <50ms p99 RTT budget.
  - **Clients:** Web browsers and iOS/Android search bars issuing lightweight HTTP/HTTPS GET requests per debounced keystroke.
  - **Out of scope:** Main web/product search execution, full fuzzy spell correction, personalized ML ranking models, and sponsored/ad autocomplete auctions.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Serving data structure and storage:** In-memory Trie (with cached top-5 at each prefix node) vs. prefix key-value hash map (e.g., Redis/RocksDB mapping `prefix -> top-5`) vs. inverted/FST index -> Ask how each meets <10ms server latency, handles memory footprint, and supports zero-downtime snapshots.
- **Sharding strategy:** Naive first-letter sharding (`a-z`) vs. dynamic traffic/data-balanced range sharding (using prefix frequency stats) -> Ask what happens to shards holding `'s'` or `'a'` vs. `'x'` or `'z'` at 200K QPS.
- **Offline vs. near-real-time update pipeline:** Periodic batch MapReduce/Spark rebuilds vs. streaming count-min/windowed aggregation merged at read time or via delta overlays -> Ask how each supports both stable historical rankings and 5-15 min breaking-news freshness.
- **Client-side and edge optimizations:** Debouncing (e.g., 100-150ms), in-flight request cancellation, local browser/CDN caching for short 1-2 char prefixes -> Ask how much each reduces backend QPS and tail latency.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Precomputed top-K serving and zero-downtime index rollout:** Probe why traversing a trie subtree at query time breaks <50ms p99 for short prefixes like `"a"`, how caching top-5 at every node fixes read latency, and how updated index snapshots swap into serving replicas without pausing reads or leaking half-built state.
- **Wrench 1 - Skewed hot prefixes at 200K QPS:** Single-letter and two-letter prefixes (`"a"`, `"s"`, `"we"`, `"co"`) receive 30%+ of all traffic while `"xq"` gets near zero. Probe how range sharding + replication/edge CDN caching handles hot prefix partitions cleanly.
- **Wrench 2 - Breaking-news spike AND emergency harmful-suggestion takedown:** Two things happen at once: a surprise celebrity/world event triggers 100K searches in 3 minutes (needs to appear in autocomplete quickly), AND a viral offensive autocomplete suggestion goes viral on social media (must disappear globally within 2 minutes without waiting for the nightly index rebuild). Probe how a fast trending overlay/stream and a fast-propagated read-time/filter blocklist solve both cleanly.
- **Log sampling and client QPS reduction:** Probe how client debouncing, aborting stale XHR/fetch requests (preventing out-of-order responses from overwriting newer keystrokes), browser `Cache-Control` headers, and probabilistic log sampling (e.g., logging 1 in 10 popular queries) slash infrastructure cost without hurting suggestion quality.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace how many trie nodes exist under the prefix `"a"` when 100M queries are indexed, and check whether you can traverse them all inside a 50ms end-to-end budget at 200K QPS.
- **Level 2 (Constraint/Property):** Autocomplete is overwhelmingly read-heavy, prefix length is capped (~50 chars), and rankings do not need to update synchronously on every search write.
- **Level 3 (Conceptual Pivot):** Separate the read serving tier (immutable, memory-resident prefix index with precomputed top-5 lists per prefix, replicated per region) from the asynchronous aggregation/index-build pipeline, plus a fast-path blocklist and short-window trending overlay.
- **Level 4 (Direct Rescue):** Serve precomputed `prefix -> top-5` results from memory-resident sharded Trie/KV replicas (range-sharded by traffic stats, with CDN/browser caching + client debouncing for 1-2 char prefixes); run an async batch pipeline (hourly/daily) to build and atomically swap new index snapshots; blend a small streaming 5-15 min trending index for breaking news; and apply a hot-reloaded policy denylist at both build time and serving time for rapid takedowns.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Matching semantics and prefix length:** "Are we supporting strict prefix matching from the start of the query, or do we need fuzzy typo tolerance and mid-string matches?" (Default to propose: strict case-insensitive prefix matching up to ~50 chars, returning top-5 completions; fuzzy/typo aliases out of scope.)
2. **Ranking signals and breaking-news freshness:** "What drives ranking (global popularity, recency, personalization), and how quickly must breaking-news trends appear?" (Default to propose: frequency + time-decay popularity; normal updates hourly/daily, breaking-news spikes within 5-15 minutes, no deep ML personalization.)
3. **Traffic volume and latency SLO:** "What keystroke QPS and end-to-end latency budget must we hit so typing feels instant?" (Default to propose: 100M DAU -> ~5B prefix calls/day (~50K-60K QPS avg, ~200K QPS peak), <50ms p99 end-to-end -> <10-15ms server-side.)
4. **Regional/language scoping and policy filtering:** "Should suggestions be scoped by `(region, language)`, and how fast must emergency harmful-term takedowns take effect?" (Default to propose: partitioned by `(region, language)`, with a policy blocklist propagating globally within <2 minutes.)
5. **Corpus size and update consistency:** "Roughly how many unique queries are indexed, and is asynchronous offline/streaming aggregation acceptable instead of live write-per-search updates?" (Default to propose: ~100M unique queries, fully asynchronous aggregation so reads stay lock-free and ultra-fast.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read QPS (prefix calls):** 100M DAU x 10 searches/day x 5 keystrokes/search = 5B calls/day / 86,400 s = ~57,870 (~58K QPS avg; ~50K-60K avg); ~200K QPS peak (~3.5x). (Client debouncing of 100-150ms + browser/CDN caching on 1-2 char prefixes easily cuts backend origin QPS by 50-70%.)
- **Write QPS (completed search logs):** 100M DAU x 10 searches/day = 1B/day / 86,400 s = ~11,574 (~12K writes/s avg); ~50K writes/s peak.
- **Bandwidth:**
  - Read egress: ~350 B avg JSON response (5 strings x ~25 B + metadata; 200-500 B range) -> 58K/s x 350 B = ~20 MB/s (~160 Mbps) avg; 200K/s x 350 B = ~70 MB/s (~560 Mbps) peak.
  - Write log ingress: 12K/s x ~100 B = ~1.2 MB/s avg (~5 MB/s peak). Bandwidth is tiny; p99 latency and in-memory lookup speed dominate.
- **Storage & Serving Index RAM:**
  - Raw corpus: 100M unique historical queries x ~20 B avg = ~2 GB raw query strings.
  - Precomputed `prefix -> top-5` index: Avg query ~20 chars (capped at 50); with heavy prefix sharing across locales, ~250M-400M unique `(locale, prefix)` entries. Storing top-5 completions + scores + node overhead (~150-200 B/prefix) -> ~40-80 GB total RAM across all locales (~10-20 GB for a major locale like `en-US`).
  - Raw search logs (30-day rolling window before sampling): 1B/day x ~100 B = ~100 GB/day -> ~3 TB/month (~300 GB/month at 10% log sampling).
  - **Serving fleet sizing:** 4-8 memory-resident shards per region (16-32 GB RAM/node, each serving 30K-50K reads/s easily) replicated in US/EU/APAC PoPs.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTP APIs:**
  - `GET /v1/suggest?q={prefix}&locale={en-US}&limit=5` -> `200 OK` `{prefix, suggestions: [{text, score}]}` with `Cache-Control: public, max-age=300` for short 1-2 char prefixes.
  - `POST /v1/events/search` (or piggybacked on main search submission) -> async fire-and-forget log `{query_normalized, locale, ts}` into Kafka (sampled e.g. 1-in-10 for head queries).
  - `POST /internal/v1/blocklist` (`{pattern_or_term, locale, action: BLOCK}`) -> persists to Blocklist DB and pushes immediately to all serving nodes (<2 min global propagation).
- **Serving Data Structure & Storage Choice:**
  - **Read Serving Tier (Immutable In-Memory Prefix Index):** Compact compressed Trie (Radix/FST) or memory-mapped prefix KV store (e.g., immutable mmap/RocksDB/Redis) storing **precomputed top-5 (or top-10 to leave headroom after live blocklist filtering) suggestions at every prefix node**, turning every lookup into O(len(prefix)) <= 50 memory steps (or O(1) hash lookup) with zero subtree traversal and <2-5ms server p99.
  - **Trending Overlay Store:** Small regional Redis/in-memory map holding `(locale, prefix) -> top-5` computed over a rolling 5-15 min streaming window (~1-2 GB RAM).
  - **Offline Aggregation Store:** Object Storage (S3/Parquet) + batch Spark/MapReduce jobs building immutable versioned index snapshots hourly/daily.
- **Sharding Strategy (Solving skew):**
  - **Never shard naively by first letter (`a-z`)** - `'s'`/`'a'` get 50x the QPS of `'x'`/`'z'`.
  - Use **traffic-balanced range sharding** per `locale` computed from historical prefix QPS stats (e.g., Shard 1: `a - an`, Shard 2: `ao - az`, ..., Shard k: `u - z`), plus **CDN/edge caching + higher replica counts** for ultra-hot 1-2 char prefix shards.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Browser / Mobile Client]
   (100ms debounce + abort stale XHR + local LRU cache)
               |
               v
  [Edge CDN (caches 1-2 char prefixes, 5-15 min TTL)]
               | (miss)
               v
  [Regional Autocomplete Router] ----(reads live)--> [Hot-Reloaded Blocklist]
        |                          |                  (updated <2 min via pub/sub)
        | (1) Main prefix lookup   | (2) Merge trending (parallel)
        v                          v
  [Range-Sharded Prefix Index]   [5-15m Trending Overlay (Redis)]
   (Immutable mmap/Trie + top-10)           ^
        ^                                   | (streaming 5-15m window)
        | (atomic snapshot swap)      [Flink / Streaming Aggregator]
  [Hourly/Daily Snapshot Builder]           ^
        ^                                   |
  [Batch Aggregator (Spark)] <--- [Kafka: Sampled Search Logs] <-- [Main Search API]
```

- **Read serving path (`GET /v1/suggest?q=wea&locale=en-US`):**
  1. Client normalizes input (trim/lowercase), waits 100-150ms debounce, cancels any older in-flight XHR so slow responses never overwrite newer keystrokes, and checks browser cache.
  2. Short 1-2 char prefixes (`"w"`, `"we"`) hit regional **Edge CDN** (`Cache-Control: public, max-age=300`), absorbing ~30-40% of global calls before reaching origin.
  3. On CDN miss, Regional Router hashes `(locale, prefix)` via its range-shard map and queries two sources in parallel (<5ms): (a) the **Immutable Main Index shard** (returns precomputed top-10), and (b) the small **5-15m Trending Overlay** (returns any breaking-news surges for that prefix).
  4. Router merges and deduplicates the two lists, filters out any term matching the in-process **Hot-Reloaded Policy Blocklist** (keeping top-10 precomputed ensures we still return 5 clean results even if 1-2 get blocked!), and returns the top-5 JSON (<10-15ms server-side, <50ms p99 E2E).
- **Offline batch + near-real-time trending update path:**
  1. Completed searches stream asynchronously to Kafka (probabilistically sampled for high-volume head terms to cut logging volume).
  2. **Batch path (hourly/daily):** Spark aggregates 30-day counts with exponential time decay (`score = count * e^(-lambda * age)`), strips policy-blocked terms, builds immutable per-shard Trie/KV snapshot files in Object Storage, and notifies serving replicas. Each replica downloads the new snapshot in the background, loads it into RAM/mmap, and **atomically swaps pointers** (zero downtime, zero lock contention, instant rollback).
  3. **Trending path (5-15 min):** Streaming job (Flink/sliding window with heavy-hitter Count-Min Sketch + heap) detects sudden velocity spikes and writes `prefix -> trending_top_5` into the small regional Redis overlay.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Short-prefix traversal & skewed hot partitions at 200K QPS:** Traversing a live trie under `"a"` visits millions of nodes and blows past 50ms. Precomputing `top-10` at every prefix node makes lookup O(1)/O(len(prefix)). To survive 30%+ traffic hitting 1-2 char prefixes (`"a"`, `"s"`, `"we"`), combine **client debouncing**, **Edge CDN caching** (5-min TTL on 1-2 char prefixes), and **traffic-weighted range sharding** instead of `a-z` alphabetical buckets.
- **Core Bottleneck 2 - Breaking news (5-15 min) AND emergency takedowns (<2 min) simultaneously:** Hourly/daily batch rebuilds are too slow for both. Solve cleanly with two lightweight overlays on top of the immutable main index: (a) a **5-15m streaming trending overlay** merged at read time for sudden spikes, and (b) a **push-replicated in-memory blocklist** (synced via config pub/sub in seconds) applied synchronously at read time (and also applied in the next batch build) plus an edge CDN purge for the affected prefixes.
- **Core Bottleneck 3 - Client-side UX bugs and QPS amplification:** Without **request cancellation (`AbortController`)** or sequence numbers, a slow response for `"we"` arriving after `"weat"` overwrites the user's dropdown with stale suggestions. Pairing 100-150ms debouncing + in-flight abort + silent timeout degradation guarantees snappy UX and cuts origin load dramatically.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not build Levenshtein fuzzy typo automata, deep personalized neural reranking per keystroke, ad-auction sponsored suggestions, or full inverted-index web search execution.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Precomputes `top-K` (specifically `top-10` for blocklist headroom) at every prefix node inside an immutable memory-resident index with atomic zero-downtime snapshot swaps, eliminating subtree scans and read/write lock contention.
  - Quantifies 58K avg / 200K peak QPS and ~40-80 GB RAM, and stacks client debouncing + in-flight abort + CDN caching for 1-2 char prefixes + traffic-balanced range sharding.
  - Cleanly reconciles fast breaking-news freshness (5-15m streaming overlay) with <2 min emergency harmful-term takedowns (hot-reloaded read-time blocklist + build-time filter).
- **Lean No Hire signals:**
  - Mutates a live in-memory Trie synchronously on every completed search query (causing lock contention and corrupted partial states), or runs `SELECT ... WHERE query LIKE 'prefix%' ORDER BY count DESC` against a SQL database at 200K QPS.
  - Traverses all descendants under `"a"` at query time, or shards alphabetically by first letter without noticing hot-shard skew.
  - Has no answer for breaking-news freshness or emergency takedowns without waiting for a full nightly index rebuild.
