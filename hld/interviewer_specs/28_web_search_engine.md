# 28 - Web Search Engine - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Indexing billions of already-crawled web pages, distributed inverted index layout and sharding, sub-second query execution (scatter-gather retrieval and multi-stage ranking), generating query-relevant result snippets, and keeping the index fresh as pages change.
- **Out of scope:** Building the web crawler itself (URL frontier, politeness, robots.txt), paid ads auction/ranking, search autocomplete/typeahead, image/video vertical search, and deep ML training infrastructure for neural ranking models.

## Opening Prompt (Given Upfront)

Design a web search engine that indexes crawled web pages and serves fast, ranked search results with text snippets for user keyword queries.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Input boundary:** Assume a separate web crawler already fetches raw HTML pages and emits crawled documents (URL, HTML, fetch timestamp, HTTP status, outgoing links) into this system.
  - **Core query behavior:** Users submit free-text keyword queries (typically 1 to 10 words, supporting basic multi-word matching and exact phrases) and receive the top 10 ranked results per page (paginatable up to ~100 results), each showing title, URL, and a short query-highlighted snippet.
  - **Ranking quality:** Results must reflect both textual relevance to the query and page authority/quality signals (such as link popularity, freshness, and spam signals), not just raw keyword frequency.
  - **Index freshness:** Breaking news and frequently updated pages should appear in search results within minutes, while general evergreen web pages can be refreshed over hours to days.
  - **Languages / tokenization:** Focus on English text tokenization/stemming/stop-words for the core design; note multi-language support only briefly if relevant.

- **Scale, Traffic & Payload Numbers**
  - **Corpus size:** 50B indexed web pages.
  - **Query throughput:** 100K search QPS sustained globally, with peak bursts up to 250K QPS.
  - **Document sizes:** Raw HTML averages ~60 KB (range 50-100 KB -> ~3 PB raw); parsed page text averages ~15 KB (range 10-20 KB -> ~750 TB uncompressed, ~250 TB compressed); average search result page payload (10 results + snippets) is ~50 KB.
  - **Crawl/update ingest:** 1B page updates/new pages per day (~11,574 doc updates/s average, up to ~25K updates/s peak; ~10M/day high-priority news/fresh pages = ~115/s).
  - **Query distribution:** Heavy head skew (top 20-30% of queries repeat frequently), with a massive long tail (70-80%) of unique queries that always miss query caches.

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 200ms p99 end-to-end retrieval, ranking, and snippet generation across the full 50B-page corpus, including uncached multi-word queries.
  - **Consistency:** Eventual consistency for newly crawled or deleted pages (1-2 minutes for breaking news/fresh pages, hours to days for general evergreen pages).
  - **Availability & failure behavior:** 99.99% query serving availability; partial degradation (returning ranked results from >=99% of the corpus if a small fraction of nodes exceed the per-query timeout deadline) is explicitly preferred over failing the whole search.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global users served from multiple regional datacenters to keep user-facing search latency low worldwide.
  - **Clients:** Web browsers, mobile search apps, and internal API callers over HTTPS.
  - **Out of scope:** Web crawler design, autocomplete suggestions, ads serving, personalized user-history profiling (keep ranking mostly query + document based unless asked), and knowledge-graph answer cards.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Index partitioning (document-partitioned vs. term-partitioned):** If the candidate asks how to shard the inverted index across thousands of machines, bounce it back: ask how each scheme handles multi-word Boolean/AND intersections, network transfer between shards, load skew on common words, and node failures.
