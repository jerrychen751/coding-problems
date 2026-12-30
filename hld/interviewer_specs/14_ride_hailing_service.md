# 14 - Ride-Hailing Service - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/14 - Ride-Hailing Service.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - High-frequency driver GPS location ingestion and driver online/available/on-trip state tracking.
  - Ride request flow with upfront ETA/fare estimate (calling an external/stubbed pricing & road-routing API).
  - Real-time driver-rider matching with exclusive offer locking, 15-second accept/decline timeout, and automatic fallback to the next candidate.
  - Live trip state machine and real-time driver location streaming to the matched rider from pickup through completion.
- **Out of scope:**
  - Payment processing, driver payouts, receipts, and tax/ledger accounting.
  - Dynamic surge-pricing ML algorithms, fraud detection, driver onboarding/ratings, and pooled/carpool multi-rider routing.
  - Building a map/road-graph routing engine from scratch (assume a road-network ETA service exists as a dependency).

## Opening Prompt (Given Upfront)

Design a real-time ride-hailing platform like Uber or Lyft that tracks active drivers' locations, matches riders with nearby available drivers, provides upfront ETAs, and streams live trip progress.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Core vs. excluded domains:** Focus on live driver GPS ingestion, driver-rider matching, upfront ETA/fare estimate display (treat surge multiplier / pricing and road-network routing as external internal APIs), and live trip tracking. Full payments, billing/payouts, and surge-pricing ML are out of scope.
  - **GPS ping frequency:** Active online drivers send GPS location updates every 4 seconds (and may ping slightly more often or at the same cadence while on an active trip).
  - **Matching strategy (greedy vs. global batching):** Low-latency single-request matching to the best available nearby driver (<5s p99 to driver offer) is the baseline for this round. Short-window batch matching (e.g., 2-3s batches for better global ETA) is an optional discussion point (bounce the algorithmic tradeoff back if asked).
  - **Driver decline or timeout:** When a ride is offered to a driver, the driver has 15 seconds to accept or decline. If the driver declines or fails to respond within 15 seconds, the exclusive offer lock is released and the matcher automatically retries the next best candidate (up to a bounded total search window, e.g., 60-90 seconds, before telling the rider no drivers are available).
  - **ETA calculation:** Final driver ranking and displayed ETAs must reflect real road-network travel time, not raw straight-line distance. Assume a road-routing/ETA service exists, but calling it for thousands of drivers is too expensive (bounce how to filter candidates down before calling routing back to the candidate).
  - **Trip lifecycle:** Riders select pickup, dropoff, and vehicle tier (e.g., Standard, XL), see an upfront estimate, confirm the request, and receive live driver GPS updates and state transitions (`requested -> offered -> driver_assigned -> arriving -> in_trip -> completed/canceled`).
- **Scale, Traffic & Payload Numbers**
  - **Active drivers & location writes:** 5M active online drivers pinging every 4 seconds -> ~1.25M location writes/sec sustained globally (up to 2x peak bursts of ~2.5M writes/sec; ~100 bytes per ping -> ~125 MB/s avg raw ingest, ~250 MB/s peak).
  - **Matching & trip volume:** 20M rides/day (~230 rides/sec average; ~1,500 rides/sec peak during rush hour, rain, or major event exits), plus ~5x upfront ETA/availability reads (~1,150 reads/sec avg, ~7,500 reads/sec peak).
  - **Location retention:** Only each driver's latest position is needed for live matching (positions older than 30 seconds are stale for dispatch); historical trip breadcrumbs for completed rides are retained for 90 days for safety audits and analytics.
  - **Geographic distribution:** Operates across hundreds of metro regions globally; queries are strictly localized within a metro/city.
- **Non-Functional SLOs & Consistency**
  - **Matching latency:** <5s p99 from ride request to delivering an offer to a driver; <500ms p99 for geospatial candidate lookup.
  - **Double-assignment invariant:** Strict consistency on driver reservation: a driver must NEVER be double-assigned to two active offers or trips simultaneously.
  - **Availability & blast radius:** High availability (99.99%) with city/metro-level isolation so an outage or spike in one city does not impact other cities.
  - **Location freshness:** Stale driver coordinates (>15-30 seconds without a heartbeat) must automatically mark a driver unavailable so ghost drivers are not matched.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global multi-region deployment sharded by metro/region (trips never cross continents).
  - **Clients:** iOS and Android rider and driver mobile apps on flaky cellular networks (intermittent tunnels, packet loss, app backgrounding).
  - **Out of scope:** User auth/profiles, payment gateways, customer support tools, maps tile rendering, and offline SMS booking.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Geospatial index structure (Geohash vs. QuadTree vs. H3 hexagonal grid):** Ask how each handles 1.25M updates/sec for moving points, cell boundary neighbors, and variable density (dense downtown vs. rural suburbs).
