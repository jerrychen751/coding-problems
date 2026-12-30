# 29 - Proximity and Geospatial Search (Yelp / Maps) - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Searching for nearby businesses or points of interest (POIs) within a radius (or map bounding box) given `(latitude, longitude)`, combining geospatial proximity with attribute filters (category, minimum rating, open now), sorting results by distance or relevance, serving place detail views, and propagating business updates/additions into the search index.
- **Out of scope:** Turn-by-turn road-network routing and ETA/traffic prediction, moving-driver real-time GPS tracking (ride-hailing), full user review writing/moderation workflows, map tile raster rendering, and ads auction systems.

## Opening Prompt (Given Upfront)

Design a proximity and geospatial search service that lets users discover nearby businesses and points of interest within a radius, filtered by attributes like category and rating.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Core search query:** Given a user's `(lat, lon)`, search radius (typically 0.5 km to 25 km, default ~5 km), and optional filters (`category` like "coffee" or "pharmacy", `min_rating`, `price_tier`, `open_now`), return paginated nearby places sorted by distance (or a simple distance + rating blend) with basic summary fields (name, coordinates, distance, rating, category).
  - **Place details:** Clicking a place fetches its full profile (address, hours, phone, description, photo URLs).
  - **Place mutations (live updates):** Business owners or admins can add a new place, update attributes (hours, category, rating, closed status), or remove a closed business.
  - **Location mobility:** Places are stationary (businesses, parks, landmarks), not moving vehicles. Coordinates change rarely; ratings/hours/status update more frequently.
  - **Boundary accuracy:** Results must be genuinely within the requested radius (exact distance filtering at the radius boundary is expected).

- **Scale, Traffic & Payload Numbers**
  - **Dataset size:** 200M total places/POIs globally.
  - **Search & detail read rates:** 50K geo-search QPS average globally (150K QPS peak during lunch/dinner and weekend spikes), plus ~15K place-detail QPS average (~45K QPS peak, assuming ~30% click-through from search).
  - **Write / update rate:** ~300 place creates/updates/deletes per second average (~1,000/s peak including periodic rating-aggregate rollups) -> >150:1 read-to-write ratio.
  - **Payload size:** Core searchable index fields are ~300 bytes per place (range 200-500 bytes -> ~60 GB raw across 200M places); full place detail profiles are ~5 KB average (range 5-10 KB -> ~1 TB total); paginated search response (20 summaries) is ~6 KB.
  - **Geographic skew:** Extreme density skew - dense downtown cores (Manhattan, Tokyo, London) pack 50K-100K businesses inside a single 5 km radius, whereas rural regions may have fewer than 10 places in a 50 km radius.

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 100ms p99 end-to-end for geo-search queries; under 50ms p99 for single-place detail lookups.
  - **Freshness / consistency:** Eventual consistency for search indexing is fine - new places or edits (like changed hours or temporary closures) must become searchable within <60s (typically a few seconds); strong read-after-write consistency is expected for a business owner viewing their own place-detail edit.
  - **Availability & failure behavior:** 99.99% read availability; if the asynchronous index-update pipeline lags or fails temporarily, search continues serving slightly stale index snapshots cleanly without blocking reads.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global coverage with users primarily querying places near their own geographic region.
  - **Clients:** Mobile apps (iOS/Android) and web maps clients over HTTPS.
  - **Out of scope:** Driving/walking road-graph distance (straight-line/haversine distance is fine for search), live driver telemetry, review ingestion/spam filtering, map vector tile rendering, and user authentication.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Spatial indexing strategy (Geohash vs. QuadTree vs. R-Tree vs. H3 hexagonal grid):** If the candidate asks which spatial index to use, bounce it back: ask how each option handles dense downtown vs. sparse rural skew, boundary-edge neighbor lookups, variable search radii, and live updates.