- **Ranking pipeline (single-stage scoring vs. multi-stage retrieval + re-ranking):** Ask whether running an expensive ML ranking model over 50M matching documents fits inside 200ms, and how they would split candidate generation from final ranking.
- **Index freshness architecture (periodic full batch rebuild vs. incremental/tiered real-time index):** Ask how they ingest 15K page updates/s and surface breaking news in minutes without locking or rebuilding a 50B-page index continuously.
- **Snippet storage (fetching raw pages from cold store vs. dedicated forward document store):** Ask what happens to latency if generating 10 snippets requires random disk reads across petabytes of raw HTML.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Scatter-gather tail latency across 1,000 shards:** With document partitioning across ~1,000 index shards, every uncached query fans out to all 1,000 shards. Even if a single shard has 99.9% of requests under 50ms, the probability that at least one of 1,000 shards is slow is `1 - 0.999^1000 = 63%`! How do you still hit <200ms p99? (Probe hedged requests, early termination, shard replication, tiered index pruning, and partial-result cutoffs.)
- **Multi-word queries with huge posting lists:** A user searches `"best coffee near me"`, where `"best"` appears in 5 billion documents and `"coffee"` in 400 million. Walk through how a shard intersects these posting lists fast without scanning billions of entries (probe skip pointers, impact-ordered/score-sorted postings, WAND/Block-Max WAND early termination, and index tiers).
- **Index freshness vs. read performance:** A breaking news story publishes and the crawler fetches it within 10 seconds, while 100K QPS are querying the index. How do you make the new page searchable within 1-2 minutes without stalling concurrent reads or fragmenting immutable index segments?
- **Query cache invalidation and hot viral event:** A major global event happens and 50K QPS suddenly search the exact same 3 queries, while new articles about the event arrive every 30 seconds. How do you protect index shards from the spike without freezing stale results in the query cache for an hour?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** If you partition the inverted index by term (word), what happens over the network when a user searches two common words whose posting lists live on different machines and contain hundreds of millions of doc IDs?
- **Level 2 (Constraint/Property):** Notice two bottlenecks at 50B pages and <200ms p99: you cannot score every matching document with a heavy ML model, and waiting for 100% of shards in a wide fan-out turns rare single-node hiccups into constant p99 latency spikes.
- **Level 3 (Conceptual Pivot):** Partition the inverted index by document ID so each shard computes local intersections independently, use a two-stage pipeline (fast lexical/BM25 + static-authority candidate retrieval per shard -> lightweight ML re-ranking of the top few hundred merged candidates), fetch snippets only for the final top 10 from a forward doc store, and add a small real-time fresh-index tier alongside the main batch/LSM-compacted index.
- **Level 4 (Direct Rescue):** Use document-partitioned, replicated inverted-index shards (optionally tiered by PageRank/static quality so common queries stop at Tier 1), run scatter-gather via aggregator nodes with short query caching + hedged requests + partial-result timeouts to bound tail latency, apply fast BM25 + WAND pruning locally to return top-K per shard, run ML re-ranking on the merged top ~200, hydrate snippets for only the top 10 from a compressed forward doc store, and merge updates via an incremental fresh-index tier compacted into main segments.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before laying out the indexing and retrieval pipeline:

1. **Crawler boundary and query features:** "Should we assume a crawler already feeds crawled HTML into our system, and what query types (multi-word AND, exact phrases, pagination, snippets) must we support?"
   - *Optimal default to propose:* Crawler is upstream; support 1-10 word keyword + phrase queries, top 10 ranked results/page (up to 100) with query-highlighted snippets.
2. **Corpus size, QPS, and ingest rate:** "How many web pages are indexed, what are sustained/peak query QPS, and how many crawled updates arrive per day?"
   - *Optimal default to propose:* 50B pages, 100K sustained / 250K peak QPS, 1B doc updates/day (~11.6K/s).
3. **Latency and degradation policy:** "What is the end-to-end p99 latency target on uncached queries, and is partial-result degradation acceptable if a few shards time out?"
   - *Optimal default to propose:* <200ms p99 end-to-end; prefer returning top results from healthy shards over failing the entire query.
4. **Freshness tiers:** "How quickly must breaking news appear in results compared to evergreen web pages?"
   - *Optimal default to propose:* 1-2 minutes for breaking news/fresh updates; hours to days for the general 50B-page corpus.
5. **Scope exclusions:** "Are ads auctions, autocomplete, personalization, and training the ML ranking models out of scope?"
   - *Optimal default to propose:* Yes - treat ML re-ranking as an inference service scoring top merged candidates.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Storage Sizing (50B Web Pages):**
  - Raw crawled HTML (`60 KB` avg): `50B x 60 KB = 3.0 PB` (kept in cold object/DFS storage for re-indexing, never touched at query time).
  - Parsed text for snippet generation (`15 KB` avg -> `750 TB` uncompressed; ~3:1 zstd compressed = `~5 KB/doc`): `50B x 5 KB = ~250 TB` in the Forward Document Store (SSD-backed KV).
  - Compressed inverted index (`~3 KB/doc` with delta/VarInt/PForDelta encoding of doc IDs, term frequencies, positions): `50B x 3 KB = ~150 TB` total logical index.
