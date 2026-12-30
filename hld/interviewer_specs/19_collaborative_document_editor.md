# 19 - Collaborative Document Editor - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/19 - Collaborative Document Editor.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Real-time collaborative text insertion, deletion, and rich-text formatting for up to 100 simultaneous editors per document.
  - Near-real-time edit propagation (<100ms p99), instant local optimistic typing, and ephemeral live cursor/selection presence.
  - Offline editing for hours with automatic conflict-free convergence on reconnect.
  - Per-user undo/redo, periodic snapshots + bounded operation logs for fast document open, named/point-in-time version history, and document permissions/sharing (including mid-session revocation).
- **Out of scope:**
  - Anchored comment threads, suggestion/track-changes mode, embedded spreadsheets/drawings, and real-time voice/video calls.
  - Full-text search indexing across all documents, folder hierarchy/Drive file-tree sync, and PDF/DOCX export renderers.
  - User account authentication/SSO and enterprise DLP compliance scanning.

## Opening Prompt (Given Upfront)

Design a real-time collaborative rich-text document editor like Google Docs or Notion where multiple users can edit the same document simultaneously, see each other's live cursors, continue working offline, and view version history.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Concurrency & document size limits:** Up to 100 simultaneous active editors per document (plus optional larger read-only viewer counts up to a few thousand as a secondary case). Typical rich-text documents are up to ~1-2 MB of text/formatting (with up to 100K-500K historical operations over a document's lifetime; embedded images/videos are stored externally as blob URLs).
  - **Offline editing & reconnect:** Yes - users must be able to keep editing offline for hours and merge cleanly without data loss or manual conflict dialogs when they reconnect.
  - **Cursors, selections, comments & undo/redo:** Live cursor positions/selections and per-user undo/redo (undoing only *your* own edits even after others edited nearby) are in scope. Anchored comments and suggestion mode are out of scope for the 45-min core (mention only if time remains).
  - **Version history & snapshots:** Yes - support periodic automatic snapshots, named versions, and viewing/restoring historical revisions (coarse revision milestones/snapshots suffice; replaying every single individual keystroke from 2 years ago is not required).
  - **Consistency / convergence property:** Strong eventual consistency (convergence) is required: once all editors pause and pending operations propagate, every client MUST converge to the exact same character and formatting state regardless of arrival order. Local typing must remain instant (0ms optimistic local rendering). Do not dictate OT vs. CRDT; bounce the conflict-resolution algorithm choice back to the candidate.
  - **Permissions & sharing:** Support viewer/editor roles per document; if a user's edit access is revoked mid-session, their subsequent edits must be rejected promptly.
- **Scale, Traffic & Payload Numbers**
  - **Active usage:** 50M DAU, ~5M concurrently open documents at peak, ~500M document opens/day (~5,800 opens/sec avg, ~25K opens/sec peak), and ~200K edit operations/sec avg (~600K ops/sec peak; batched op frames ~150 bytes each -> ~30 MB/s avg durable op ingest, ~90 MB/s peak).
  - **Fan-out & presence traffic:** Average ~2-5 active collaborators per active doc (up to 100 on hot docs); cursor/selection updates arrive at ~2-5 Hz per active user (~500K-1M ephemeral presence messages/sec globally - must NOT be persisted to durable edit history).
  - **Storage footprint:** 200K ops/s * ~150 B * 86,400 s/day = ~2.6 TB/day of raw operations (~950 TB/year before compaction); periodic snapshots + compacted history keep hot document loads compact (~150 KB avg snapshot + tail ops).
