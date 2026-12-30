# 23 - Live Commenting and Presence System - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Real-time live chat overlay for massive single-room broadcasts, fan-out to millions of concurrent viewers, handling comment floods (slow-mode and sampling), approximate concurrent viewer count (presence), and moderator message deletion/user bans.
- **Out of scope:** Video ingestion, transcoding, and HLS/DASH media playback delivery, monetization/donations/super-chats payment processing, full post-stream VOD chat replay analytics, and rich emoji/sticker marketplace management.

## Opening Prompt (Given Upfront)

Design a live commenting and viewer-presence system for a video streaming platform so viewers watching the same live broadcast can send comments, see messages in real time, and view the live concurrent viewer count.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Core features:** Viewers join a live stream room, receive live comments as they are posted, post their own text comments (up to 500 characters), and see the stream's live concurrent viewer count.
  - **Viewer list vs. count:** Show only the aggregate concurrent viewer count, not an exhaustive roster of all viewer usernames.
  - **Moderation:** Stream moderators can delete an individual comment (which should disappear from viewers' screens within 1-2s) and mute or ban a user from posting in that room (enforced within 1-2s across all regions).
  - **Chat floods:** During extreme comment bursts, the platform enforces slow-mode (e.g., 1 message per user every 5-30s) and drops or samples excess comments down to a human-readable display rate (~20-50 comments/s per room) while always preserving moderator, creator, and VIP messages.
  - **History on join:** Newly joining viewers only need the most recent few seconds (or last ~20 messages) to populate the chat box; full historical scrollback is not required during the live broadcast.

- **Scale, Traffic & Payload Numbers**
  - **Concurrency:** Up to 20M concurrent viewers platform-wide across ~50,000 active live streams at peak, with up to 5M concurrent viewers in a single mega-stream room.
  - **Comment write rate:** Up to 50K comments/s peak in a single mega-room; ~50K comments/s average and ~200K comments/s peak platform-wide (most small streams see under 100 comments/s).
  - **Payload size:** Average comment event is ~300 bytes (range 200 to 500 bytes: comment ID, user ID, display name, badges, text, timestamp).
  - **Viewer count refresh:** Updating the displayed viewer count every 5 to 10 seconds is acceptable.
  - **Retention:** Live comments require 30-day retention for moderation audit and VOD replay export; brief archival lag (seconds to minutes) is acceptable so live delivery stays fast.

- **Non-Functional SLOs & Consistency**
  - **Broadcast latency:** Under 500ms p99 from comment submission to delivery on viewer screens globally.
  - **Viewer count accuracy:** Approximate counts within roughly 1% to 5% of true concurrency are acceptable; exact real-time counts are not required.
  - **Ordering:** Best-effort per-room ordering (comments should appear in roughly chronological order without jarring jumps); strict global total ordering across regions is not required.
  - **Availability & failure behavior:** 99.95%+ availability; high availability is prioritized over strong consistency for chat display and viewer counts. Dropping excess normal comments during extreme overload is acceptable, whereas moderation deletes and bans must never be sampled out; disconnected clients auto-reconnect with jittered backoff.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global audience across multiple regions watching the same live room simultaneously.
  - **Clients:** Web browsers, iOS/Android mobile apps, and smart TVs (read-only on many TVs).
  - **Out of scope:** Video/audio streaming pipeline, authentication/account creation, payment flows for paid pinned messages, and ML toxicity model training.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Client transport protocol (WebSockets vs. SSE vs. HTTP long polling):** If the candidate asks which protocol to use, bounce it back: ask what tradeoffs they see for mostly read-only viewers, firewall traversal, bidirectional posting, and gateway memory footprint.
- **Broadcast fan-out architecture (flat pub-sub vs. hierarchical regional fan-out tree):** Ask how each topology behaves when 5M connections across 200+ gateway servers subscribe to a single hot room ID.
- **Viewer count computation (exact per-user set vs. gateway connection aggregation vs. heartbeat sketches):** Ask how they avoid turning presence heartbeats from 5M viewers into a 500K+ writes/s database bottleneck.
- **Comment storage path (synchronous DB write before fan-out vs. async persistence):** Ask what happens to the <500ms broadcast SLO and database load at 50K comments/s peak.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **50K comments/s chat flood on a 5M-viewer room:** A celebrity stream hits 50K comments/s while 5M viewers are connected. Even if your servers can handle 50K writes/s, pushing 50K messages/s to 5M clients means 250 billion deliveries/s and freezes mobile apps. How do you protect both your edge fan-out network and client devices while still letting VIP/moderator messages through?
- **Global fan-out bottleneck on a single hot room:** Walk through the exact hop-by-hop path from a user posting a comment in Tokyo to 5M viewers spread across US, Europe, and Asia. If one central broker holds the topic for that room, where does network egress saturate first?
- **Presence count accuracy under disconnects and mobile drops:** A regional edge gateway holding 200K viewer connections crashes abruptly, or millions of mobile viewers background their apps simultaneously. How does your viewer count recover cleanly without double-counting reconnects or hammering a central counter?
- **Moderation delete and ban propagation:** A moderator deletes an abusive comment and bans the author during a 20K comments/s burst. How do you ensure the delete event reaches all 5M viewers promptly (and is not dropped by chat sampling) and that the banned user cannot keep posting through another region's ingest server?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Calculate the outbound bandwidth if one room receives 50K comments/s at 300 bytes each and broadcasts every comment to 5M viewers. Can a mobile screen or a single fan-out tier sustain that?
- **Level 2 (Constraint/Property):** Notice two asymmetric properties of this workload: viewers are overwhelmingly read-only in a single hot room, and human eyes can only read roughly 10 to 50 chat messages per second. How should those two facts shape ingestion and delivery?
- **Level 3 (Conceptual Pivot):** Separate ingestion/rate-control from delivery: aggregate, micro-batch, and sample or throttle comments per room at an ingest tier, then distribute batches down a multi-level regional fan-out tree (origin router -> regional brokers -> edge connection gateways -> clients), while rolling up local gateway connection counts periodically for presence.
- **Level 4 (Direct Rescue):** Terminate 5M client connections across stateless-ish regional SSE/WebSocket edge gateways (~100K-250K conns/node), use a hierarchical regional pub-sub fan-out tree per room, apply per-room slow-mode plus priority-aware sampling and 100-200ms micro-batching at ingest (bypassing sampling for moderator deletes/VIPs), and compute approximate viewer counts by periodically aggregating per-gateway local room connection counts.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before choosing transport protocols or fan-out topologies:

1. **Single-room peak vs. platform scale:** "How many concurrent viewers can watch a single mega-stream room at once, and what is the peak comment submission rate in that room?"
   - *Optimal default to propose:* Up to 5M concurrent viewers and 50K comments/s peak in one mega-room (20M concurrent viewers platform-wide).
2. **Flood control and display cap:** "During a 50K comments/s flood, must every viewer see every single comment, or can we apply slow-mode and sample normal messages while preserving VIP/moderator events?"
   - *Optimal default to propose:* Enforce per-user slow-mode and sample normal comments down to ~20-50 msgs/s for display; never drop moderator deletes, bans, or creator/VIP messages.
3. **Presence accuracy and scope:** "Do we need an exact list of viewer usernames, or just an approximate concurrent viewer count refreshed every few seconds?"
   - *Optimal default to propose:* Aggregate count only, within 1-5% accuracy, refreshed every 5-10 seconds.
4. **Latency, ordering, and history on join:** "What is the end-to-end delivery latency target, is strict global ordering required, and how much chat history should a newly joining viewer see?"
   - *Optimal default to propose:* <500ms p99 globally, best-effort chronological order, and last ~20 messages on join.
5. **Moderation and retention:** "How fast must message deletes and user bans propagate, and how long must chat messages be stored?"
   - *Optimal default to propose:* Deletes/bans enforced within 1-2s globally; 30-day async retention for audit and VOD replay.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Why Unthrottled Fan-Out Breaks (Key Insight):**
  - Unthrottled mega-room fan-out: `50K comments/s x 5M viewers = 250B deliveries/s`.
  - At `300 B` per comment: `250B x 300 B = 75 TB/s = 600 Tbps` (physically impossible and freezes client UIs).
- **Throttled / Sampled Fan-Out Bandwidth:**
  - Sampling normal chat to `20 comments/s` display cap (`50/s` burst) for a 5M-viewer room:
  - `20 msg/s x 5M viewers x 300 B = 30 GB/s = 240 Gbps` egress (`600 Gbps` at `50 msg/s` burst, or ~100-250 Gbps after gzip/WebSocket compression + micro-batching).
- **Edge Connection Gateway Sizing:**
  - At `100K-200K` persistent SSE/WebSocket connections per edge node (~20 KB socket + app buffer per connection = `2-4 GB` RAM/node):
  - Single 5M-viewer mega-room needs `25-50` edge gateway nodes (`~4.8-9.6 Gbps` egress/node at 20 msg/s, fitting cleanly on 25 Gbps NICs).
  - Platform-wide `20M` concurrent viewers needs `~100-200` active edge gateway nodes globally (provision ~300 for 50% regional headroom).
- **Comment Write Throughput & 30-Day Storage:**
  - Platform-wide average writes: `50K comments/s` (`200K/s` peak).
  - 30-day raw storage: `50K/s x 86,400 s/day x 30 days = 129.6B comments x 300 B = ~38.9 TB` raw (`~15-20 TB` compressed in columnar/LSM storage).
- **Presence Aggregation Load:**
  - Instead of `5M` viewers sending heartbeats to a central DB (`500K/s` writes), each of the `~300` edge gateways reports a compact map `{room_id -> local_conn_count}` every `5s` = only `~60` batch updates/s globally!

### Core API & Data Model (Entities, Keys & Sharding)

- **Client Protocols (Asymmetric Read vs. Write):**
  - Read stream (99.9% of traffic): `GET /v1/rooms/{room_id}/stream` via **Server-Sent Events (SSE)** over HTTP/2 (or WebSocket) - unidirectional push, HTTP/firewall friendly, lightweight multiplexing.
  - Write comment: `POST /v1/rooms/{room_id}/comments` body `{ text, client_msg_id }` over standard HTTPS (keeps write scaling/auth/rate-limiting stateless and independent of persistent read gateways).
  - Moderation: `DELETE /v1/rooms/{room_id}/comments/{comment_id}` and `POST /v1/rooms/{room_id}/bans` body `{ user_id, duration_sec }`.
- **Hot In-Memory & Cache State (Redis Cluster, sharded by `room_id`):**
  - Recent history ring buffer: `room:{room_id}:recent` (capped list of last 20 messages, TTL = stream duration).
  - Slow-mode rate limit: `room:{room_id}:slow:{user_id}` (TTL = slow-mode interval, e.g., 10s).
  - Ban set: `room:{room_id}:bans` (replicated locally to regional ingest nodes via pub-sub for O(1) zero-hop ban checks).
  - Presence buckets: `presence:{room_id}:{gateway_id} -> { count, updated_at }` (TTL = 15s, summed every 5s so crashed gateways auto-expire cleanly).
- **Durable Chat Archive (Cassandra / ScyllaDB or DynamoDB, async write path):**
  - Rationale: High sustained write throughput (`50K-200K/s`), simple append-only access by room and time, native 30-day TTL compaction.
  - Table `room_comments`: Partition key `(room_id, time_bucket_hour)` (bucketing prevents giant single-partition bloat on mega-streams), clustering key `(comment_id DESC)` (time-sortable Snowflake ID). Columns: `user_id, display_name, text, is_deleted, created_at`.
  - No secondary indexes needed on the hot path.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Viewer Posts Comment (HTTPS POST)]
                 |
                 v
  [Regional Comment Ingest API] --> [Local Ban Cache & Slow-Mode Check]
                 |
                 v
  [Room Aggregator / Sampler] --(Priority Lane: Mods/Deletes/VIPs)-->+
   (Per-room shard: rate cap 20-50/s,                                |
    100-200ms micro-batching)                                        |
        |                       |                                    v
        | (Async Kafka)         +-------------> [Origin Room Router / Pub-Sub]
        v                                                    |
  [Archive Workers]                                  (1 copy per Region)
        |                                                    v
        v                                       [Regional Fan-Out Brokers]
  [Cassandra 30d Archive]                                    |
                                                     (1 copy per Gateway)
                                                             v
                                                [Edge SSE/WS Gateways (300x)]
                                                 - Hold 100K-200K conns each
                                                 - Push batches to Viewers
                                                 - Report local room counts (5s)
                                                             |
                                                             v
                                                  [Presence Aggregator]
                                                  (Broadcasts count in stream)
