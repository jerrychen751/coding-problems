# 05 - Real-Time Chat System - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/05 - Real-Time Chat System.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Real-time 1:1 and group messaging (up to 500 members per group), delivery and read receipts, reliable offline message queuing with mobile push fallback, persistent per-conversation message history with paginated scrollback and real-time multi-device sync, and online/last-seen presence status for contacts.
- **Out of scope:** End-to-end encryption key exchange (Signal protocol), voice/video calling (WebRTC), media transcoding/CDN pipelines (treat media attachments as external object-store URLs), massive broadcast channels (10,000+ members), and full-text message search across all history.

## Opening Prompt (Given Upfront)

Design a real-time messaging platform like WhatsApp or Slack that supports 1:1 chats, group conversations, online presence indicators, read receipts, and multi-device sync.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Maximum group size:** Groups have up to 500 members (WhatsApp-style small/medium groups, not 10,000+ member Discord/Slack broadcast channels).
  - **Server message storage vs. delete-after-delivery:** Persist messages permanently on the server (like Slack/modern multi-device WhatsApp) so users can scroll back history and sync across devices.
  - **Multi-device synchronization:** In scope. A user can be logged in on up to 5 devices simultaneously (phone, laptop, web); sent and received messages plus read cursors must stay synchronized across all active devices in real time, and offline devices must catch up cleanly upon reconnect.
  - **Ordering guarantee:** Consistent total ordering per conversation (every participant and device sees messages within a given conversation in the exact same order). Global ordering across different conversations is not required.
  - **End-to-end encryption and media attachments:** E2E encryption is out of scope for this round (standard TLS in transit and encryption at rest are assumed). Focus on text messages; if media is sent, treat it as an external pre-uploaded object-storage URL attached to the message payload.
  - **Receipts and presence:** Support message states (sent to server, delivered to recipient, read by recipient) and online / last-seen presence for contacts (typing indicators optional). For large groups (e.g., >50-500 members), per-user read receipts may be summarized as an aggregate read count or watermark rather than broadcasting 500 individual receipt events per message.
- **Scale, Traffic & Payload Numbers**
  - **Users and concurrency:** 100M DAU, ~20M concurrent persistent connections at peak.
  - **Message throughput:** 20B messages/day (~230K messages/s avg, ~1M messages/s peak).
  - **Payload and storage:** Average text message ~100-200 bytes (max 4 KB text) -> ~2-4 TB/day raw message data (~0.73-1.46 PB/year before replication and indexes). Average user belongs to ~50 conversations and has ~100-200 contacts for presence.
  - **Retention:** Permanent conversation history retention (cold/older messages can move to cheaper storage tiers after 30-90 days). Offline devices returning after days or weeks catch up via paginated per-conversation history sync rather than unbounded gateway buffers.
- **Non-Functional SLOs & Consistency**
  - **Latency:** <100ms p99 end-to-end delivery for online recipients in the same region.
  - **Durability & ordering:** Zero lost messages once the server acknowledges a send to the sender; deterministic, consistent ordering per conversation; idempotent send handling so retries never create duplicate messages.
  - **Availability:** 99.99%; smooth reconnect handling during gateway restarts or mobile network flaps.
  - **Presence freshness:** Online/offline status may be eventually consistent (a few seconds to 30 seconds of lag is acceptable).
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global users across multiple regions; users connect to their nearest regional gateway tier.
  - **Clients:** iOS, Android, desktop, and web apps supporting bidirectional real-time connections plus OS push notifications (APNs/FCM) when backgrounded/offline.
  - **Out of scope:** E2E encryption protocols, audio/video calls, media upload/compression pipeline, message search indexing, and 10K+ member channels.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Client-server real-time transport:** WebSockets vs. gRPC bidirectional streams vs. HTTP long polling -> Ask how each handles bidirectional push, connection overhead for 20M sockets, mobile reconnects, and firewall/proxy compatibility.