- **Non-Functional SLOs & Consistency**
  - **Edit propagation latency:** 0ms local optimistic typing; <100ms p99 local-to-remote edit propagation between editors in the same region.
  - **Document open latency:** <300ms p99 to open a document, even if it has accumulated 100K+ historical edits over 2 years.
  - **Convergence:** 100% deterministic convergence across all replicas regardless of network reordering or offline reconnect order.
  - **Durability:** Zero lost committed edits once acknowledged by the server; offline local edits persisted in local client storage until synced.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Multi-region edge gateways routing editors of a given `doc_id` to a single home region / collaboration cluster for that document (active-active multi-region concurrent editing on the same doc is out of scope unless discussed as an extension).
  - **Clients:** Web browsers and mobile apps maintaining persistent bidirectional connections (with local offline persistence).
  - **Out of scope:** Identity/SSO, organization admin consoles, file-folder trees, full-text search, and rich media transcoding.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Operational Transformation (OT) vs. Conflict-free Replicated Data Types (CRDTs such as RGA/Yjs/Automerge):** Ask how each compares on centralized server sequencing, offline multi-hour merge complexity, per-character metadata/tombstone memory overhead, and rich-text formatting semantics.
- **Stateful sticky collaboration servers (single owner per `doc_id`) vs. stateless servers coordinated via distributed pub-sub/DB:** Ask how each affects <100ms p99 latency, operation sequencing, and crash recovery.
- **Operation log storage (append-only NoSQL/wide-column store vs. relational DB vs. object storage snapshots + hot log):** Ask how each handles 200K ops/sec writes, strict revision ordering, and <300ms document opens.
- **Persistent transport (WebSockets vs. SSE + HTTP POST):** Ask how each handles bidirectional edit + cursor traffic, reconnection backoff, and mobile/proxy compatibility.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - OT vs. CRDTs & Offline Merge (Wrench: 4-Hour Airplane Edit):** "User A edits a document offline on a 4-hour flight while 10 teammates rewrite paragraphs and change bold/italic formatting online. When User A reconnects, walk through step-by-step how your chosen concurrency model (OT or CRDT) merges User A's 2,000 queued operations without corrupting positions or diverging. What is the biggest downside of your chosen approach (e.g., CRDT tombstone memory growth or OT server sequencing complexity)?"
- **Probe 2 - Sticky Collaboration Servers & Crash Failover (Wrench: Collaboration Node Dies Mid-Session):** "All 80 active editors of `doc_42` are connected to Collaboration Server S7, which holds the in-memory document state and sequences edits. Suddenly S7 crashes. Walk through how editors discover the new owner for `doc_42`, how the new server reconstructs the exact latest state without losing acknowledged edits or creating split-brain dual owners, and how clients avoid a thundering herd on reconnect."
- **Probe 3 - Snapshots, Compaction & Fast Open Time:** "A 2-year-old company handbook has 500,000 historical operations. How do you guarantee a user opens it in <300ms without replaying 500K tiny keystroke ops on every open, while still letting users inspect named snapshots and restore last Tuesday's version?"
- **Probe 4 - Presence, Permissions & Per-User Undo (Wrench: Mid-Session Access Revocation + Undo):** "Address three subtle edge cases: (a) how do you broadcast 100 live cursors without writing them to the durable op log, (b) User B's edit permission is revoked while their WebSocket is still open - how do you stop them from pushing more edits immediately, and (c) User A types 'hello', User B inserts 'world' next to it, and User A hits Ctrl+Z - how do you undo only User A's edit without reverting User B's work?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if User A inserts `'X'` at index 3 and User B simultaneously deletes index 1 before either sees the other's message, or trace opening a document with 500K stored keystrokes."
- **Level 2 (Constraint/Property):** "Typing cannot wait for a server round-trip (0ms local UX), cursor movements are ephemeral and high-frequency while text ops are durable, and replaying unbounded history breaks <300ms open latency."
- **Level 3 (Conceptual Pivot):** "Render edits optimistically on the client and reconcile via either server-sequenced OT or globally unique character-ID CRDTs; route each active document to a coordinated sticky server (or pub-sub room) with a leased ownership lock; pair periodic snapshots with a bounded tail of durable ops, and send cursors over a separate ephemeral channel."
- **Level 4 (Direct Rescue):** "Use WebSockets routed by `doc_id` to sticky collaboration servers (backed by a lease/coordination service for failover); apply edits locally at 0ms and converge via OT (server-assigned revision numbers) or CRDTs (RGA/Yjs with offline merge + tombstone GC); persist durable ops to an append-only log keyed by `(doc_id, seq)` and periodically compact into snapshots in object storage for <300ms opens (`snapshot + tail ops`); keep cursors/presence purely in memory/pub-sub, push permission-revocation events to active servers, and implement per-user undo via inverse operations."

