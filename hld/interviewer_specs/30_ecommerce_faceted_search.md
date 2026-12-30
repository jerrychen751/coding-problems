# 30 - E-Commerce Faceted Product Search - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Keyword catalog search across 100M SKUs, dynamic facet counts (brand, price buckets, rating, in-stock status) that update accurately with every query and applied filter, keeping the search index cleanly synced with live price and inventory changes from the transactional catalog/inventory databases, and basic relevance + personalized re-ranking.
- **Out of scope:** Checkout, cart, and order/payment transaction processing, warehouse supply-chain logistics, seller onboarding portals, review moderation, sponsored ads auction logic, and offline ML model training pipelines.

## Opening Prompt (Given Upfront)

Design a product search service for a large e-commerce marketplace that supports keyword search with dynamic filter facets like brand, price range, rating, and availability, staying up to date with live price and inventory changes.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Core search & filtering:** Users enter keyword queries (e.g., `"wireless noise cancelling headphones"`) and optionally apply multiple filters (`brand`, `price range`, `customer rating`, `in_stock`, `category`) plus sort options (relevance, price low-to-high, top rated).
  - **Dynamic facet counts:** Every search response returns both the top paginated products (e.g., 20-50 items per page) and live facet counts showing how many matching products exist for each filter value (e.g., `Sony (142)`, `Bose (88)`, `$100-$200 (210)`, `In Stock (430)`).
  - **Multi-select facet semantics:** When a user selects a value inside one facet (for example, `Brand = Sony`), the product list filters to Sony, while the Brand facet still shows counts for sibling brands (`Bose (88)`) so the user can multi-select brands, and other facets (price, rating) reflect the narrowed result set.
  - **Catalog vs. inventory updates:** Static product fields (title, description, brand, category attributes) change infrequently; dynamic fields (price, stock/availability, promotions) change rapidly and frequently during sales.
  - **Relevance & personalization:** Base relevance combines text match with business signals (sales velocity, rating, in-stock boost), with optional lightweight user personalization (e.g., preferred categories or past brand affinity) applied to top results.

- **Scale, Traffic & Payload Numbers**
  - **Catalog size:** 100M active SKUs across ~10,000 categories and ~200,000 brands.
  - **Search traffic:** 100K search QPS sustained globally, with peak spikes up to 300K to 500K QPS during major shopping events (Black Friday / Prime Day).
  - **Update traffic:** ~1K catalog metadata edits/s average (~3K/s peak), plus 20K/s average to 50K/s peak price and inventory updates during flash sales and peak shopping hours.
  - **Catalog & response sizes:** Average SKU record is ~3 KB (range 2-5 KB -> ~300 GB raw dataset across 100M SKUs); average search response (30 product summaries + dynamic facet counts) is ~20 KB.
  - **Query skew:** Top 5-10% of queries (popular categories and trending items) account for ~40-50% of traffic, while filtered/multi-facet combinations create a huge long tail.

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 100ms p99 end-to-end for search results plus dynamic facet counts.
  - **Freshness:** Sub-minute reflection (<60s, target 5-15s) of price and stock changes from the transactional catalog/inventory systems into search results and facets; catalog text edits can take up to a few minutes.
  - **Consistency:** Eventual consistency between the source-of-truth catalog/inventory system and search results is acceptable within the sub-minute window (final authoritative stock and price check happens at cart/checkout, outside search). Out-of-order update replays must never overwrite a newer price/stock version with an older event.
  - **Availability & failure behavior:** 99.99% search read availability; if personalized re-ranking fails or exceeds its latency budget (~15-20ms), gracefully degrade to non-personalized base relevance without failing the search.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Multi-region storefront (North America, Europe, APAC) with region-specific pricing, currency, and fulfillment availability.
  - **Clients:** Web storefronts and iOS/Android shopping apps over HTTPS.
  - **Out of scope:** Authoritative inventory reservation at checkout, payment processing, search autocomplete, product image storage, and offline ML model training.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Catalog-to-search synchronization (dual-writes from app vs. CDC/outbox stream vs. periodic batch ETL):** If the candidate asks how updates reach the search cluster, bounce it back: ask how each option handles partial failures, ordering of rapid price/stock updates, and the sub-minute freshness target.
