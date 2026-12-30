# 15 - Ticket Booking System - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/15 - Ticket Booking System.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Browsing events, venues, and near-real-time interactive seat maps.
  - Placing a temporary 10-minute exclusive hold on specific numbered seats (zero double-booking).
  - Converting a valid hold into a confirmed booking upon payment callback, or releasing seats reliably on expiry/cancellation.
  - Gating extreme flash-sale drops fairly with a virtual waiting room and basic bot/per-user ticket caps.
- **Out of scope:**
  - Building a payment processor / ledger from scratch (treat payment gateway as an external PSP API with sync + webhook callbacks).
  - Secondary resale marketplace, dynamic ticket pricing, venue seating-chart authoring tools, and QR/NFC stadium gate scanning.
  - Personalized event recommendations and marketing email/push campaigns.

## Opening Prompt (Given Upfront)

Design an online event ticketing platform like Ticketmaster where users can browse events, pick seats on a venue map, temporarily hold seats during checkout, and complete a booking even during high-demand concert drops.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Seat granularity:** Users select specific numbered seats on a venue seat map (up to 6-8 seats per order, all-or-nothing per hold attempt). General-admission capacity pools can be noted briefly as a simpler case, but numbered seats are the core requirement.
  - **Hold duration:** Temporary exclusive seat hold lasts 10 minutes while the user completes checkout and payment.
  - **Virtual waiting room:** Yes, major on-sale drops must gate waiting fans fairly through a virtual waiting room before letting them into seat selection and checkout.
  - **Seat map freshness:** Browsing event pages and viewing the interactive seat map can be slightly eventually consistent (1-3 seconds staleness is acceptable so reads stay fast), whereas the actual seat hold and booking mutations must be strictly consistent with zero double-booking.
  - **Hold expiry vs. late payment (e.g., 10m 02s):** Treat payment authorization as an external PSP dependency. A booking can only be confirmed if the seat has not been allocated to another buyer. If a payment callback settles right after the hold expired and another user already took the seat, never double-book - trigger an automatic refund/reconciliation flow (bounce whether to include a short server-side grace buffer before releasing seats back to the candidate).
  - **Abuse & fairness limits:** Enforce a per-user purchase cap per event (e.g., max 4-8 tickets per account) and basic bot/rate-limit gating at the edge/waiting room.
- **Scale, Traffic & Payload Numbers**
  - **Flash-sale contention:** Up to 10M waiting users hitting a single 50,000-seat stadium concert the second tickets go live.
  - **Read vs. write profile:** Under normal traffic, ~5K-10K browsing/seat-map reads/sec; during a hot drop, seat-map reads surge to 100K+ reads/sec while the waiting room meters active checkout shoppers down to a sustainable hold/booking rate (e.g., a few thousand hold attempts/sec).
  - **Catalog footprint:** ~100K active events/year, ~500M total seat inventory records/year (~200 bytes/seat row -> ~100 GB/year of raw seat state).
  - **Seat map payload:** A 50K-seat venue map split into ~1-2 MB static venue geometry plus ~25-50 KB compact dynamic seat-availability payload per event.
- **Non-Functional SLOs & Consistency**
  - **Correctness:** STRICT zero double-booking; at any instant, a seat belongs to at most one active hold or confirmed booking.
  - **Latency:** <200ms p99 for browsing and seat-map reads; <500ms p99 for seat hold attempts.
  - **Availability & resilience:** Browsing, waiting room, and checkout must survive 100x flash-sale traffic bursts without crashing the primary booking store.
  - **Consistency split:** Eventual consistency (1-3s) for event catalog and seat-map reads; strong consistency (atomic, zero double-booking) for seat holds, releases, and booking confirmations.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Users browse and enter on-sales globally; each event belongs to a single venue region (a single authoritative region per event with multi-AZ HA is acceptable).
  - **Clients:** Web browsers and mobile apps over HTTPS.
  - **Out of scope:** User authentication/identity providers, internal payment ledger implementation, tax calculation, ticket transfer/resale, and offline box-office terminals.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Seat concurrency control (pessimistic DB row locks `SELECT ... FOR UPDATE` vs. optimistic CAS `WHERE status='AVAILABLE' OR expires_at < NOW()` vs. Redis distributed lock + DB commit):** Ask how each handles 1,000 users clicking the exact same front-row seat simultaneously and what happens if a cache node fails.