- **Cross-gateway message routing:** Centralized session registry + internal RPC/pub-sub broker vs. per-user inbox queues -> Ask how Sender Gateway A locates all active sockets for Recipient B (across multiple devices) and handles group fan-out up to 500 members.
- **Message storage engine and partitioning:** Wide-column NoSQL (e.g., Cassandra/HBase) vs. sharded relational DB -> Ask what partition key and clustering/sort key support fast recent-history pagination without hot partitions.
- **Per-conversation ordering IDs:** Snowflake-style timestamp IDs vs. per-conversation monotonic sequence numbers -> Ask how each handles clock skew, total order within a chat, and gap detection during offline catch-up.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Stateful gateway routing and multi-device delivery:** Trace the exact path when User A sends a message to a 200-person group where User B is online on both laptop and phone (on two different gateways) and User C is offline. Probe how gateways track connection state and trigger push fallback without duplicating delivery.
- **Wrench 1 - Client retry on flaky mobile network (idempotency & ordering):** User A sends a message on a subway; the server persists it, but the ACK drops before reaching the phone, so the client retries 3 times. Probe how the system guarantees zero duplicates in storage and UI while preserving exact conversation order.
- **Wrench 2 - Gateway server crash and reconnect storm:** A stateful WebSocket gateway holding 100K active connections crashes suddenly. Probe how clients reconnect without DDoSing auth/gateway servers (jittered exponential backoff), how they catch up missed messages via sync cursors, and how presence avoids broadcasting 100K x 100 contacts = 10M flapping status events.
- **Presence heartbeats at 20M connections:** Probe why naive fan-out of online/offline status to every contact explodes at scale, and ask how they bound presence traffic (lazy/on-demand subscription for active chat screen, heartbeat grace periods, batched updates).

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Calculate how many gateway servers you need for 20M concurrent connections (assuming ~50K-100K sockets/server), then trace how Gateway A knows which server currently holds User B's phone and laptop sockets.
- **Level 2 (Constraint/Property):** Stateless HTTP APIs (history fetch, group management) scale differently from stateful long-lived connections, and a client that drops its socket needs a deterministic watermark to fetch only missed messages.
- **Level 3 (Conceptual Pivot):** Separate stateless control/history services from stateful real-time gateways, back message routing with a fast user-to-gateway session registry and durable per-conversation message log, and key idempotency on a client-generated message ID.
- **Level 4 (Direct Rescue):** Terminate ~20M WebSockets on ~200-400 stateful gateways tracked in a distributed session store; persist messages first partitioned by `conversation_id` ordered by a per-conversation sequence/Snowflake ID (deduped by `client_msg_id`); fan out online deliveries through the router/pub-sub to every active device socket and fall back to push notifications for offline users; sync offline gaps via per-conversation sequence cursors.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Group size ceiling and messaging scope:** "Are we designing 1:1 and medium-sized groups (hundreds of members), or massive 100K-member broadcast channels?" (Default to propose: 1:1 and groups up to 500 members.)
2. **History persistence and multi-device sync:** "Should messages be persisted permanently on the server and synced across multiple active devices per user, or deleted after delivery?" (Default to propose: permanent server-side history with real-time sync across up to 5 devices per user.)
3. **Concurrency, throughput, and latency targets:** "How many DAU, concurrent persistent connections, and messages/second should we size for, and what is the delivery latency SLO?" (Default to propose: 100M DAU, 20M concurrent connections, 20B messages/day / 1M peak msg/s, <100ms p99 online regional delivery.)
4. **Ordering, delivery, and idempotency guarantees:** "Do we need strict per-conversation total ordering and zero lost or duplicated messages on flaky mobile retries?" (Default to propose: strict per-conversation total ordering, durable-before-ACK persistence, and client-ID idempotency.)
5. **Presence, receipts, E2E encryption, and media:** "Are delivery/read receipts and online/last-seen presence in scope, and can we treat media attachments as pre-uploaded URLs and leave E2E encryption out of scope?" (Default to propose: receipts + presence in scope; media as URLs and E2E encryption out of scope.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Message QPS:** 20B messages/day / 86,400 s = ~231,481 (~230K messages/s avg); ~1M messages/s peak (~4.3x).
- **Storage (permanent history):** Avg text message ~150 bytes (100-200 B, max 4 KB text) -> 20B x 150 B = ~3 TB/day raw (range 2-4 TB/day) -> ~1.1 PB/year raw (0.73-1.46 PB/year before replication; ~3.3 PB/year with 3x replication, reduced ~3x by archiving messages >90 days to compressed cold storage).
- **Bandwidth:**
  - Ingress: 230K msg/s x 200 B (incl. framing/headers) = ~46 MB/s (~370 Mbps) avg; 1M msg/s x 200 B = ~200 MB/s (~1.6 Gbps) peak.
  - Egress: Assuming ~2.5x avg fan-out (multi-device + group members) -> ~115 MB/s (~920 Mbps) avg; ~500 MB/s (~4 Gbps) peak.
- **Stateful Gateway sizing:** 20M concurrent WebSocket connections / ~50K-100K active connections per gateway server = ~200-400 stateful gateway servers globally (provision ~500 for headroom and rolling deploys). At ~50 KB kernel + app buffer per socket -> ~2.5-5 GB socket RAM per server (~1 TB aggregate across fleet).
- **Session & Presence RAM:** 20M active `(user_id, device_id) -> gateway_id` entries x ~150 B = ~3 GB RAM -> fits easily in a small replicated regional Redis cluster.

### Core API & Data Model (Entities, Keys & Sharding)

- **Real-time WebSocket frames (stateful gateway):**
  - Client -> Server: `send_msg {conversation_id, client_msg_id, body, media_url?}`, `ack_delivered {conversation_id, seq_id}`, `ack_read {conversation_id, seq_id}`, `heartbeat {}`, `presence_subscribe {user_ids[]}`.
  - Server -> Client: `send_ack {client_msg_id, seq_id, server_ts}`, `deliver_msg {conversation_id, seq_id, sender_id, body, server_ts}`, `receipt_update {conversation_id, user_id, seq_id, type}`, `presence_update {user_id, status, last_seen_ts}`.
- **Stateless REST/gRPC APIs (sync & management):**
  - `GET /v1/conversations/{conversation_id}/messages?after_seq={cursor}&limit=50` (catch-up missed messages on reconnect or scrollback with `before_seq`).
  - `GET /v1/conversations/sync?since_ts={ts}` (returns conversations with newer `latest_seq_id` than device watermark).
  - `POST /v1/groups`, `POST /v1/groups/{id}/members`.
- **Storage choices & rationale:**
  - **Message Store:** Wide-column NoSQL (Cassandra/ScyllaDB/HBase) optimized for 1M/s append-heavy writes and sequential range scans per conversation, with hot/cold tiering after 30-90 days.
  - **Conversation & Group Metadata:** Sharded relational DB (Postgres/MySQL) for ACID membership updates and per-user read/delivery watermarks.
  - **Session Registry & Presence:** Regional Redis Cluster with short TTLs (e.g., 60s refreshed by heartbeats) mapping `user_id -> {(device_id, gateway_id)}`.
- **Key schema & sharding:**
  - `messages` table: Partition Key = `(conversation_id, time_bucket_month)` (time bucketing prevents unbounded single-partition growth on active groups over years), Clustering Key = `seq_id DESC` (monotonic per-conversation sequence ID, or Snowflake ID if slight clock-skew reordering is acceptable; per-conversation sequence ID gives gap-free catch-up).
  - `idempotency_cache`: `(conversation_id, sender_id, client_msg_id) -> seq_id` in Redis (24h TTL) + lightweight dedup index in storage to guarantee exactly-once persistence on retries.
  - `conversation_members` table: Partition Key = `conversation_id`, Clustering Key = `user_id`, columns = `last_delivered_seq`, `last_read_seq` (keeps group receipts O(members) instead of O(members x messages)).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Sender Device]             [Recipient Phone]   [Recipient Laptop]
        | (WebSocket)                 ^                   ^
        v                             | (WebSocket)       | (WebSocket)
  [Chat Gateway A]            [Chat Gateway B]    [Chat Gateway C]
        | (gRPC)                      ^                   ^
        v                             | (internal push)   |
  [Message Router / Chat Service] ----+-------------------+
     |          |           |         |
     | (1)Seq   | (2)Persist| (3)Find | (4)Offline fallback
     v          v           v         v
  [Seq/Dedup  [Message   [Session   [Push Notification
   Service     Store      Registry   Queue -> APNs/FCM]
   (Redis)]    (Wide-Col)] (Redis)]