- **Handling high-churn price/stock fields (full document re-index vs. partial/parent-child or separate live overlay lookup):** Ask what happens to search index segment compaction and cache invalidation when 50K inventory updates/s hit immutable search segments.
- **Facet computation storage (inverted index scan vs. columnar doc-values vs. precomputed category rollups):** Ask how each computes exact or near-exact facet counts across 2 million matching documents within 100ms p99.
- **Personalized re-ranking placement (inside search shards vs. post-retrieval re-ranker service):** Ask how each choice impacts query cacheability, shard CPU load, and graceful degradation under peak traffic.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Flash-sale inventory churn storm (50K stock/price updates/s):** During Prime Day, inventory and flash-sale prices change 50,000 times per second across hot SKUs. If every update triggers a full inverted-index document re-index and segment refresh, shard CPU and I/O collapse. How do you decouple high-frequency price/inventory updates from slow-changing text fields while still supporting `in_stock = true` and `price` range facets accurately within <60s?
- **Computing dynamic facet counts on broad queries under 100ms:** A user searches `"shoes"`, matching 5 million SKUs across 40 shards, and expects exact/accurate counts for 100 brands, 6 price buckets, and 5 ratings in under 100ms p99. Walk through how each shard computes local facet histograms (inverted index -> doc IDs -> columnar doc-values), how the aggregator merges partial counts (and handles inaccurate tail counts across shards for high-cardinality facets like brand), and how multi-select sibling counts work.
- **CDC lag, out-of-order updates, and split-brain catalog sync:** An item drops from $100 to $80 and 2 seconds later jumps back to $100, or goes out of stock and gets restocked, while a search indexing consumer lags and replays messages. How do you ensure updates are idempotent, never overwrite a newer price/stock version with an older event, and recover cleanly from a missed sync?
- **Personalized re-ranking latency spike:** Your personalized ML re-ranking service starts timing out (p99 jumps from 15ms to 250ms) during a traffic surge. Walk through how your two-stage retrieval + re-ranking architecture isolates shard caching from personalization, bounds tail latency with strict timeouts, and degrades gracefully without hurting conversion.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Why can you not just run `SELECT brand, COUNT(*) ... GROUP BY brand` against the transactional catalog database at 100K QPS, and what breaks if you naively re-index full 5 KB product documents 50K times per second?
- **Level 2 (Constraint/Property):** Notice two structural splits in this problem: first, finding matching documents maps `term -> doc_ids`, whereas aggregating facet counts maps `doc_id -> field_values`; second, text attributes change rarely while price and stock churn rapidly.
- **Level 3 (Conceptual Pivot):** Stream catalog and inventory changes via CDC into a partitioned search cluster that pairs an inverted index (for text matching) with columnar doc-values (for fast facet aggregation), isolate high-churn price/stock fields via lightweight partial updates or a fast side-store/in-memory overlay, and run personalized re-ranking only on the top few hundred merged candidates after retrieval.
- **Level 4 (Direct Rescue):** Capture transactional DB mutations via CDC (ordered per SKU with version/timestamp guards) into a message queue; index static catalog text into document-partitioned search shards with inverted indexes + columnar doc-values for per-shard facet counting and aggregator merging (using post-filter/disjunctive queries for multi-select sibling counts); apply frequent price/stock updates via lightweight doc-value updates or a low-latency KV/in-memory overlay merged at query/re-rank time; cache non-personalized retrieval results and run a timeout-guarded personalized re-ranker on the top ~200 candidates with automatic fallback to base relevance.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before designing the search index and catalog sync pipeline:

