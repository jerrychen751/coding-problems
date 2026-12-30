# 33 - Hotel / Airline Reservation System - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Searching available inventory across multi-night date ranges (or multi-leg itineraries), viewing room/fare details and prices, holding and confirming reservations with strict concurrency control and configurable overbooking limits, cancellations/modifications, and syncing inventory with external partners.
- **Out of scope:** Payment card processing internals (treat PSP as an external API), full loyalty/points accounting, dynamic ML revenue-pricing algorithms, and travel reviews/photos/media pipelines.

## Opening Prompt (Given Upfront)

Design a reservation system that lets travelers search availability and book hotel rooms or flights without overselling inventory.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Domain focus: if the candidate asks whether to focus on hotels or airlines, tell them to design primarily for hotel room-night reservations (multi-night date ranges, multiple room types per property, booking 1+ rooms) while keeping the architecture general enough to explain how multi-leg airline flight segments map onto the same multi-resource reservation pattern.
  - Core user flows: search availability by location + check-in/check-out dates + guest count; view property room types and nightly pricing; reserve rooms (with a 10-15 minute temporary checkout hold before payment confirmation that releases inventory automatically if unpaid); cancel or modify an existing reservation.
  - Inventory granularity: bookings are for interchangeable room-type counts per night (e.g., 20 "King Deluxe" rooms on May 10), not pre-assigned physical room numbers (physical room assignment happens at front-desk check-in). Average stay is ~3 nights (typical range 1-14 nights, hard cap 30 nights). For airline flights, bookings reserve seat-class buckets across one or more flight legs, with optional seat-map selection.
  - Overbooking policy: properties/airlines may configure a small explicit overbooking allowance (e.g., 105% or 110% of physical capacity) to absorb cancellations/no-shows; the system must strictly enforce zero overselling past that configured policy ceiling.
  - Partner sync: properties also receive bookings and inventory updates from external distribution partners (OTAs / GDS partners) that must stay synchronized with direct bookings.
  - Duplicate client retries (e.g., user clicks "Book" twice on flaky mobile network) must not create double bookings or double charges; if the external payment gateway times out with an unknown status, the hold must stay pending and reconcile via idempotent payment lookup rather than double-charging or silently releasing a paid room.
- **Scale, Traffic & Payload Numbers**
  - Inventory catalog: 500,000 hotel properties (~5 room types per property on average -> ~2.5M room-type entities; rolling 365-day booking horizon -> ~913M room-type-date inventory rows) and/or 100,000 daily flights (~36.5M flight-date instances/year).
  - Read-to-write ratio: 1,000:1 search-to-book ratio.
  - Traffic volume: ~1M confirmed bookings/day (~12 bookings/sec avg, ~100-200 bookings/sec peak during holiday sales; assuming ~3x checkout-hold-to-confirm ratio -> ~35 holds/sec avg, ~300-600 holds/sec peak) and ~1B availability searches/day (~12,000 search QPS avg, ~50,000 search QPS peak).
  - Payload size: search response ~10 KB avg (range 5-20 KB for 20-50 available properties with starting rates); booking record ~2 KB; keep booking history for 7 years for tax/compliance.
- **Non-Functional SLOs & Consistency**
  - Consistency: strong consistency on the booking/confirmation path (never exceed configured inventory + overbooking limit across any night in the requested stay); eventual consistency (a few seconds of staleness) is acceptable on the high-QPS search results list as long as availability is re-verified atomically at booking time.
  - Latency targets: search availability p99 < 300 ms; booking/hold confirmation p99 < 500 ms (excluding external payment gateway latency).
  - Availability target: 99.95% for search, 99.99% for booking confirmation.
  - Durability: zero loss of confirmed reservations (RPO = 0).