- **Hold expiration strategy (lazy check on write + background sweeper vs. Redis TTL keyspace notifications vs. delayed message queue):** Ask what happens if a sweeper lags by 30 seconds or a Redis eviction fires late.
- **Waiting room implementation (edge/CDN token queue + admission controller vs. Kafka/Redis sorted-set queue):** Ask how 10M waiting clients are held without exhausting origin connections and how queue tokens are verified so users cannot bypass the queue.
- **Live seat map serving (short-TTL CDN/Redis cache + change events vs. direct read replicas):** Ask how 100K reads/sec for one hot event stays under <200ms p99 without hammering the primary DB.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - Preventing Double-Booking & Multi-Seat Deadlocks:** "A fan selects 4 adjacent seats `[A12, A13, A14, A15]` while another fan selects `[A15, A14, A13, A12]` at the exact same millisecond. Walk through your exact DB schema and transaction to guarantee zero double-booking AND prevent deadlocks. What happens if 500 users click seat `A12` at once?"
- **Probe 2 - Virtual Waiting Room & Traffic Shedding (Wrench: 10M Fans + Bots at 10:00:00 AM):** "Ten million users refresh the Taylor Swift page at 10:00:00 AM, and bots try to hit `/api/holds` directly to skip the line. How do you queue users fairly at the edge, issue unforgeable admission tokens, meter entry rate dynamically as checkout slows down, and shed load cleanly?"
- **Probe 3 - Hold Expiry vs. Late Payment (Wrench: Payment Succeeds at 10m 02s):** "User A holds seats until 10:10:00, clicks Pay at 10:09:58, and the external PSP takes 4 seconds to respond `SUCCEEDED` at 10:10:02. Meanwhile, User B tries to grab those seats at 10:10:01. Trace both paths: how do you prevent double-booking, avoid charging User A for seats they didn't get, and make booking confirmation idempotent if the PSP sends duplicate webhooks?"
- **Probe 4 - Live Seat Map at 100K Reads/s:** "With 50,000 seats changing status thousands of times per minute during an on-sale, how do you serve the seat map at 100K reads/sec under <200ms p99 without touching the primary booking DB, and how do you handle the UX when a user clicks a seat that looked green 1 second ago?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if 10M users all hit your booking database directly at 10:00 AM, or trace two users simultaneously running `SELECT status` then `UPDATE status = 'HELD'` on the same seat."
- **Level 2 (Constraint/Property):** "Read traffic for browsing is 100x larger than actual successful holds and tolerates 1-3 seconds of staleness, while seat ownership transitions must be atomic and strictly serialized per seat."
- **Level 3 (Conceptual Pivot):** "Put a virtual waiting room with signed admission tokens in front of checkout, serve seat maps from a cached/event-updated read projection decoupled from the primary DB, and enforce atomic conditional transitions (with canonical seat-ID ordering and lazy + active expiry) on the booking DB."
- **Level 4 (Direct Rescue):** "Gate flash sales with an edge/Redis virtual waiting room issuing short-lived signed admission tokens; separate cached seat-map reads (CDN/Redis updated via CDC/events) from an event-sharded ACID DB using conditional updates (`WHERE status='AVAILABLE' OR hold_expires_at < NOW()`) in sorted `seat_id` order; handle late payment callbacks via a brief server grace window plus idempotent confirmation or automatic refund if the seat was already re-held."

## Optimal Clarifying Questions (Candidate Checklist)

- **Seat selection granularity and order limits:** Do users pick specific numbered seats on a venue map or general-admission capacity pools, and how many seats can one order hold? Default assumption: specific numbered seats (up to 6-8 per order, all-or-nothing hold), per-user cap per event.
- **Hold duration and payment boundary:** How long is a temporary checkout hold, and should we treat the payment gateway as an external PSP? What if payment succeeds seconds after the hold expires? Default assumption: 10-minute hold, external PSP with sync + webhook callbacks, strict zero double-booking (refund if seat already re-allocated).
- **Flash-sale scale and virtual waiting room:** What is peak concurrency for a mega concert drop, and is a virtual waiting room expected to gate checkout? Default assumption: 10M waiting users hitting a 50K-seat stadium, 100K+ seat-map reads/s, waiting room meters checkout writes to ~2K-5K hold attempts/s.
- **Consistency split (browsing vs. booking):** Can seat-map browsing tolerate 1-3 seconds of staleness so reads scale separately from bookings? Default assumption: yes, 1-3s eventual consistency for seat maps (<200ms p99), strict strong consistency for holds/bookings (<500ms p99).
- **Geographic homing:** Can each event's authoritative seat inventory live in one primary cloud region (multi-AZ)? Default assumption: yes, global CDN for browsing/waiting room, single authoritative multi-AZ region per event.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Normal traffic: ~10K browsing/seat-map reads/s, ~200-500 hold/booking writes/s.
  - Flash-sale peak: 10M waiting fans in edge waiting room (polling every 5-10s = ~1M-2M edge polls/s handled at CDN/edge, never hitting origin); ~100K+ seat-map reads/s; waiting room meters admitted shoppers to ~2K-5K hold attempts/s (~200-1,000 confirmed bookings/s peak).