```

- **Comment Write & Broadcast Path:**
  1. Viewer submits `POST /comments` to the nearest regional Ingest API, which validates auth, checks the locally replicated room ban cache, and enforces per-user slow-mode.
  2. Validated comment routes (sharded by `room_id`) to the room's Aggregator/Sampler node.
  3. Aggregator writes the full comment asynchronously to Kafka -> Archive Workers -> Cassandra (never blocking live fan-out).
  4. Simultaneously, the Aggregator applies priority-aware sampling: moderator deletes, bans, and creator/VIP messages enter a **priority lane** (never dropped); normal comments are capped at ~20-50/s via token-bucket / reservoir sampling and bundled into `100-200ms` micro-batches.
  5. Micro-batches push down the 2-level fan-out tree (Origin Room Router -> 1 copy per Region Broker -> 1 copy per subscribed Edge Gateway -> fanned out locally over SSE/WebSocket to connected viewers in `<500ms` p99).
- **Join & Presence Path:**
  1. Joining viewer opens SSE/WebSocket to a regional Edge Gateway, receives the last ~20 cached messages plus the current viewer count, and increments the gateway's in-memory `local_count[room_id]`.
  2. Every `5s`, each Edge Gateway publishes its `(gateway_id, room_id -> local_count)` snapshot to the Presence Aggregator (with a 15s TTL per gateway key).
  3. Presence Aggregator sums live gateway counts per room (ignoring expired dead gateways) and injects the updated `viewer_count` frame into the room's fan-out stream every 5-10s.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - 50K Comments/s Mega-Room Flood:**
  - Solved by decoupling **ingest** from **display fan-out**: slow-mode cuts abusive client writes, priority-aware sampling caps fan-out at human-readable speed (`20-50 msg/s`), and `100-200ms` micro-batching cuts per-packet syscall/frame overhead by 5-10x on edge gateways.
  - Note: Always show the user their own posted comment optimistically on the client so sampling never feels broken to the sender.
- **Core Bottleneck 2 - Hierarchical Regional Fan-Out Tree:**
  - A flat pub-sub cluster where 200 global gateways subscribe to one central broker saturates cross-region egress (`200x` duplication). A regional fan-out tree sends **1 cross-region copy per region**, then fans out locally inside each region's fast LAN to Edge Gateways. For extreme 5M-viewer mega-rooms, add an intermediate regional broker tier so no single broker exceeds ~50-100 subscribers.
- **Core Bottleneck 3 - Presence Accuracy Under Gateway Crashes & Moderation Propagation:**
  - Presence counts use periodic per-gateway **state snapshots with short TTL** (idempotent), NOT `INCR/DECR` delta counters (which drift permanently whenever a gateway crashes without decrementing). Reconnects deduplicate naturally because the old socket closes or times out.
  - Moderation deletes travel on the **priority control lane** (bypassing sampling) so clients immediately hide deleted `comment_id`s; user bans publish to a global control bus that updates every regional Ingest API's in-memory ban set within `<1-2s`.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT build HyperLogLog deduplication across millions of raw heartbeats per second (gateway connection rollups are simpler and already within 1-5%), custom TCP kernel tuning (eBPF/DPDK), exact global Lamport ordering across continents, or ML toxicity classifier training pipelines.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Does the unthrottled fan-out math (`50K x 5M = 250B deliveries/s`), recognizes it is impossible, and introduces priority-aware sampling + micro-batching + slow-mode while protecting moderator/VIP events.
  - Uses a hierarchical regional fan-out tree (sending 1 cross-region copy per region) and separates stateless HTTP comment writes from long-lived SSE/WebSocket read gateways.
  - Solves viewer presence with periodic gateway-level connection-count snapshots (with TTL expiry on crash) instead of per-viewer DB heartbeats or fragile `INCR/DECR` counters.
  - Keeps durable 30-day persistence asynchronous (off the `<500ms` live broadcast hot path).
- **Lean No Hire / No Hire Signals:**
  - Attempts to broadcast all 50K comments/s unthrottled to all 5M viewers, or writes synchronously to a SQL/NoSQL DB before pushing to viewers.
  - Uses per-viewer heartbeats writing to Redis/DB every 5 seconds (`1M+` writes/s for 5M viewers) or stores all 5M `user_id`s in a single Redis Set.
  - Connects every edge gateway directly to a single central pub-sub node with no regional fan-out hierarchy.
  - Allows chat sampling to accidentally drop moderator `DELETE` or `BAN` events.