```

- **Send & real-time delivery path:**
  1. Sender submits `send_msg` with a client-generated UUID `client_msg_id` over its WebSocket to Gateway A.
  2. Gateway A forwards via gRPC to the stateless Message Router. Router checks `(conversation_id, sender_id, client_msg_id)` in the dedup cache; if already processed, returns the existing `seq_id` immediately without re-persisting or re-delivering.
  3. Router allocates the next monotonic `seq_id` for `conversation_id` (via partitioned in-memory counter/sequencer or single-writer shard per conversation), writes the message durably to the Message Store (quorum write), and immediately returns `send_ack {client_msg_id, seq_id}` to Sender (zero message loss after ACK).
  4. Router fetches the conversation's member list (cached for <=500 members), looks up every member's active `(device_id, gateway_id)` entries in the Session Registry (including the sender's OTHER active devices for multi-device sync), and dispatches `deliver_msg` via internal gRPC/pub-sub to each target Gateway.
  5. For any recipient with zero active online sessions (or backgrounded mobile devices), Router enqueues a push notification job for APNs/FCM.
- **Offline catch-up & multi-device sync path:**
  1. When an offline device reconnects to any Gateway, it calls `GET /v1/conversations/sync` with its locally persisted `{conversation_id -> last_seen_seq}` watermarks.
  2. Client fetches missed ranges via `GET /v1/conversations/{id}/messages?after_seq={last_seen_seq}` in pages; because `seq_id` is strictly monotonic per conversation, every device renders identical ordering and detects any gap cleanly.
  3. When a user reads messages on Laptop, `ack_read {conversation_id, seq_id}` updates `last_read_seq` and pushes a lightweight sync frame to Phone so unread badges clear in real time.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Flaky mobile retries (idempotency & strict ordering):** Network drops after server persistence cause the client to resend the same message 3 times. Keying deduplication on `(conversation_id, sender_id, client_msg_id)` returns the original `seq_id` on retries (preventing duplicates), while assigning `seq_id` server-side on a single-partition owner per conversation guarantees every participant sees the exact same order regardless of client clock skew.
- **Core Bottleneck 2 - Stateful gateway crash and reconnect storm:** A gateway holding 100K WebSockets crashes. To avoid thundering-herd reconnects, clients apply **randomized exponential backoff with jitter** (e.g., 1s-30s) before opening a new socket on healthy gateways. To avoid broadcasting 100K x 100 contacts = 10M flapping online/offline events, the Presence Service uses a **grace period** (e.g., mark offline only after 15-30s with no reconnect/heartbeat).
- **Core Bottleneck 3 - Presence fan-out at 20M connections:** Broadcasting every heartbeat change eagerly to 200 contacts creates massive churn. Instead, clients send heartbeats every ~20-30s to refresh a Redis TTL key, and **lazily subscribe** only to presence updates for users currently visible on screen (active chat thread or open contact list), polling/batch-fetching `last_seen` on screen open.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not design Signal double-ratchet E2E encryption key distribution, WebRTC TURN/STUN media relays, full-text Elasticsearch message indexing, or 100K-member Discord channel fan-out hierarchies.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Separates stateful WebSocket gateways (~200-400 servers for 20M connections) from stateless routing/history services and introduces a Session Registry mapping `(user_id, device_id) -> gateway_id`.
  - Persists durably before ACK, designs client-ID idempotency + per-conversation ordering (`seq_id`) + cursor-based offline catch-up, and syncs sent messages/read watermarks to the sender's other devices.
  - Bounds presence fan-out (lazy subscriptions + grace period) and handles gateway crashes with jittered reconnects rather than eager global broadcasts.
- **Lean No Hire signals:**
  - Treats chat as stateless HTTP polling without analyzing 20M concurrent connections, or cannot explain how Gateway A delivers a message to a user connected to Gateway B.
  - Relies on client timestamps for conversation ordering, deletes messages before multi-device sync, or has no idempotency protection for retried sends.
  - Broadcasts every online/offline heartbeat eagerly to all contacts or crashes under a 100K-connection gateway restart storm.