- **Bandwidth:**
  - Static venue geometry (~1-2 MB) served entirely from CDN (negligible origin bandwidth).
  - Dynamic seat-map availability (~25 KB compressed for 50K seats): 10K/s normal = 250 MB/s; 100K/s flash-sale peak = 2.5 GB/s edge egress (with 1-2s CDN/Redis caching, origin sees <100 req/s per hot event).
- **Storage over 5 Years:**
  - Seat inventory: 100K events/year * ~5,000 avg seats = 500M seat rows/year * 200 B = ~100 GB/year raw (~300 GB/year at 3x replication).
  - Orders/bookings (~200M/year * 1 KB) = ~200 GB/year raw.
  - Total 5-year transactional storage: ~1.5 TB raw (~4.5 TB replicated). The bottleneck is **extreme hot-row contention**, not storage volume.
- **Hot Cache & Memory Estimate:**
  - Virtual waiting room for 10M users (~64 B per queued user token/rank) = ~640 MB RAM (~2 GB replicated in sharded Redis/edge store).
  - Dynamic seat-map state: 50K seats * ~20-40 B in Redis = ~1-2 MB per stadium (~25-50 KB compressed snapshot); 100 concurrent hot on-sales = ~200 MB RAM.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTPS APIs:**
  - `POST /v1/waiting-room/{event_id}/join` -> `{queue_token, position, poll_after_s}` (returns signed JWT `admission_token` once admitted)
  - `GET /v1/events/{event_id}/seat-map` -> `{static_svg_url, availability_version, seat_status_bitmap}`
  - `POST /v1/events/{event_id}/holds` (requires valid `admission_token`, `idempotency_key`, `seat_ids[]`) -> `{hold_id, expires_at}`
  - `POST /v1/holds/{hold_id}/checkout` (`payment_token, idempotency_key`) -> `{booking_id, status}`
  - `POST /v1/webhooks/psp` (signed async PSP callback -> idempotent booking confirmation or auto-refund)
- **Storage Choices & Rationale:**
  - **Event-Sharded ACID Relational DB (PostgreSQL) for seats, holds, and bookings:** Storage is tiny (~100 GB/year), and ACID conditional updates on `event_seats` guarantee strict zero double-booking across multi-seat transactions.
  - **Redis + CDN Edge for waiting room & seat-map read projection:** Absorbs 10M waiting users and 100K/s seat-map reads completely away from Postgres.
- **Tables, Keys & Sharding:**
  - Sharding key: `event_id` (all 50K seats for one event live on the same DB shard so a multi-seat hold is a single-shard local ACID transaction).
  - `event_seats`: PK `(event_id, seat_id)`, columns `(status: AVAILABLE | HELD | BOOKED, hold_id, hold_expires_at, user_id, version)`. Index on `(event_id, status, hold_expires_at)` for fast background sweeper cleanup.
  - `bookings`: PK `booking_id`, columns `(event_id, user_id, hold_id, idempotency_key UNIQUE, psp_charge_id, status, created_at)`. Secondary index `(event_id, user_id)` to enforce the per-user ticket cap (e.g., max 6 tickets).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  10M Fans (Browser / Mobile)
              |
              v
  +---------------------------+      static SVG/JSON + 1-2s dynamic map
  | Edge CDN + Bot / Rate     | ----------------------------------------+
  | Limiter + Waiting Room    |                                         |
  | (FIFO Queue -> Signed JWT)|                                         v
  +---------------------------+                                +----------------+
              | admitted (~5K/s, valid JWT)                    | Redis Seat-Map |
              v                                                | Read Cache     |
  +---------------------------+                                +----------------+
  | Booking & Hold Service    |                                         ^
  | (Verify JWT + User Cap)   |                                         | CDC /
  +---------------------------+                                         | Kafka
        |                |                                              |
        | atomic hold    | PSP charge + webhook                         |
        v                v                                              |
  +---------------+   +--------------+                                  |
  | Event-Sharded |   | External PSP |                                  |
  | Postgres DB   |---+ (Sync + Hook)|                                  |
  +---------------+   +--------------+
        ^
        | periodic cleanup (backup to lazy expiry)
  +-------------------+
  | Hold Sweeper Job  |
  +-------------------+