## Optimal Clarifying Questions (Candidate Checklist)

- **Concurrency, document size, and offline editing:** How many simultaneous editors per document, what is the max document size, and must users edit offline for hours and merge cleanly on reconnect? Default assumption: up to 100 active editors/doc, ~1-2 MB text/formatting (media stored externally), multi-hour offline editing with automatic convergence.
- **Feature scope (cursors, undo, version history, comments):** Are live cursors, per-user undo/redo, and named/point-in-time version history in scope? Are anchored comments and suggestion mode out of scope? Default assumption: cursors, per-user undo, and snapshot version history in scope; comments/suggestions out of scope.
- **Latency and convergence SLOs:** What are the targets for local typing, remote edit propagation, and opening a long-lived document? Default assumption: 0ms local optimistic typing, <100ms p99 remote propagation (same region), <300ms p99 open time even after 100K-500K edits, 100% deterministic convergence.
- **Scale and permissions:** How many DAU, concurrently open docs, and global edit ops/sec? Must mid-session permission revocation take effect immediately? Default assumption: 50M DAU, 5M concurrent open docs, 200K edit ops/s avg (600K peak), immediate mid-session revocation enforcement.
- **Geographic topology:** Can all editors of a single `doc_id` connect to one home collaboration region? Default assumption: yes, single home region per document (edge gateways route to home region).

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Durable edit operations: 200K ops/s avg, 600K ops/s peak.
  - Document opens (reads): 500M opens/day / 86,400 s = ~5,800 opens/s avg, ~25K opens/s peak.
  - Ephemeral presence (cursors/selections): ~500K-1M msgs/s globally (in-memory broadcast only, zero DB writes).
- **Bandwidth:**
  - Durable op ingest (~150 B/op): 200K/s * 150 B = 30 MB/s avg (90 MB/s peak).
  - Edit broadcast egress (avg ~3 remote editors/doc): ~90 MB/s avg (~270 MB/s peak).
  - Ephemeral presence traffic (~100 B/msg at 1M/s, 3x fan-out): ~100 MB/s ingress, ~300 MB/s egress.
  - Document open egress (~150 KB avg snapshot + tail ops): 5,800/s * 150 KB = ~870 MB/s avg (25K/s * 150 KB = ~3.75 GB/s peak).
- **Storage over 1 Year:**
  - Raw durable operation log: `200K/s * 150 B * 86,400 s/day = 2.59 TB/day` -> `~946 TB/year` raw before compaction (~2.85 PB at 3x replication; compacted/archived after snapshot checkpoints to keep hot op-log storage small, e.g., last 7-30 days = ~18-78 TB raw).
  - Periodic snapshots (assuming ~5M-10M actively edited docs/day compacted daily at ~100 KB compressed): ~0.5-1 TB/day -> ~200-365 TB/year in object storage (S3).
- **Hot Cache / Memory Estimate (Sticky Collaboration Fleet):**
  - 5M concurrently open documents at peak * ~200 KB avg in-memory document + CRDT/OT state = ~1 TB total RAM cluster-wide.
  - Spread across ~100 sticky collaboration servers (~50K active docs and ~10 GB doc state per server, provisioned with 32-64 GB RAM and ~50K-100K concurrent WebSockets per server).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs (HTTPS REST for control/history + WebSockets for live collaboration):**
  - `GET /v1/docs/{doc_id}` -> `{latest_snapshot_url, snapshot_seq, tail_ops[], collab_ws_endpoint, auth_token}`
  - `POST /v1/docs/{doc_id}/versions` (create named snapshot) / `GET /v1/docs/{doc_id}/versions` / `POST /v1/docs/{doc_id}/restore`
  - `PATCH /v1/docs/{doc_id}/permissions` (`user_id, role: viewer | editor | none`)
  - `WS /ws/docs/{doc_id}` frames: `op_submit(client_op_id, base_seq, ops[])`, `op_ack(client_op_id, server_seq)`, `op_broadcast(server_seq, author_id, ops[])`, `presence_update(cursor_pos, selection)`