- **Database / index engine (PostGIS/R-Tree DB vs. Redis Geo vs. in-memory QuadTree service vs. search engine with geo + inverted index):** Ask how each handles combining spatial predicates with attribute filters (`category = coffee AND rating >= 4.5`) at 50K QPS and <100ms p99.
- **Filtering order (spatial-first then attribute filter vs. attribute-first then spatial vs. composite index):** Ask what happens in Manhattan for a rare category (e.g., "bowling alley") versus a ubiquitous category (e.g., "restaurant").
- **Caching strategy (quantized geohash/cell caching vs. place-detail caching):** Ask why caching raw `(lat, lon)` coordinates gets near-zero hit rates and how spatial quantization trades precision for cacheability.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Dense downtown vs. sparse rural skew:** A user searches within 5 km in midtown Manhattan (100,000 businesses inside the circle), while another searches within 5 km in rural Wyoming (3 businesses, prompting radius expansion). If you use fixed-length Geohashes, what goes wrong in both places? If you use an adaptive QuadTree or multi-resolution grid, how do you rebalance splits and avoid hot shards in dense metros?
- **Boundary-edge problem and exact distance refinement:** A user stands 10 meters from the border of a grid cell or QuadTree leaf, and the nearest coffee shop is 20 meters away in the adjacent cell. Walk through how you guarantee no nearby places are missed across cell boundaries (including polar/antimeridian edge cases if relevant) and how you compute exact distance and sort efficiently.
- **Combining spatial search with selective attribute filters:** A user in downtown Tokyo searches for `"vegan gluten-free bakery, rating >= 4.5, open now"` within 2 km. If you fetch the nearest 500 places spatially and filter in memory, you might get 0 matches; if you scan all bakeries globally first, you scan millions of irrelevant rows. How do you index and execute combined spatial + attribute queries under 100ms p99?
- **Live updates without stalling reads (and lunch-hour spike):** 1,000 businesses update their "open now" status or ratings per second while a major city hits a 3x Friday-night search spike. How do you update in-memory spatial structures (or search replicas) safely without lock contention on the 50K QPS read path?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** What happens if you run a SQL query with `WHERE lat BETWEEN ... AND lon BETWEEN ...` on a 200M-row table at 50K QPS, especially in a dense city with a category filter?
- **Level 2 (Constraint/Property):** Notice that 200M compact place index records fit in roughly 50 to 100 GB of RAM, reads vastly outnumber writes, and business density varies by 1,000x between rural areas and downtown cores.
- **Level 3 (Conceptual Pivot):** Separate the system into a write-oriented authoritative Place Store and read-optimized, replicated Geospatial Search nodes that use an adaptive spatial index (or multi-resolution spatial cells paired with attribute/category inverted indexes) so queries scan only relevant neighboring cells, refine by exact haversine distance, and hydrate full place details from a separate cache/store.
- **Level 4 (Direct Rescue):** Store full place records in a primary DB + detail cache; stream updates asynchronously to regional read-only geospatial search replicas (partitioned geographically with extra replication for dense metros) indexing places by QuadTree or multi-resolution Geohash/H3 + category/rating inverted index; query the target cell plus its 8 neighbors (or covering cells for the radius), intersect with attribute filters, compute exact haversine distance for ranking, and cache hot quantized cell + category queries.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before choosing a spatial index (Geohash vs. QuadTree vs. H3 vs. R-Tree):

1. **Stationary POIs vs. moving entities:** "Are we indexing stationary places (businesses/landmarks) with rare coordinate changes, or moving vehicles updating GPS every few seconds?"
   - *Optimal default to propose:* Stationary POIs (200M total) with very low write rate (~300/s avg) and heavy read traffic (50K avg / 150K peak QPS).
2. **Query shape, filters, and distance precision:** "Must we support combining radius/bounding-box proximity with attribute filters (category, min rating, open now), and is straight-line haversine distance sufficient?"
   - *Optimal default to propose:* Radius (0.5-25 km, default 5 km) + category/rating/price/open_now filters, exact haversine distance at the radius boundary (no road-network routing).
3. **Density skew:** "How extreme is the urban-vs-rural density skew (e.g., Manhattan vs. rural areas)?"
   - *Optimal default to propose:* 1,000x+ density skew (up to 100K places in a 5 km downtown circle vs. <10 places in 50 km rural).
4. **Latency and freshness SLOs:** "What p99 latency applies to geo-search vs. place details, and how quickly must business edits appear in search?"
   - *Optimal default to propose:* <100ms p99 search, <50ms p99 details; <60s eventual freshness in search, strong read-after-write for owner detail edits.
5. **Scope exclusions:** "Are reviews writing, road-graph ETA routing, and map raster tile rendering out of scope?"
   - *Optimal default to propose:* Yes - focus on proximity discovery, attribute filtering, place details, and live index updates.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **QPS Breakdown:**
  - Geo-search reads: `50K QPS` average, `150K QPS` peak.
  - Place-detail reads: `15K QPS` average, `45K QPS` peak.
  - Place creates/updates/deletes: `~300/s` average, `~1,000/s` peak (>150:1 read-to-write).
- **Storage & In-Memory Index Footprint (Critical Insight!):**
  - Compact searchable index fields (`200M places x 300 B` = `60 GB` raw data). Including spatial + category/rating inverted index structures (~2x overhead): **`~120-150 GB` total globally!**
  - Key consequence: The **entire planet's** geospatial search index fits in RAM on just `2-4` high-memory servers (or a single regional shard of `~20-40 GB` RAM per continent!), so we scale primarily for **read QPS and regional latency**, not storage sharding!
  - Authoritative full place profiles (`200M x 5 KB`): `1.0 TB` logical (`~2 TB` with indexes/metadata -> easily fits in a modestly sharded SQL/NoSQL database).