```

- **Read Path (Seat Map at 100K Reads/s):**
  1. Static venue map geometry loads from CDN (`Cache-Control: immutable`).
  2. Dynamic seat availability (`GET /seat-map`) is served from CDN (1-2s TTL) backed by Redis. Every hold/confirm/release in Postgres emits a CDC/outbox event updating the Redis availability bitmap for that `event_id` asynchronously. Zero seat-map reads ever hit Postgres.
- **Write Path (Hold -> Pay -> Confirm):**
  1. Edge Waiting Room admits users in FIFO order at a rate dynamically paced by Booking DB CPU/latency, issuing an HMAC-signed short-lived `admission_token` bound to `(user_id, event_id)` so bots cannot bypass the queue.
  2. Booking Service verifies the `admission_token`, checks the per-user ticket cap, **sorts `seat_ids` in ascending canonical order** (preventing AB/BA deadlocks), and runs one ACID transaction:
     `UPDATE event_seats SET status='HELD', hold_id=:h, hold_expires_at=NOW()+'10m', user_id=:u WHERE event_id=:e AND seat_id IN (:sorted_ids) AND (status='AVAILABLE' OR (status='HELD' AND hold_expires_at < NOW()))`.
  3. If `rows_updated != len(seat_ids)`, roll back immediately and tell the user those seats were just taken (all-or-nothing, zero double-booking).
  4. User pays via external PSP. On confirmation (sync response or deduplicated PSP webhook), Booking Service atomically transitions `status = 'BOOKED'` ONLY `WHERE hold_id = :h AND status = 'HELD'`.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Zero Double-Booking, Deadlocks & Lazy Expiry:** Sorting `seat_ids` before acquiring row locks eliminates multi-seat deadlocks (`[A12..A15]` vs `[A15..A12]`). Checking `hold_expires_at < NOW()` inline inside the conditional `UPDATE` (lazy expiry) guarantees expired seats become immediately claimable even if a background sweeper lags; the background sweeper still runs every ~10s to emit release events so the Redis seat map turns seats green again. Under 500 concurrent clicks on seat `A12`, `NOWAIT` or conditional CAS fails losers fast instead of piling up lock queues.
- **Core Bottleneck 2 - Late Payment at 10m 02s:** Enforce a brief server-side grace buffer (e.g., show 10:00 countdown to the user, but set `hold_expires_at` to 10:30 or 11:00 internally, and refuse starting new PSP charges after 9:55). If a PSP webhook still settles after the seat was legally re-held by User B, the conditional `WHERE hold_id = :h AND status = 'HELD'` matches 0 rows -> **never double-book**; log an exception and trigger an automatic idempotent PSP refund for User A.
- **Core Bottleneck 3 - Virtual Waiting Room & Traffic Shedding:** Holding 10M users at the CDN/edge (Cloudflare/Akamai Worker + Redis sorted set/counter queue) prevents origin socket exhaustion. Dynamic admission throttling lowers entry rate when DB latency spikes, and signed JWT admission tokens checked at the API gateway block direct `/api/holds` bot bypasses.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design a custom payment ledger or card-network gateway, secondary ticket resale exchanges, dynamic surge-pricing algorithms, ML bot-fingerprinting pipelines, or offline stadium QR gate sync.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Explicitly decouples 100K/s eventually-consistent seat-map reads (CDN + Redis updated via CDC/events) from strongly-consistent ACID seat holds on an `event_id`-sharded DB.
  - Prevents both double-booking AND multi-seat deadlocks (canonical `seat_id` sort + conditional `UPDATE` with inline expiry check) and handles the 10m 02s late-payment race with a grace buffer + automatic refund fallback.
  - Designs a real edge-level virtual waiting room with signed unforgeable admission tokens and dynamic backpressure.
- **Lean No Hire Signals:**
  - Runs non-atomic `SELECT status` followed by `UPDATE status` or relies solely on a Redis lock without a durable DB uniqueness/conditional check.
  - Lets 10M waiting users or 100K/s seat-map refreshes hit the primary booking database directly.
  - Forgets multi-seat deadlock prevention, ignores the late-payment-after-expiry race, or treats hold release as relying exclusively on a cron sweeper.