- **In-memory geo store (e.g., Redis Geo / custom in-memory sharded service) vs. spatial DB (e.g., PostGIS):** Ask what happens to disk I/O and p99 latency at 1.25M writes/sec if every ping hits a relational DB.
- **Driver locking mechanism (atomic Redis TTL lock / CAS vs. relational DB row lock vs. single-writer partitioned matcher):** Ask how each guarantees zero double-assignment and cleans up automatically if the matcher crashes mid-offer.
- **Client transport for live updates (WebSockets vs. SSE vs. adaptive polling):** Ask how each behaves for bidirectional driver pings/offers vs. unidirectional rider trip tracking on mobile networks.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - Geospatial Indexing at 1.25M/s:** "A rider stands near the edge of a geospatial cell, and the closest driver is 50 meters away across the cell boundary. How does your index avoid missing them, how do you shrink 500 nearby drivers down to a handful before calling the road-routing ETA API, and why does your index handle 1.25M updates/s without thrashing?"
- **Probe 2 - Exclusive Matching & Race Conditions (Wrench: Simultaneous Requests + Matcher Crash):** "Two riders standing next to each other request a ride at the exact same millisecond, and both matching workers pick Driver D as candidate #1. Walk through how you guarantee Driver D gets only one offer. Now suppose the matching worker crashes 2 seconds after locking Driver D - how does Driver D avoid being stuck locked forever?"
- **Probe 3 - Region Sharding & Hot Zones (Wrench: Stadium Concert Exit):** "A 60,000-person concert ends in rain and 10,000 riders request rides from the same 2 square blocks within 3 minutes while drivers are scarce. What breaks first in your geo shards, ETA service, and offer retries, and how do you keep the rest of the metro area healthy?"
- **Probe 4 - Trip State Machine & Telemetry (Wrench: Driver Enters Tunnel / Duplicate Tap):** "A driver taps 'Start Trip' twice on a flaky cell connection, then loses connectivity in a tunnel for 2 minutes. How do you ensure idempotent trip state transitions, avoid marking an on-trip driver offline prematurely, and stream live coordinates to the rider without hammering the transactional trip DB?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens to your primary database if 5M drivers update their latitude and longitude rows every 4 seconds, or trace two riders requesting the same driver simultaneously."
- **Level 2 (Constraint/Property):** "Live driver coordinates change every 4 seconds and lose value after 30 seconds, whereas trip state changes only a handful of times per ride and must be strictly durable and atomic."
- **Level 3 (Conceptual Pivot):** "Split ephemeral high-churn location tracking (in-memory cell-indexed store sharded by city/region) from durable trip state (transactional DB), use two-stage filtering (cell + neighbor radius -> road ETA on top K), and guard driver offers with short-TTL atomic locks."
- **Level 4 (Direct Rescue):** "Route driver pings over persistent connections to city-sharded in-memory geospatial indexes (H3/Geohash + neighbor lookup) with a ~30s TTL for stale drivers; perform two-stage matching (nearby cell candidates -> road ETA API) backed by an atomic 15s offer lock per driver that retries the next candidate on decline/expiry; persist trip transitions idempotently in a transactional DB and push live trip coordinates via WebSocket/pub-sub."

## Optimal Clarifying Questions (Candidate Checklist)

- **Core scope boundaries:** Are we focusing on live driver tracking, driver-rider matching, upfront ETA display, and live trip progress - treating payments, surge ML, and road-network routing as external APIs? Default assumption: yes, external road-ETA and pricing APIs, payments/surge ML out of scope.
- **Scale and GPS ping cadence:** How many active online drivers, how often do they send GPS pings, and how many daily/peak rides? Default assumption: 5M active drivers pinging every 4s (1.25M writes/s sustained, 2.5M peak), 20M rides/day (~230/s avg, 1,500/s peak).
- **Matching semantics and timeouts:** Is greedy low-latency per-request matching acceptable, how long does a driver have to accept an offer, and what happens on decline/timeout? Default assumption: low-latency single-request matching (<5s p99 to offer), 15s exclusive offer timeout with automatic retry to the next candidate.
- **Consistency and freshness invariants:** Must we strictly prevent double-assigning a driver, and when is a silent driver considered stale? Default assumption: strict zero double-assignment; drivers with no ping for 15-30s are excluded from matching.
- **Geography and isolation:** Are trips strictly local to a metro/city so we can shard by city/region? Default assumption: yes, city/metro-level sharding and failure isolation.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Driver GPS location writes: 5M drivers / 4s = 1.25M writes/s sustained (2.5M writes/s peak).
  - Ride-request matching writes: 20M rides/day / 86,400 s = ~231 rides/s avg, ~1,500 rides/s peak.
  - Upfront ETA & nearby-driver reads (~5x bookings): ~1,150 reads/s avg, ~7,500 reads/s peak.
  - Active-trip live location pushes: assuming ~20-minute avg trip duration (1,200 s), ~280K concurrent active trips avg (~1M peak) -> at 1 update / 4s, ~70K pushes/s avg (~250K pushes/s peak).