- **Shard Sizing (Document-Partitioned):**
  - Splitting `50B` docs across `1,000` logical shards -> `50M docs/shard`, `~150 GB` compressed inverted index per shard (fits in a single server's `192-256 GB` RAM + local NVMe!).
  - To handle `100K-250K QPS` globally with `<200ms` p99 (each replica handles ~2-5K local shard QPS -> need `~50-100` full index replicas spread across regional datacenters).
  - Optional quality tiering: **Tier 1** holds the top `~5B` highest-authority pages (`100` shards, `~15 TB`) and satisfies ~80-90% of queries without touching Tier 2 (`45B` pages, `900` shards)!
- **Ingest Throughput:**
  - `1B updates/day / 86,400 = ~11,574 doc updates/s` average (`~25K/s` peak); high-priority news tier = `~10M/day (~115 docs/s)`.
- **Serving Bandwidth & Query Cache:**
  - Response egress (`50 KB` per SERP): `100K QPS x 50 KB = 5.0 GB/s (40 Gbps)` avg; `250K QPS x 50 KB = 12.5 GB/s (100 Gbps)` peak.
  - Query result cache (top 25% of queries repeating -> ~50M hot query keys x `10 KB` cached doc IDs/snippets): `~500 GB` RAM per regional datacenter (Redis/Memcached cluster) eliminates 25-30% of scatter-gather traffic!

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Serving API:**
  - `GET /v1/search?q={query}&page=1&size=10&lang=en` -> returns `{ query_id, total_est, results: [{ doc_id, url, title, snippet_html, display_date }], latency_ms }`.
- **Internal Ingestion Contract:**
  - Upstream crawler publishes `CrawledDoc { url, canonical_doc_id, html_blob_uri, fetch_ts, outlinks[], priority_tier }` to Kafka.
- **Core Data Structures & Storage Engines:**
  - **Inverted Index Shards (Document-Partitioned by `hash(doc_id) % 1000`, immutable LSM-style segments):**
    - Rationale: Document partitioning makes multi-word `AND` intersections 100% local to each shard (zero cross-shard posting-list transfer) and degrades gracefully if 1 shard fails.
    - Dictionary (FST / prefix trie in RAM): `term -> { doc_freq, posting_offset, max_score }`
    - Posting list (delta-encoded + skip pointers, sorted by `doc_id` or static impact score): `[(doc_id, tf, field_mask, positions[]), ...]` (positions enable exact `"phrase match"`).
  - **Forward Document Store (Sharded KV on NVMe, partitioned by `doc_id`):**
    - Key: `doc_id` -> Value: `{ url, title, compressed_clean_text, static_pagerank, spam_score, crawl_ts }`.
    - Rationale: Only queried for the final **top 10** (not 50M) results to build dynamic query-highlighted snippets, keeping random I/O tiny (`10 x 100K = 1M` tiny SSD reads/s across the fleet).
  - **Link Graph / Offline Authority Store (Batch Spark/MapReduce pipeline):** computes static `PageRank` and host-trust scores periodically and attaches them to each `doc_id` at index build time.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  OFFLINE / NEAR-REALTIME INDEXING PATH:
  [Crawler Events (Kafka)] -> [HTML Parser / Tokenizer / Dedup]
                                  |                         |
                     (11.6K/s)    v                         v
                       [Forward Doc Store (NVMe)]   [Index Builder]
                                                      |           |
                                     (1-2 min news)   v           v (hours batch)
                                             [Fresh-Index Tier] [Main Index Segments]
                                                      \           /
                                                       v         v
  ONLINE QUERY PATH (<200ms p99):           [1,000 Document-Partitioned Shards (Replicated)]
                                                               ^
  [User] -> [Regional Search Aggregator] --(Scatter-Gather)----+
               |          |     |                              |
               | (Hit)    |     +--(Top ~200 IDs)--> [ML Re-Ranker (Stage 2)]
               v          |                                    |
        [Query Cache]     +--------(Final Top 10 IDs)----------+
                                           |
                                           v
                            [Snippet Service -> Forward Doc Store]
```

- **Indexing / Freshness Write Path:**
  1. Crawler emits raw HTML events to Kafka. Stateless Parser/Tokenizer workers strip HTML boilerplate, detect duplicates (SimHash/fingerprint), extract title + clean text + outlinks, and write compressed text to the Forward Document Store.
  2. **General web updates (99%):** Stream into batch/LSM segment builders that build compressed, sorted inverted-index segments with precomputed static `PageRank` scores and push immutable segment snapshots to Main Index shard replicas (zero read locking; atomic segment swap).
  3. **Breaking news / high-priority updates (1%, ~115/s):** Stream immediately into a small, RAM-resident **Fresh-Index Tier** (tens of shards covering the last 24 hours) so breaking articles become searchable within 1-2 minutes, then compact into the Main Index daily.
- **Query Read Path (`<200ms` p99 Budget Breakdown):**
  1. Query hits nearest regional **Search Aggregator** (`~10ms` parse/normalize: lowercase, tokenize, synonym/spell check). Check regional Query Cache (short TTL, e.g., 60-300s; instant hit in `<15ms` for top 25% head queries).
  2. On miss: Aggregator fans out (scatter-gather) in parallel to **Tier 1** shards (high-authority 5B pages) + **Fresh-Index Tier** (and only fans out to Tier 2 if Tier 1 yields too few high-scoring matches).
  3. **Stage 1 Retrieval (~50-70ms budget):** Each shard intersects posting lists locally using skip pointers + **Block-Max WAND** early termination (skipping low-score blocks once a min-heap of top-K candidates is full), scores with fast BM25 + static PageRank, and returns only its top ~20-50 `(doc_id, score, compact_features)`.
  4. **Stage 2 Re-Ranking (~40ms budget):** Aggregator merges shard top-Ks into the global top ~200 candidates and calls the lightweight ML Re-Ranker (freshness, phrase proximity, click/CTR priors, domain diversity) to select the final top 10.
  5. **Snippet Hydration (~25ms budget):** Snippet Service fetches compressed clean text for **only those 10 `doc_id`s** in parallel from the Forward Document Store, extracts the highest-density query-term window, highlights matches, and returns the SERP well inside 200ms p99.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Scatter-Gather Tail Latency Across 1,000 Shards:**
  - If every query waits for all 1,000 shards, `1 - 0.999^1000 = 63%` of queries hit at least one p99.9 slow shard! Solve with four concrete mechanisms:
    1. **Quality Tiering (Tier 1 + Fresh Tier first):** Cuts normal fan-out from 1,000 shards to ~100 shards.
    2. **Hedged Requests:** If a shard replica has not responded after `~30-40ms` (p95), immediately send a duplicate read to a second replica of that shard and take the first response.
    3. **Strict Partial-Result Deadline:** At `~80ms`, proceed with the >=99% of shards that returned rather than blocking the entire query on 1 straggler.
    4. **Tree Aggregators (Leaf -> Mid-tier -> Root):** Avoids TCP incast on a single root aggregator opening 1,000 simultaneous connections.
- **Core Bottleneck 2 - Huge Posting-List Intersections (`"best coffee"`):**
  - Intersect shortest posting list first (`coffee` before `best`), jump forward using **skip pointers**, and sort postings by static quality / use **Block-Max WAND** so shards prune 95%+ of documents that mathematically cannot enter the top-K heap.
- **Core Bottleneck 3 - Freshness & Viral Event Query-Cache Stampede:**
  - Separating the RAM-based **Fresh-Index Tier** (merged into query results alongside Main Index) surfaces breaking news in `<2 min` without triggering compaction storms on 150 TB of immutable Main Index segments.
  - For viral 50K QPS events, set short cache TTLs (`30-60s`) with **single-flight cache refresh (`stale-while-revalidate`)**: one background request refreshes the cache while 49,999 concurrent users keep hitting RAM without melting shards or freezing stale news for an hour.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design the web crawler frontier/politeness scheduler, transformer neural retrieval training loops (dense vector HNSW + cross-encoder GPU clusters can be mentioned in one sentence as a Stage-2 upgrade, not designed from scratch), full PageRank power-iteration convergence math, or ads auction systems.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Picks **document-partitioned** (not term-partitioned) inverted index shards and explains why (local multi-word intersection, zero cross-shard posting transfers, clean partial-failure isolation).
  - Explicitly solves the **1,000-shard tail-latency amplification** problem (`1 - 0.999^1000 = 63%`) using quality tiering, hedged requests, and partial-result cutoffs.
  - Designs a **two-stage retrieval + ML re-ranking** pipeline and separates a compressed **Forward Document Store** so snippets are hydrated only for the final top 10 documents.
  - Isolates breaking-news freshness (`1-2 min`) in a small real-time **Fresh-Index Tier** rather than mutating the 50B-page main index in place.
- **Lean No Hire / No Hire Signals:**
  - Uses term-partitioned shards without addressing multi-hundred-million doc-ID network transfers on multi-word queries or hot-term bottlenecks on common words.
  - Runs an expensive ML model over all matching documents or reads raw HTML from cold object storage to generate snippets at query time.
  - Ignores scatter-gather tail latency (blocks until 100% of 1,000 shards reply) or proposes rebuilding/locking the entire 50B-page index every minute for freshness.
  - Uses SQL `LIKE '%keyword%'` or single-node search engines without sizing the 150 TB index and 100K-250K QPS fleet.