- **Storage Choices & Rationale:**
  - **Append-Only Partitioned Store (Cassandra / DynamoDB / ScyllaDB or sharded Postgres) for Operation Log:** Handles 200K-600K sequential appends/s keyed by `(doc_id, server_seq)` with fast range reads of tail ops since the last snapshot.
  - **Object Storage (S3) for Compacted Snapshots:** Stores immutable compressed document snapshots (plus named versions) cheaply and serves large document payloads off the hot DB path.
  - **Relational DB (PostgreSQL) for Document Metadata & ACLs:** Stores document ownership, sharing ACLs, latest `snapshot_seq`, and named-version pointers with strong consistency.
- **Tables, Keys & Sharding:**
  - `doc_ops`: Partition key `doc_id`, clustering/sort key `server_seq BIGINT`, columns `(client_op_id, author_id, op_payload, created_at)`.
  - `doc_snapshots`: PK `(doc_id, snapshot_seq)`, columns `(s3_uri, is_named, label, created_by, created_at)`.
  - `doc_permissions`: PK `(doc_id, user_id)`, columns `(role, updated_at)`.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Editors (Web/Mobile: Local 0ms CRDT/OT + IndexedDB Offline Queue)
                         |
                         v (Persistent WebSocket, sticky by doc_id)
            +---------------------------+
            | Edge WS Router / Gateway  | <-- Coordination / Lease Registry
            | (Consistent Hash doc_id)  |     (etcd: doc_id -> owner node)
            +---------------------------+
                         |
                         v (All editors of doc_42 hit same owner)
            +---------------------------+   ephemeral presence (RAM only)
            | Sticky Collaboration      | <-----> Presence Fan-Out
            | Server (In-Memory Doc +   |         (never written to DB)
            | Sequencer / CRDT Merger)  |
            +---------------------------+
              |          |            ^
     append   |          | async      | ACL revoke pub-sub
     op log   |          | snapshot   |
              v          v            |
    +------------+  +---------+  +--------------+
    | Op Log DB  |  | S3      |  | Metadata &   |
    | (doc, seq) |  | Snaps   |  | ACL DB + Bus |
    +------------+  +---------+  +--------------+