- **Bandwidth:**
  - Driver GPS ingest: 1.25M/s * 100 B = 125 MB/s avg (250 MB/s peak).
  - Live trip tracking egress: 70K/s * 100 B = 7 MB/s avg (25 MB/s peak).
- **Storage over Retention:**
  - Durable trip records: 20M rides/day * ~1 KB/trip = 20 GB/day -> ~7.3 TB/year raw (~22 TB/year at 3x replication).
  - Historical trip breadcrumbs (on-trip pings only, 90-day retention): 70K/s * 86,400 s/day = ~6B points/day * ~50 B = ~300 GB/day raw (~60 GB/day compressed -> ~5.4 TB for 90 days in object storage).
- **Hot Cache / Memory Estimate (Live Geospatial Index):**
  - 5M active drivers * ~200 B (driver_id, lat, lon, h3_cell, status, vehicle_tier, last_seen_ts, index overhead) = ~1 GB raw (~5-10 GB total RAM globally with 5x hash/cell overhead). Easily fits entirely in memory when sharded by metro region (~50-100 MB per major city).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs (WebSockets for live bidirectional pings/offers/tracking + HTTPS REST for lifecycle):**
  - `WS -> location_ping(driver_id, lat, lon, heading, speed, ts)` (every 4s)
  - `POST /v1/estimates` (`pickup_lat, pickup_lon, dropoff_lat, dropoff_lon`) -> `{tiers: [{tier, eta_s, fare_quote_id}]}`
  - `POST /v1/rides` (`rider_id, pickup, dropoff, tier, fare_quote_id, idempotency_key`) -> `{trip_id, status}`
  - `POST /v1/offers/{offer_id}/respond` (`driver_id, accept | decline`)
  - `POST /v1/trips/{trip_id}/state` (`action: arrive | start | complete | cancel`, `idempotency_key`)
- **Storage Choices & Rationale:**
  - **In-Memory City-Sharded Geo Store (Redis Cluster or custom in-memory H3 service) for live driver locations & locks:** Sustains 1.25M-2.5M ephemeral writes/s with sub-millisecond reads and automatic 30s TTL eviction for stale drivers without touching disk.
  - **Regional ACID Relational DB (PostgreSQL) sharded by `city_id` for trips & state transitions:** Handles ~1,500 peak trips/s effortlessly with strict durability, unique idempotency keys, and legal state-machine transitions.
  - **Object Storage (Parquet/S3) fed via Kafka for 90-day trip breadcrumbs:** Cheap async batching decoupled from the transactional DB.
- **Data Model & Keys:**
  - Geo index (in-memory per city): `h3_cell_res8 -> Set<driver_id>` + `driver:{driver_id} -> {lat, lon, status, tier, cell, ts}` (TTL 30s).
  - Offer lock (in-memory): `driver_lock:{driver_id} -> {trip_id, offer_id}` with atomic `SET NX EX 15` (15-second TTL).
  - `trips` table (sharded by `city_id`): PK `trip_id`, columns `(rider_id, driver_id, status, pickup, dropoff, fare_quote_id, version, created_at, updated_at)`. Secondary indexes on `(rider_id, created_at DESC)` and `(driver_id, status)`.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Driver App (WS: 4s pings + offers)          Rider App (REST + WS tracking)
              |                                              |
              v                                              v
     +------------------+                           +------------------+
     | WS Gateway Pool  |                           | API / WS Gateway |
     +------------------+                           +------------------+
        |            ^                                       |
  pings |            | push offer / tracking                 v
        v            |                             +-------------------+
  +-----------------------+                        | Trip & Dispatch   |
  | Location Service      | <--- k-ring lookup --- | Service (by City) |
  | (City-Sharded H3 RAM) |                        +-------------------+
  +-----------------------+                           |      |       |
        | async on-trip                               |      |       |
        v                                             v      v       v
  +-----------+                                 +-------+ +-----+ +-----------+
  | Kafka ->  |                                 | Road  | |Offer| | Trips DB  |
  | S3 Bread- |                                 | ETA   | |Lock | | (Postgres |
  | crumbs    |                                 | API   | |15s  | |  by City) |
  +-----------+                                 +-------+ +-----+ +-----------+