- **Bandwidth:**
  - Search responses (`6 KB` for 20 summaries): `50K QPS x 6 KB = 300 MB/s (2.4 Gbps)` avg; `150K QPS x 6 KB = 900 MB/s (7.2 Gbps)` peak.
  - Place details (`5 KB` each): `15K QPS x 5 KB = 75 MB/s (0.6 Gbps)` avg; `45K QPS x 5 KB = 225 MB/s (1.8 Gbps)` peak.
- **Hot Cache Memory:**
  - Detail cache (hottest 20% of places = `40M x 5 KB`): `200 GB` RAM across regional Redis clusters.
  - Quantized cell + filter query cache (e.g., `~50M` hot `(geohash_precision_6, radius_bucket, category, rating_bucket)` keys x `2 KB`): `~100 GB` RAM absorbs 40-60% of lunch/dinner downtown spikes!

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTP API:**
  - `GET /v1/places/nearby?lat=37.7749&lon=-122.4194&radius_m=5000&category=coffee&min_rating=4.5&open_now=true&sort=distance&cursor=...` -> `{ places: [{ place_id, name, lat, lon, distance_m, rating, category, is_open }], next_cursor }`.
  - `GET /v1/places/{place_id}` -> full profile `{ place_id, name, address, lat, lon, hours_schedule, phone, rating, review_count, photo_urls[] }`.
  - `POST /v1/places`, `PATCH /v1/places/{place_id}`, `DELETE /v1/places/{place_id}` -> owner/admin mutations returning `200/201`.
- **Authoritative Place Store (PostgreSQL / MySQL sharded by `place_id`, or DynamoDB):**
  - Rationale: Strong read-after-write consistency for owner edits, simple primary-key lookups for `GET /v1/places/{place_id}`, durable source of truth emitting CDC events to search replicas.
  - Table `places`: `PK: place_id` (Snowflake/UUID), columns: `name, lat, lon, category_ids[], rating_avg, review_count, price_tier, tz_offset, weekly_hours_json, status, updated_at, version`.
  - Secondary index: `(owner_id)` for business-owner management console.
- **Geospatial Search Index Engine (Regional Replicated In-Memory Search Nodes - e.g., Elasticsearch/OpenSearch Geo+BKD-Tree or Custom Adaptive QuadTree + Inverted Index):**
  - Rationale: Combining spatial predicates (`within 2 km`) with selective attribute predicates (`category = vegan_bakery AND rating >= 4.5`) requires intersecting a **spatial index** (BKD-Tree / adaptive QuadTree / multi-resolution H3 or Geohash cells) with an **attribute inverted index** (bitsets/posting lists per category, rating bucket, and hourly open-schedule bitmask) inside the same RAM-resident node!
  - Note on `open_now`: Never mutate 100M rows every hour at 9:00 AM! Store compact `weekly_hours_bitmask` (e.g., 336 half-hour bits = 42 bytes/place + `tz_offset`) in the index record and evaluate `is_open(local_time)` dynamically at query time in nanoseconds!

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  WRITE / UPDATE PATH (~300/s avg, 1K/s peak):
  [Business Owner] --> [Place Write Service] --> [Primary Place DB (Strong RAW)]
                               |                           | (CDC Outbox -> Kafka)
                               v                           v
                      [Invalidate Detail Cache]   [Geo-Index Updater Consumers]
                                                           | (Regional fan-out, <5-10s)
                                                           v
  READ PATH (50K-150K QPS, <100ms p99):          [Regional Geo-Search Replicas (RAM)]
                                                  - Adaptive QuadTree / BKD + H3 cells
  [Mobile/Web] --> [Geo-Search API] ---> (Check)  - Category/Rating Inverted Index
                       |       \                  - Exact Haversine Refine & Sort
                       |        +--> [Quantized Cell Query Cache (Redis)]
                       v
              [Place Detail Service] --> [Detail Cache (Redis)] --> [Primary Place DB]