1. **Facet semantics (especially multi-select):** "Must facet counts update dynamically on every query, and when a user selects `Brand = Sony`, should the Brand facet still show sibling brand counts (`Bose (88)`) for multi-select?"
   - *Optimal default to propose:* Dynamic facet counts on every query with disjunctive multi-select semantics (exclude a facet's own filter when computing its sibling counts).
2. **Catalog scale, QPS, and flash-sale update churn:** "How many active SKUs exist, what are sustained/peak search QPS, and how fast do static text vs. price/inventory fields change?"
   - *Optimal default to propose:* 100M SKUs, 100K avg / 500K peak QPS, ~1K/s slow catalog text edits vs. 20K-50K/s hot price/stock updates during flash sales.
3. **Latency and freshness SLOs:** "What p99 latency target covers search + facets, and how fresh must price and in-stock status be?"
   - *Optimal default to propose:* <100ms p99 end-to-end; <60s (target 5-15s) eventual freshness for price/stock (authoritative check stays at checkout).
4. **Personalization and degradation:** "How deep is personalization, and may we fall back to base relevance if the personalizer lags?"
   - *Optimal default to propose:* Lightweight post-retrieval re-ranking on top ~200 candidates with strict timeout (~15-20ms) and automatic fallback to base relevance.
5. **Regionality and scope boundaries:** "Do pricing and stock vary by region, and are checkout/cart/ads out of scope?"
   - *Optimal default to propose:* Multi-region storefronts with regional price/availability; checkout, inventory reservation, and ads are out of scope.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Catalog & Search Index Footprint (100M Active SKUs):**
  - Raw SKU catalog (`3 KB` avg): `100M x 3 KB = 300 GB` raw data.
  - Full search index (inverted index for text + columnar doc-values for facets + norms, ~2.5x raw): `~750 GB` logical per full regional index!
  - **Shard sizing:** Partition across `20` logical shards -> `5M SKUs/shard`, `~37.5 GB` index per shard! Each shard fits **100% in RAM** on a 64 GB node (zero disk I/O during facet scans!).
  - **Replica sizing for QPS:** One 20-shard replica handles ~2-3K QPS under `<100ms` p99 -> at `100K` avg (`500K` peak) with 40-50% cache hit rate (`50K-250K` uncached QPS), run ~25-30 regional replicas normally and autoscale to ~100 replicas for Prime Day.
- **High-Churn Price/Inventory Overlay Size:**
  - Compact per-SKU dynamic state (`sku_id (8B) + price_cents (4B) + stock_flag (1B) + version (8B) + promo_bits (3B)` = `24 B/SKU` -> `~32 B` aligned):
  - Across `100M` SKUs: `100M x 32 B = 3.2 GB` total! Per shard (`5M` SKUs): **`~160 MB` in RAM!** (Updating 50K SKUs/s in a 160 MB in-memory array per shard costs virtually zero CPU and ZERO inverted-index segment rewrites!)
- **Bandwidth & Update Ingestion:**
  - Search response egress (`20 KB` avg): `100K QPS x 20 KB = 2.0 GB/s (16 Gbps)` avg; `500K QPS x 20 KB = 10.0 GB/s (80 Gbps)` peak.
  - Write ingestion: `1K/s x 3 KB = 3 MB/s` static catalog edits; `50K/s x 100 B = 5 MB/s` price/inventory CDC events.
- **Hot Cache Memory:**
  - Top 5-10% base queries (~50M unique `(query, filters, sort, region)` keys x `20 KB` non-personalized results + facets): `~1 TB` across regional Redis clusters absorbs 40-50% of traffic (short TTL ~30-60s).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Serving API:**
  - `GET /v1/search?q=headphones&brand=Sony,Bose&price_min=100&price_max=200&min_rating=4&in_stock=true&sort=relevance&page=1&size=30`
  - Response: `{ items: [{ sku_id, title, brand, price_cents, in_stock, rating, image_url }], facets: { brand: [{ val, count }], price_buckets: [...], rating: [...], in_stock: { true: N, false: M } }, total_hits }`.
- **Transactional Source of Truth (Upstream - Out of Search Write Path):**
  - Catalog DB (static text/attributes) and Inventory/Pricing DB (high-churn price/stock) emit ordered **CDC events** (via Debezium / transactional outbox) to Kafka, partitioned by `sku_id` with monotonic `version` / `updated_at_ms`.
- **Search Index Shards (Document-Partitioned by `hash(sku_id) % 20`, e.g., Elasticsearch/OpenSearch/Vespa):**
  - Rationale: Document partitioning ensures every shard computes local text matches AND local facet histograms in parallel without cross-shard joins.
  - **Inverted Index (static/slow-changing text):** `term -> posting list of local_doc_ids` (title, description, category, brand tokens). Rebuilt/refreshed via standard LSM segments on ~1K/s catalog edits.
  - **Columnar Doc-Values (`local_doc_id -> field_values`):** dense in-memory arrays indexed by `local_doc_id` (`brand_id[doc]`, `category_id[doc]`, `rating_bucket[doc]`). Rationale: scanning `brand_id[doc]` for 250K matching docs on a shard is a sequential L1/L2 cache-friendly array loop (`<3-5ms`) vs. impossible random lookups.
  - **Live Price/Stock In-Memory Overlay (Per Shard, `~160 MB` RAM):** atomic mutable arrays `price_cents[local_doc_id]`, `in_stock[local_doc_id]`, `dyn_version[local_doc_id]` updated directly in place from the 50K/s price/inventory Kafka topic (also persisted via periodic snapshots/checkpoints for fast shard restarts).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  SYNC PIPELINE (Two-Speed CDC):
  [Catalog DB] --(1K/s CDC)--> [Kafka: catalog-updates] --> [Full Indexer (LSM Segments)]
                                                                         |
  [Price/Inv DB] -(50K/s CDC)-> [Kafka: price-stock] -----> [In-Place Overlay Updater]
                                                                         |
                                                                         v
  SEARCH READ PATH (<100ms p99):                      [20 Search Shards (RAM, Replicated)]
                                                       - Inverted Index + Doc-Values
  [Shopper] -> [Search Aggregator] ---(Miss, Fan-Out)-> - Live Price/Stock Overlay (160MB)
                 |       |       |                                       |
                 | (Hit) |       +---(Top ~200 Base Candidates)----------+
                 v       |                       |
          [Query Cache]  |                       v (Timeout <=15-20ms; fallback on error)
       (Non-Personalized)|              [Personalized ML Re-Ranker]
                         |                       |
                         +<--(Final Top 30 + Live Price/Stock + Facets)--+
```

- **Catalog & Flash-Sale Update Path (Two-Speed Sync):**
  1. Static catalog edits (`1K/s`) stream via CDC -> Kafka -> Indexer, which writes updated documents into immutable Lucene/search segments (refreshed every ~30-60s).
  2. High-churn price/inventory events (`20K-50K/s`) stream via CDC -> Kafka (partitioned by `sku_id` so every replica of shard `S` consumes the same ordered partition) -> **In-Place Overlay Updater**.
  3. Updater checks `event.version > dyn_version[local_doc_id]` (idempotent monotonic guard against out-of-order replays!) and atomically updates `price_cents[doc]` and `in_stock[doc]` in RAM within `<5-15s` of DB commit - **zero inverted-index re-indexing and zero segment-merge storms!**
- **Search & Dynamic Facet Read Path (`<100ms` p99):**
  1. Search Aggregator normalizes the query/filter key (stripping `user_id` so personalization does NOT fragment the cache!) and checks the regional Query Cache (`~40-50%` hit rate -> `<10ms`).
  2. On miss: Aggregator fans out to 1 healthy replica of each of the 20 shards (with hedged retry at `25ms`).
  3. Inside each shard (`~20-30ms`):
     - Intersect keyword inverted index + non-excluded filters (consulting the live RAM overlay for `in_stock` and `price_range`).
     - Compute local **facet histograms** by looping over matching `local_doc_id`s and incrementing counts in `brand_id[doc]`, `price_bucket(price_cents[doc])`, `rating[doc]`, and `in_stock[doc]`.
     - For **multi-select sibling counts** (e.g., `Brand = Sony` selected): evaluate the base query **excluding the `brand` filter** to tally sibling brands (`Sony`, `Bose`, `Apple`), while applying `brand = Sony` for the product hits and all other facets (price, rating, in-stock) - standard disjunctive/post-filter faceting.
     - Return shard's top ~50 scored SKUs (BM25 + sales velocity + rating + in-stock boost) + local facet counts (over-requesting top ~200 brands per shard to prevent aggregator merge truncation error!).
  4. Aggregator sums facet histograms across all 20 shards, merges the global top ~200 candidate SKUs, caches the non-personalized base retrieval + facets (TTL ~30-60s), and invokes the **Personalized ML Re-Ranker** with a strict `15-20ms` timeout (automatically returning base relevance if the re-ranker times out).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Decoupling 50K/s Flash-Sale Inventory Churn from Static Text:**
  - Re-indexing 50K full 3 KB documents/s into immutable inverted-index segments triggers relentless Lucene merges, cache invalidations, and CPU spikes on Prime Day. Separating static text (slow LSM segments) from a `~160 MB/shard` **in-memory price/stock doc-value overlay** (or Vespa/Lucene numeric doc-value updates) lets shards absorb 50K/s flash-sale mutations cleanly while still supporting exact `in_stock = true` and `$100-$200` facet histograms in real time.
- **Core Bottleneck 2 - High-Cardinality Distributed Facet Accuracy & Multi-Select Semantics:**
  - On broad queries (`"shoes"` matching 5M SKUs across 20 shards = 250K/shard), columnar doc-values scan 250K ints in `<5ms` (and for ultra-broad queries >1M/shard, bounded sampling or precomputed category-landing rollups keep p99 <100ms).
  - *High-cardinality merge bug:* If a shard only returns its local top 10 brands, a brand ranked #11 on every shard could be missed globally. Fix by over-requesting top `~100-200` facet buckets per shard (`shard_size >> display_size`) before summing at the aggregator.
  - *Multi-select:* Use **disjunctive faceting** (compute each multi-select facet's histogram with its own filter excluded, while applying all other active filters).
- **Core Bottleneck 3 - Out-of-Order CDC Sync & Personalization Isolation:**
  - Every price/inventory CDC event carries a source DB monotonic `version` (or LSN). Shards ignore any event where `event.version <= current_version`, making Kafka replays/retries strictly idempotent; periodic nightly reconciliation catches any rare dropped sync.
  - Running personalization **after** base retrieval and caching (on only top ~200 candidates) preserves a 40-50% query cache hit rate across all shoppers and lets a circuit breaker fall back cleanly to base relevance if the ML cluster spikes to 250ms.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design distributed checkout/inventory locking (pessimistic reservations), offline ML feature-store training pipelines, sponsored ads real-time bidding auctions, or custom Lucene BKD/FST compression algorithms. Mentioning "columnar doc-values + in-memory price/stock overlay + CDC version guards + post-retrieval re-ranker" is the exact 45-min sweet spot.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Explicitly decouples slow-changing catalog text (`1K/s`) from high-churn price/inventory (`50K/s`) via two-speed CDC + lightweight in-memory/doc-value partial updates so flash sales do not cause full re-index compaction storms.
  - Uses **inverted index + columnar doc-values** on document-partitioned RAM-resident shards (`~37.5 GB/shard`) and explains **multi-select disjunctive faceting** plus `shard_size` over-fetching for accurate merged brand counts.
  - Guards CDC consumers with monotonic per-SKU version checks for idempotency against out-of-order replays.
  - Places **personalized re-ranking** after non-personalized retrieval/caching on top ~200 candidates with a strict timeout and graceful fallback to base relevance.
- **Lean No Hire / No Hire Signals:**
  - Runs `GROUP BY brand` / `LIKE` queries directly against the transactional SQL catalog DB at 100K-500K QPS.
  - Re-indexes full 3-5 KB documents into inverted-index segments 50,000 times per second during flash sales or uses fragile app-level dual writes instead of CDC.
  - Cannot explain how multi-select sibling facet counts work (`Brand = Sony` still showing `Bose (88)`) or puts personalization inside shards/cache keys (destroying cache hit rates and coupling availability to ML latency).
  - Ignores eventual consistency / out-of-order updates or forgets that authoritative stock checks belong at checkout, not search.