```

- **Driver Location Write Path:**
  1. Driver sends GPS ping over persistent WebSocket to WS Gateway -> Location Service (routed by `city_id`).
  2. Location Service computes the driver's H3 resolution-8 hexagonal cell (~0.7 km^2). If the cell changed, it removes `driver_id` from the old cell set and adds it to the new cell set; refreshes the driver's 30s heartbeat TTL.
  3. If the driver is `ON_TRIP`, Location Service also publishes the coordinate to the trip's pub-sub channel (pushed over WebSocket to the matched rider) and asynchronously emits to Kafka for S3 breadcrumb archiving.
- **Ride Request & Matching Path:**
  1. Rider confirms request -> Trip Service creates a `trips` row (`status = REQUESTED`) using the client's `idempotency_key`.
  2. **Stage 1 (Spatial Filter):** Dispatch queries the city's H3 index for `AVAILABLE` drivers matching `vehicle_tier` in the pickup cell + expanding k-ring neighbors (k = 1, 2, 3) until collecting top ~20-30 candidates (<50ms).
  3. **Stage 2 (Road ETA Rank):** Dispatch calls the Road-Routing ETA API in one batched request for those ~20 candidates (not 500!) and sorts by real driving ETA.
  4. **Stage 3 (Exclusive Offer Lock):** Dispatch iterates through ranked candidates, attempting an atomic `SET driver_lock:{driver_id} trip_id NX EX 15`. The first successful lock wins exclusively and pushes the offer to that driver's WS Gateway.
  5. If the driver accepts before 15s, Trip Service atomically transitions `trips` to `DRIVER_ASSIGNED` and marks the driver `ON_TRIP` (removing from available H3 pool). If declined or 15s expires, the lock is released (or auto-expires even if the dispatch worker crashed) and Dispatch moves to candidate #2, up to a 60-90s total search budget.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Geospatial Indexing & Boundary Edge Cases:** H3 hexagonal grids (preferred over QuadTrees for 1.25M/s high-churn moving updates because cell computation is O(1) math with zero tree rebalancing, and preferred over Geohash because all 6 hex neighbors are equidistant with no diagonal distortion). Querying the center cell + k-ring neighbors eliminates boundary misses; two-stage filtering (H3 top-20 -> batched Road ETA API) keeps matching under <5s p99 without overloading routing.
- **Core Bottleneck 2 - Exclusive Driver Locking & Crash Safety:** Atomic `SET NX EX 15` (or single-threaded per-city-zone actor/partitioned matcher) guarantees zero double-assignment when two riders match the same millisecond. The 15s TTL ensures a crashed matcher never leaves a driver locked forever. On acceptance, validating `offer_id` + atomic DB transition prevents late-accept races after timeout.
- **Core Bottleneck 3 - Hot Zones (Stadium Concert Exit) & Flaky Cellular Networks:** When 10K riders flood one H3 cell, coalesce/cache Road ETA matrix calls per `(origin_h3_cell, dest_h3_cell)` for ~15-30s, enforce per-zone matching queues/backpressure with cell-level rate limits, and isolate dispatch workers by metro/zone so other neighborhoods stay healthy. For flaky mobile networks (tunnels, duplicate taps), require `idempotency_key` on all trip state transitions (`arrive -> start -> complete`), never auto-cancel an `ON_TRIP` driver on 30s GPS silence (only mark `AVAILABLE` drivers offline when idle pings stop), and buffer breadcrumbs client-side until reconnect.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT build Dijkstra/Contraction Hierarchies road-routing engines, global bipartite Hungarian/min-cost-max-flow batch matching solvers, surge-pricing ML models, pooled multi-rider routing, or payment/ledger systems.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Separates ephemeral high-churn GPS state (city-sharded in-memory H3/Geohash store with ~30s TTL) from durable trip state (transactional DB) and never writes 1.25M/s pings to Postgres.
  - Uses two-stage filtering (cell + neighbor expansion -> batched road ETA on top K) and solves cell-boundary misses cleanly.
  - Guarantees zero double-assignment with an atomic TTL-bounded driver offer lock, handles matcher crash recovery, and builds an idempotent trip state machine.
- **Lean No Hire Signals:**
  - Writes every 4-second GPS ping to a relational DB (`UPDATE drivers SET lat=?, lon=?`) or relies solely on straight-line Euclidean distance without mentioning road-network ETA.
  - Misses race conditions when two riders pick the same driver simultaneously, or uses a lock without expiry/timeout handling.
  - Forgets to shard by city/metro or misses how a stadium surge overwhelms the routing API and geo shard.