```

- **Document Open Read Path (<300ms p99):**
  1. Client calls `GET /v1/docs/{doc_id}`. API checks `doc_permissions`, fetches `latest_snapshot_url` (at `snapshot_seq = 499,600`) from Metadata DB, and reads only the bounded tail ops (`seq > 499,600`, e.g., <= 500 ops) from `doc_ops` instead of replaying 500K historical ops.
  2. Client downloads the snapshot (from S3/CDN), applies the small tail locally, and opens a WebSocket to the Collaboration Server currently holding the lease for `doc_id`.
- **Edit Write & Convergence Path (0ms Local, <100ms Remote):**
  1. User types locally -> client applies the op immediately to its local state (0ms optimistic UX), persists it to local IndexedDB (for offline safety), and sends `op_submit(client_op_id, ...)` over WebSocket.
  2. Sticky Collaboration Server checks the user's cached edit permission, validates/merges the op (via server-sequenced **OT** transform against concurrent ops since `base_seq`, OR **CRDT** state merge such as Yjs/RGA with globally unique `(client_id, lamport_clock)` character IDs), assigns the next monotonic `server_seq`, persists to `doc_ops`, ACKs the sender, and broadcasts `op_broadcast` to all other connected editors (<100ms p99).
  3. **Offline Reconnect (4-hour flight):** With CRDTs (stronger fit for multi-hour offline merge), the client sends its locally persisted op batch on reconnect; unique fractional/RGA character IDs deterministically merge in any arrival order with zero central transform explosion. (With OT, the server transforms the queued batch against every intervening server op, which is feasible for moderate batches via op composition but more complex for rich-text structures.)
  4. **Background Compaction:** Every N ops (e.g., 500 ops) or T minutes of activity, an async Compactor writes a fresh compressed snapshot to S3 and advances `latest_snapshot_seq`, bounding every future open to `1 snapshot + <= 500 tail ops`.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - OT vs. CRDTs & Multi-Hour Offline Merge:** Explicitly contrast both: **OT** keeps per-character memory tiny and has clean centralized server authority, but transforming 2,000 offline rich-text operations against 10,000 concurrent online operations is notoriously bug-prone. **CRDTs (RGA / Yjs / Fugue)** make multi-hour offline merging and deterministic convergence vastly simpler because every character has an immutable causal ID, at the cost of per-character metadata and **tombstones** for deleted text - mitigated via compact run-length encoding (storing contiguous typed spans as one block) and periodic snapshot compaction / epoch GC.
- **Core Bottleneck 2 - Sticky Server Crash Failover & Split-Brain:** Each active `doc_id` is owned by one Collaboration Server holding a short-TTL lease in etcd/ZooKeeper (with a monotonic **fencing epoch** written into `doc_ops`). If Server S7 dies, clients disconnect with **jittered exponential backoff** (preventing a thundering herd), router assigns `doc_42` to Server S9 with `epoch + 1`, S9 loads `latest_snapshot + tail_ops` from durable storage in <200ms, and `doc_ops` rejects any zombie writes from S7 carrying the stale epoch. Clients resend any un-ACKed local ops idempotently via `client_op_id`.
- **Core Bottleneck 3 - Presence, Mid-Session ACL Revocation & Per-User Undo:**
  - **Presence:** Cursors/selections travel on a dedicated volatile frame type broadcast purely in RAM (throttled to ~5-10 Hz, dropped on congestion, never written to `doc_ops`).
  - **Immediate ACL revocation:** Updating `doc_permissions` publishes a `(doc_id, user_id, new_role)` revocation event on a fast pub-sub bus (Redis/NATS) subscribed by the sticky server, which immediately downgrades or closes that user's WebSocket and rejects subsequent `op_submit` frames.
  - **Per-user undo:** Never revert the global document revision (which would wipe out teammates' work). Instead, maintain a per-user local undo stack and emit an **inverse operation** (e.g., delete the exact character IDs User A inserted, or in OT, transform the inverse op against all intervening remote ops) so only User A's edit is undone.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design full multi-region active-active concurrent editing on the same doc, rich-text Peritext/quill formatting proof invariants in full mathematical detail, anchored comment-range drift tracking, full-text Drive search indexing, or PDF/DOCX layout engines.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Articulates a coherent concurrency model (CRDT like Yjs/RGA or server-sequenced OT) with concrete tradeoffs (offline merge simplicity vs. tombstone/metadata overhead) and 0ms optimistic local rendering.
  - Routes editors of a `doc_id` to sticky collaboration servers with leased ownership + fencing epochs for crash failover and jittered client reconnects.
  - Bounds document open latency to <300ms using `latest snapshot (S3) + bounded tail ops`, keeps presence strictly ephemeral in RAM, pushes immediate ACL revocations, and solves per-user undo via inverse ops.
- **Lean No Hire Signals:**
  - Uses naive whole-document locking or Last-Write-Wins overwrites, or waits for a server round-trip before showing a typed character locally.
  - Persists 1M/s cursor movements to the durable op log, or replays 500K historical operations on every document open.
  - Forgets split-brain protection on sticky-server failover, or implements undo by rolling back global document version history (clobbering other users' edits).