- **Geography, Clients & Out-of-Scope Components**
  - Global web and mobile users plus external B2B partner APIs; bookings spike around regional holidays and major local events (e.g., Super Bowl, Taylor Swift concert weekend in one city).
  - Out of scope: payment gateway internals (assume an external idempotent charge API), user auth/profiles, hotel review/photo CMS, and email/SMS notification delivery internals.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Concurrency control on room-nights (optimistic locking with version/CAS vs. pessimistic row locks vs. conditional `UPDATE ... WHERE reserved + qty <= limit`):** If asked which locking strategy to use, reflect back: "How do those approaches behave under low contention vs. a flash crowd competing for the last 5 rooms in one hotel, and which would you recommend?"
- **Inventory data model (one row per `(hotel_id, room_type_id, date)` vs. interval/date-range booking rows vs. per-room calendar bitmaps):** Do not choose the schema; ask how multi-night availability queries and atomic multi-night decrements work in each representation.
- **Availability caching strategy (short-TTL cache vs. write-through/CDC invalidation vs. bitmap/precomputed calendar cache):** Ask how stale search results interact with the booking path and how cache invalidation behaves when a 7-night booking updates 7 separate dates.
- **External GDS / partner synchronization (push webhooks vs. pull/polling sync vs. real-time reservation-time availability check):** Ask how to minimize double-booking windows with slow third-party partner systems.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Multi-night deadlock and partial-date race (Key Challenge: date-range inventory modeling & concurrency):**
  - Probe: "User A books May 10-12 and User B books May 11-13 for the last available King room at the same hotel at the exact same millisecond. Walk through exact SQL/storage operations and explain why neither gets a partial booking and why the two transactions cannot deadlock."
  - Signal: Locks or updates `(hotel_id, room_type_id, date)` rows in deterministic sorted date order (or single atomic multi-row conditional update + row-count check inside one DB transaction), rolling back all nights if any night fails the capacity check.
- **Search cache staleness during a city-wide event spike (Key Challenge: caching availability safely):**
  - Probe: "A major concert is announced in Austin and 30,000 search QPS hit Austin hotels for one weekend. Almost all rooms sell out within 3 minutes, yet your search cache keeps showing 'available' and thousands of users fail at checkout. How do you protect the primary DB and reduce checkout failures?"
  - Signal: Separates read-heavy search index/cache from transactional inventory DB; uses event-driven invalidation (CDC / message queue) specifically when remaining count hits 0 (or crosses a low-inventory threshold), plus request coalescing and short TTLs for hot dates.
- **External GDS partner race condition (Key Challenge: GDS partner sync):**
  - Probe: "A hotel allocates 10 rooms shared between your platform and an external GDS partner that only sends inventory updates every 60 seconds. Two users book the 10th room simultaneously: one on your site and one via the partner. How do you minimize and resolve this?"
  - Signal: Compares pooled real-time check-and-hold API calls to the partner PMS vs. pre-allocated room allotments per channel + asynchronous reconciliation/re-accommodation workflows when true real-time locking is unsupported by legacy GDS systems.
- **Extending to multi-leg airline itineraries (Wrench):**
  - Probe: "Now suppose the user books a 2-leg connecting flight (ATL -> ORD -> SEA) where Leg 1 and Leg 2 live on different shards. How does your booking transaction change so you never confirm Leg 1 without Leg 2?"
  - Signal: Discusses sharding choice vs. cross-shard reservation workflow (two-phase reserve/confirm with short-lived holds and compensating release on leg failure, or saga with idempotent retries).

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Suppose a hotel has 1 room left on May 10 and May 11, and 100 users try to book May 10-12 at once. Where in your design is the exact check-and-decrement enforced?"
- **Level 2 (Constraint/Property):** "Search traffic is 1,000x larger than booking traffic, and checking availability across date ranges is very different from checking a single seat. Which path needs strict serializability and which path can tolerate a few seconds of staleness?"
- **Level 3 (Conceptual Pivot):** "Model inventory as discrete `(property_id, room_type_id, date)` rows with `total_inventory`, `overbook_limit`, and `reserved_count` so a multi-night stay becomes a bounded multi-row atomic transaction, and serve search from a separate read-optimized index updated asynchronously."
- **Level 4 (Direct Rescue):** "Store one inventory row per `(hotel_id, room_type_id, date)` in a sharded relational DB (sharded by `hotel_id` so all dates of one hotel sit on one shard). Execute multi-night holds inside one local ACID transaction with conditional updates (`reserved + qty <= capacity * overbook_factor`) ordered by date plus an idempotency key, and serve the 1,000:1 search traffic from an asynchronously updated search/cache tier that invalidates aggressively when a room-date sells out."