```

- **Search Read Path (`<100ms` p99):**
  1. Client sends `(lat, lon, radius_m, filters)` to the nearest regional Geo-Search API.
  2. API quantizes `(lat, lon)` to a small cell (~100-150m grid, e.g., Geohash precision 7 or H3 res 9) and checks the **Quantized Query Cache** for common `(cell, radius, category, rating)` queries (skipping cache or adjusting exact distances locally as needed).
  3. On cache miss: routes to a local **Regional Geo-Search Replica** covering that geographic region (replicated horizontally to absorb metro QPS; dense regions like US-East/Tokyo get more replicas).
  4. Replica selects the covering spatial cells (e.g., target cell + 8 neighbors in Geohash/H3, or recursive QuadTree leaves intersecting the bounding circle) so **no boundary-edge places are ever missed**.
  5. Replica intersects the spatial candidate doc IDs with the attribute inverted index (`category`, `rating >= min_rating`) using the smaller candidate set first (cost-based intersection), evaluates `open_now` from the in-memory `weekly_hours_bitmask`, filters by **exact haversine distance `<= radius_m`**, sorts top-K, and returns 20 compact summaries (`<30-50ms` typical, `<100ms` p99).
- **Write & Update Path:**
  1. Owner submits `PATCH /v1/places/{place_id}` -> Place Write Service commits to Primary Place DB, immediately invalidates/updates `detail:{place_id}` in Redis (guaranteeing strong read-after-write for the owner), and appends a CDC event (`place_id, version, fields`) to Kafka.
  2. Regional Geo-Index Updater consumers apply micro-batched updates (every ~1-2s) to an immutable-segment/copy-on-write snapshot inside each Geo-Search Replica (e.g., Lucene NRT refresh or double-buffered QuadTree leaf swap) so the 50K-150K QPS read path experiences **zero write-lock contention**.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Urban-vs-Rural Density Skew & Boundary-Edge Accuracy:**
  - *Fixed-precision Geohash fails:* Precision 5 (~5 km cell) puts 100K places in one Manhattan cell (huge scan), while precision 7 (~150 m cell) forces scanning 1,000+ empty cells in rural Wyoming.
  - *Solution:* Use an **Adaptive QuadTree** (subdivide any node exceeding e.g. `500` places; rural leaves span 50 km, Manhattan leaves span 50 m) OR **BKD-Tree / Multi-Resolution H3** (choose cell resolution dynamically from query radius + local density). Always query the **entire covering set of cells intersecting the query circle** (target + neighbors across cell borders), then apply exact **haversine distance** filtering to eliminate corner false positives.
- **Core Bottleneck 2 - Combining Spatial + Selective Attribute Filters (`vegan bakery >= 4.5` in Tokyo):**
  - Never do "fetch nearest 500 spatially, then filter in app code" (returns 0 results when a rare category is 1.2 km away!). Instead, co-locate spatial and attribute indexes inside the same regional search node and perform **cost-based bitset intersection**: if `category = vegan_bakery` matches only 400 places in Tokyo while the 2 km circle contains 80,000 businesses, intersect the 400-element category bitset against the spatial bounding box first, then refine by exact haversine distance!
- **Core Bottleneck 3 - Zero-Lock Live Updates & Lunch-Hour Spikes:**
  - Decouple writes (Primary DB -> Kafka CDC -> NRT micro-batch segment refresh every 1-5s) from reads so 1,000 updates/s never lock the spatial tree. Notice that computing `open_now` from each place's stored weekly schedule bitmask eliminates massive top-of-the-hour index-mutation storms altogether.
  - Quantized cell caching (`~100-150m` snap grid) turns millions of slightly different `(37.77491, -122.41942)` coordinates into high-hit-rate cache keys during lunch-hour bursts while keeping displayed distances accurate (recompute exact distance on the cached top-50 list in <1ms!).
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design contraction-hierarchy road-network routing/ETA graphs, moving-driver high-frequency GPS ingestion (that is Uber/dispatch, not stationary POI search), spherical antimeridian/polar projection math beyond a brief mention, or full map vector-tile rendering pipelines.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Spots immediately from the math that `200M x 300 B = ~60-150 GB` fits cleanly in RAM on regional replicas, shifting the architecture from heavy disk sharding to read-replica scaling + low-latency in-memory indexing.
  - Explains **urban-vs-rural density skew** and **boundary-edge neighbor lookups**, proposing an Adaptive QuadTree, BKD-Tree, or Multi-Resolution Geohash/H3 + exact haversine refinement.
  - Solves **combined spatial + selective attribute filters** via co-located bitset intersection (avoiding the "top-500 spatial then filter" bug) and models `open_now` via stored weekly-hours schedules rather than mutating the index every hour.
  - Proposes quantized-cell caching (explaining why raw `(lat, lon)` keys miss 99.9% of the time) and async CDC micro-batch index updates for lock-free reads.
- **Lean No Hire / No Hire Signals:**
  - Runs SQL `WHERE lat BETWEEN ... AND lon BETWEEN ...` on a 200M-row table at 50K-150K QPS.
  - Uses a single fixed-length Geohash without handling cell-border misses (target + 8 neighbors) or Manhattan vs. Wyoming density skew.
  - Fetches nearest K places spatially and applies `category`/`rating` filters afterwards in memory (breaking rare-category queries in dense cities).
  - Caches queries keyed on raw 6-decimal `(lat, lon)` coordinates or writes synchronously to the spatial search tree on every business edit with global locks.