## Optimal Clarifying Questions (Candidate Checklist)

- **Domain & inventory unit:** "Should we focus primarily on hotel multi-night room-type bookings or airline multi-leg flights, and are we reserving room-type counts per night rather than specific room numbers?" (Default to propose: hotel room-type counts per night, keeping the multi-resource pattern applicable to multi-leg flights.)
- **Overbooking & checkout holds:** "Is an explicit configurable overbooking margin (e.g., 105-110%) required, and do users get a temporary checkout hold while entering payment details?" (Default to propose: configurable per-property overbook limit enforced strictly, plus a 10-15 minute hold that auto-expires if unpaid.)
- **Scale & read/write asymmetry:** "What are the daily search and booking volumes, catalog size, and booking horizon?" (Default to propose: 500K properties, 365-day horizon, 1B searches/day vs. 1M bookings/day = 1,000:1 read/write ratio.)
- **Consistency split:** "Can search results tolerate a few seconds of staleness as long as the booking path is strongly consistent and re-verifies every night atomically?" (Default to propose: yes - eventual consistency on search, strict ACID consistency on hold/confirm.)
- **External partners & payments:** "Do we need to sync inventory with external OTA/GDS partners, and should we treat payment processing as an external idempotent API?" (Default to propose: yes to both.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read & Write QPS:**
  - Availability search: 1B searches/day / 86,400s ~= 11,600 (~12,000) QPS avg; ~50,000 QPS peak.
  - Confirmed bookings: 1M bookings/day / 86,400s ~= 12 bookings/sec avg; 100-200 bookings/sec peak.
  - Checkout holds (~3x hold-to-confirm ratio): ~35 holds/sec avg; 300-600 holds/sec peak.
  - Inventory row updates (avg 3 nights/booking): ~105 row updates/sec avg for holds + ~36/sec for confirms (~1,000-2,000 row updates/sec peak).
- **Storage Over Retention Window:**
  - Active room-night inventory: 500,000 hotels * 5 room types * 365 days = 912.5M (~913M) rows. At ~100 bytes/row -> ~91 GB raw (~200-250 GB with primary/secondary indexes).
  - Booking history (7-year compliance retention): 1M/day * 365 * 7 = 2.56B records * 2 KB ~= 5.1 TB raw (~8-10 TB with indexes).
  - Hotel & room catalog metadata: 500K hotels * 10 KB + 2.5M room types * 2 KB ~= 10 GB.
- **Network Bandwidth:**
  - Search egress (dominant): 12,000 QPS * 10 KB = 120 MB/sec avg; 50,000 QPS * 10 KB = 500 MB/sec peak (up to 1 GB/sec for 20 KB pages).
  - Booking traffic: 600 peak hold/book QPS * 2 KB = 1.2 MB/sec (trivial).
- **Hot Cache / Memory Sizing:**
  - Rolling 90-day inventory window (serves > 80% of all searches): 91 GB * (90/365) ~= 22.5 GB raw -> easily fits in a 64-128 GB Redis/search cache cluster alongside geo-filtered city availability indexes.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core REST/RPC API:**
  - `GET /v1/search?city=&check_in=&check_out=&guests=&rooms=&cursor=` -> list of available hotels with lowest nightly rate (from Search/Cache tier)
  - `GET /v1/hotels/{hotel_id}/availability?check_in=&check_out=&rooms=` -> real-time room-type availability & nightly rates
  - `POST /v1/holds` (`Idempotency-Key` header, `{hotel_id, room_type_id, check_in, check_out, qty, user_id}`) -> `{hold_id, expires_at, total_price}`
  - `POST /v1/reservations/{hold_id}/confirm` (`Idempotency-Key`, `{payment_token}`) -> `{reservation_id, status}`
  - `DELETE /v1/reservations/{reservation_id}` -> cancels reservation and releases room-night counts atomically
- **Database Choice & Schema:**
  - **Transactional Store (Sharded Relational DB, e.g., PostgreSQL / MySQL InnoDB):** ACID transactions are mandatory for atomic multi-night decrements and strict overbooking enforcement.
  - **Sharding Key:** Shard by `hotel_id`. Every room type, inventory night, hold, and reservation for a single hotel lives on one shard, so multi-night hotel bookings execute as fast single-shard local ACID transactions with zero distributed 2PC!
  - **Core Tables & Keys:**
    - `room_inventory`: PK `(hotel_id, room_type_id, date)` -> `total_inventory, overbook_limit, reserved_count, held_count, nightly_price, version`.
    - `reservations`: PK `(hotel_id, reservation_id)` -> `user_id, room_type_id, check_in, check_out, qty, status (HELD|CONFIRMED|CANCELED|EXPIRED), hold_expires_at, idempotency_key, payment_intent_id, created_at`.
    - Unique secondary index on `(hotel_id, idempotency_key)` for exact retry deduplication; secondary index on `(user_id, created_at)` (in a user-sharded lookup index or global secondary index) for "My Trips", plus partial index on `(status, hold_expires_at) WHERE status = 'HELD'` for hold-expiration sweeps.
  - **Search / Read Store:** Elasticsearch / OpenSearch (geo + amenities + date-availability summary) + Redis cache for hot `(city, check_in, check_out)` queries and per-hotel availability bitmaps/counts, updated asynchronously via Change Data Capture (CDC) from the transactional DB.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Travelers / Mobile / Web                              External OTAs / GDS
        |                                                       |
        v                                                       v
  +-------------------+                                 +----------------+
  | API Gateway / LB  |                                 | Partner Sync   |
  +----+---------+----+                                 | Service (Push/ |
       |         |                                      | Allotment)     |
   Search      Hold/Book                                +-------+--------+
   (50K QPS)   (600 QPS)                                        |
       |         |                                              |
       v         v                                              v
  +----------+  +-------------------+    Idempotent    +-----------------+
  | Search   |  | Reservation &     |----------------->| External PSP    |
  | Service  |  | Inventory Service |                  | (Payment API)   |
  +----+-----+  +---------+---------+                  +-----------------+
       |                  | Single-shard ACID Txn
       v                  v (sharded by hotel_id)
  +----------+  +-------------------+      CDC / Outbox      +-----------+
  | Redis +  |  | Sharded RDBMS     |----------------------->| Kafka     |
  | Search   |<-| (room_inventory,  |   Async cache/search   +-----+-----+
  | Index    |  |  reservations)    |   invalidation &             |
  +----------+  +-------------------+   hold-expiry worker         v
                                                             Partner Webhooks
```

- **Write Path (Hold -> Pay -> Confirm):**
  1. Client calls `POST /v1/holds` with an `Idempotency-Key`.
  2. Reservation Service routes by `hotel_id` to one RDBMS shard and opens a single local ACID transaction:
     - Checks `idempotency_key` (returns existing hold if retried).
     - Executes a deterministic date-ordered conditional update across all nights `d in [check_in, check_out)`:
       `UPDATE room_inventory SET held_count = held_count + :qty WHERE hotel_id = :h AND room_type_id = :rt AND date >= :in AND date < :out AND (reserved_count + held_count + :qty) <= overbook_limit`.
     - Verifies `affected_rows == num_nights`. If fewer rows matched, any night lacked capacity -> `ROLLBACK` all nights cleanly and return `409 Conflict`.
     - Inserts `reservations` row with `status = 'HELD'`, `hold_expires_at = now + 15m`, plus an outbox event, and commits.
  3. Client submits payment (`POST /v1/reservations/{hold_id}/confirm`). Service calls the external PSP with `reservation_id` as the payment idempotency key (outside the DB transaction so DB locks are never held across external HTTP calls!).
  4. On payment success, a second short local ACID transaction verifies `status = 'HELD'` (or re-checks capacity if expired), flips `status = 'CONFIRMED'`, moves `qty` from `held_count` to `reserved_count`, and emits a CDC event.
  5. A background sweeper (or delayed-queue worker) expires stale `HELD` rows past `hold_expires_at` by decrementing `held_count` atomically.
- **Read Path (Search & Property Detail):**
  1. `GET /v1/search` hits Redis (for popular city + date pairs with short 30-60s TTL + request coalescing) or the Search Index (geo + filters + availability bitmask/counts) without ever touching the primary transactional RDBMS.
  2. CDC events from the RDBMS push immediate invalidations into Redis and the Search Index specifically when a room-type-date crosses `remaining == 0` (sold out) or transitions from `0 -> >0` (cancellation), eliminating most stale-availability checkout failures.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Atomic Multi-Night Concurrency Without Deadlocks:** Two overlapping stays (May 10-12 and May 11-13) can deadlock if rows are locked in arbitrary order. Executing a single conditional `UPDATE ... WHERE (reserved + held + qty) <= overbook_limit` (or `SELECT ... FOR UPDATE ORDER BY date ASC`) inside one `hotel_id`-local transaction enforces deterministic lock ordering, prevents deadlocks, and checks `affected_rows == num_nights` for all-or-nothing atomicity. Conditional updates beat optimistic CAS retries under flash crowds because retries spin uselessly when 100 users fight over the last 5 rooms.
- **Core Bottleneck 2 - Protecting the Booking DB During 50K QPS Event Spikes:** Separating the 1,000:1 search workload onto a read-optimized search/cache tier ensures 50K search QPS never starve 200 booking TPS. Event-driven sellout invalidation (triggered via CDC when `remaining == 0`) plus single-flight request coalescing prevents cache stampedes during concert/Super Bowl announcements.
- **Core Bottleneck 3 - Partner Sync & Multi-Leg Airline Generalization:** For legacy GDS/OTA partners that cannot participate in real-time locking, use channel allotments (pre-allocated room blocks per channel with dynamic rebalancing) or synchronous partner check-and-hold APIs for pooled inventory, backed by an automated reconciliation/re-accommodation workflow. For multi-leg flights where Leg 1 and Leg 2 live on different shards, replace the single-shard transaction with a short-lived Saga/reserve-confirm workflow: place independent 10-minute holds on each leg, and if Leg 2 fails, run an idempotent compensating release on Leg 1.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Distributed 2PC across hotel shards (unnecessary when sharded by `hotel_id`, since a hotel booking only touches one hotel).
  - Real-time ML dynamic revenue-management pricing engines or multi-currency FX settlement ledgers.
  - Physical room-assignment optimization algorithms (front-desk Tetris) or full travel review/media CDN pipelines.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Models inventory as discrete `(hotel_id, room_type_id, date)` rows with explicit `overbook_limit`, `held_count`, and `reserved_count`, sharded by `hotel_id` so multi-night stays are single-shard ACID transactions.
  - Prevents deadlocks and partial bookings via sorted date lock ordering + `affected_rows == num_nights` verification, and keeps external payment gateway calls outside the DB transaction using two-step hold + confirm with idempotency keys.
  - Decouples the 1,000:1 search path from the transactional DB using a search/cache tier with sellout-triggered CDC invalidation.
  - Explains how the pattern extends cleanly to multi-leg flights (saga/reserve-confirm across flight shards) and discusses practical GDS sync tradeoffs (allotments vs. real-time check).
- **Lean No Hire signals:**
  - Stores only reservation start/end interval rows and queries `COUNT(*)` overlapping bookings on every request without locking gaps, allowing race conditions and overselling.
  - Holds database row locks open while making synchronous HTTP calls to the external payment gateway.
  - Routes 50,000 search QPS directly to the primary booking SQL database or relies solely on naive 5-minute TTL caches without sellout invalidation.
  - Misses client retry idempotency or forgets to release abandoned checkout holds.
