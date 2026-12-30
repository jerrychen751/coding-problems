# 08 - Cloud File Storage and Sync - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/08 - Cloud File Storage and Sync.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Uploading, downloading, renaming, moving, and deleting files and nested folders; automatic near-real-time multi-device sync using chunk-level delta transfers and content-addressed deduplication; file version history and restore; safe conflict handling for concurrent offline edits; and sharing files/folders with read/write permissions across users.
- **Out of scope:** Real-time character-by-character collaborative document editing (OT/CRDT like Google Docs), full-text content search indexing inside documents/PDFs, photo thumbnail/video transcoding galleries, client-side zero-knowledge encryption key escrow, and enterprise billing/admin compliance portals.

## Opening Prompt (Given Upfront)

Design a personal and team cloud file storage and multi-device synchronization service like Dropbox or Google Drive that keeps files synced across devices while minimizing bandwidth and storage.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Automatic near-real-time sync:** Yes. Desktop and mobile clients watch local synced folders and automatically propagate edits, renames, moves, and deletes to all of a user's other devices within a few seconds when online, and catch up cleanly after being offline.
  - **Delta/chunk-level sync and deduplication:** Both are in scope. Modifying a small portion of a large file must transfer only changed chunks rather than re-uploading the whole file, and identical chunks should be deduplicated to save bandwidth and storage (candidate should discuss security/privacy tradeoffs of per-user vs. cross-user dedup).
  - **Concurrent offline edit conflicts:** Never silently overwrite another device's edit. Use conflict copies (e.g., `report (Device B's conflicted copy).docx`) rather than attempting automatic file-format merging.
  - **Sharing, permissions, and version history:** Both are in scope. Users can share files or folders with read-only or read-write permissions (changes in a shared folder sync to all collaborators), and users can view/restore prior file versions and recover deleted files within a retention window.
  - **Maximum file size and distribution:** Max file size is 10 GB. Typical files are 10 KB to 10 MB (average ~500 KB - 1 MB), with a mix of small documents/code files and occasional multi-GB media or archive files.
- **Scale, Traffic & Payload Numbers**
  - **Users and sync traffic:** 50M DAU (~200M total users), average 2-3 devices per active user (up to 5). 500M sync events/files synced per day (~6K sync events/s avg, ~30K events/s peak).
  - **Storage scale:** Petabyte-scale object storage (e.g., ~500M x ~500 KB average delta/new file -> ~250 TB/day raw before dedup/compression; multi-hundred-PB total stored corpus across 200M users). Assume ~500 files per user on average (~100B total file metadata records across all users).
  - **Chunk and metadata payload:** Typical chunk size ~2-4 MB (or variable chunks averaging ~4 MB) -> a 10 GB file is ~2,500 chunks; file metadata row ~500 bytes plus ~32-byte content hash per chunk.
  - **Retention & failure behavior:** Retain 30 days of prior file versions and soft-deleted items before garbage-collecting unreferenced chunks. While offline, clients queue local file mutations in a local journal and reconcile sequentially on reconnect; uncommitted orphan chunks from aborted uploads are purged after a grace period (e.g., 24-48h).
- **Non-Functional SLOs & Consistency**
  - **Consistency:** Strong consistency for file metadata, folder hierarchy, and revision checks (zero silent overwrites; atomic multi-chunk commits so other devices never see half-uploaded files).
  - **Availability & durability:** 99.99% metadata availability; 11 nines (99.999999999%) durability for stored file chunks.
  - **Sync latency & efficiency:** Online devices should learn of remote changes within <5 seconds; minimize upload/download bandwidth via chunking, compression, and content-addressed dedup.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global users accessing regional edge/block storage with metadata anchored per user/namespace or replicated across regions.
  - **Clients:** Desktop sync agents (macOS/Windows/Linux with local file-watcher + local metadata DB), mobile apps (on-demand download), and web browser UI.
  - **Out of scope:** Real-time multi-cursor collaborative document editing, full-text file search, media preview transcoding, and billing/quota-purchase flows.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Chunking algorithm:** Fixed-size chunking (e.g., 4 MB blocks) vs. content-defined chunking (e.g., Rabin fingerprinting / FastCDC) -> Ask what happens to delta sync when a user inserts 10 bytes at the beginning of a 1 GB file.
- **Deduplication scope:** Per-user/per-namespace dedup vs. global cross-user content-addressed dedup -> Ask about storage savings vs. side-channel privacy attacks (probing whether another user owns a specific file hash) and encryption implications.
- **Change-notification transport:** Long polling vs. WebSockets vs. Server-Sent Events (SSE) with cursor-based delta pull -> Ask how online devices get sub-5s alerts and how offline devices catch up without polling storms.
- **Metadata database choice:** Sharded relational DB (ACID transactions per user/namespace) vs. distributed NoSQL -> Ask how their choice guarantees atomic directory moves, optimistic concurrency on file revisions, and shared-folder ACL checks.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Atomic multi-chunk commit protocol:** Trace every step when a user modifies a 1 GB file so no other device ever downloads a half-uploaded file or dangling chunk reference (hash locally -> ask server which chunks are missing -> upload missing chunks to block store -> commit new revision with ordered chunk-hash list and expected `parent_revision`).
- **Wrench 1 - Concurrent offline edits on two devices:** Laptop A and Desktop B both go offline on v5 of `budget.xlsx`, make different edits, and reconnect 1 minute apart. Probe the exact optimistic concurrency check (`expected_revision == current_revision`), how Device B's commit fails with a conflict, and how the conflict copy is created safely without losing either version.
- **Wrench 2 - Shared folder fan-out and permission revocation:** A company shares a folder with 500 teammates and edits 100 files at once; meanwhile, one departing employee's write permission is revoked. Probe how cursor/namespace fan-out avoids duplicating metadata 500 times and how revocation blocks in-flight commits.
- **Garbage collection of deleted/old chunks:** A user deletes a 5 GB file, or a 30-day old version expires, while some of its chunks are still referenced by other files or versions. Probe how chunk reclamation (reference counting vs. mark-and-sweep GC) avoids a race where GC deletes a chunk that an in-flight upload just decided not to re-upload because it existed.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens if a user inserts 1 byte at offset 0 of a 500 MB file under fixed-size 4 MB chunks, or trace what another device sees if metadata updates before all chunks finish uploading.
- **Level 2 (Constraint/Property):** File bytes are large and immutable once content-hashed, while folder structure, ACLs, and revision numbers are small and require strict atomic transitions to prevent silent overwrites.
- **Level 3 (Conceptual Pivot):** Split the architecture into a Block/Chunk Transfer Plane (content-addressed immutable chunks uploaded directly to object storage) and a Strongly Consistent Metadata/Sync Control Plane (ordered chunk lists, optimistic revision checks, and cursor-based change feeds).
- **Level 4 (Direct Rescue):** Chunk files on the client (preferring content-defined chunking), hash each chunk (SHA-256), upload only missing compressed chunks directly to object storage, then execute an atomic metadata commit with `expected_revision` (creating a conflict copy on mismatch); push lightweight "cursor advanced" notifications via WebSocket/long-poll so devices pull deltas since their last cursor; and reclaim unreferenced chunks after the 30-day grace window via delayed mark-and-sweep GC.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Delta chunking and deduplication:** "When a user edits a small section of a large file, should we sync only changed chunks and deduplicate identical blocks across versions or users?" (Default to propose: chunk-level delta sync + per-namespace/per-user content-addressed dedup, noting security risks of global cross-user dedup.)
2. **Offline edit conflict resolution:** "If two offline devices edit the same file concurrently, should we attempt automatic merging or preserve both via a conflict copy?" (Default to propose: never silently overwrite; detect via optimistic revision check and create a conflict copy.)
3. **Sharing, permissions, and version history:** "Are shared folders with read/write ACLs and 30-day version/delete recovery in scope?" (Default to propose: yes for both; real-time character-level collaborative editing like Google Docs is out of scope.)
4. **Scale, file sizes, and device fan-out:** "How many DAU, devices per user, daily sync events, and max file size should we size for?" (Default to propose: 50M DAU, 2-3 active devices/user, 500M sync events/day, max 10 GB file, ~500 KB avg delta.)
5. **Consistency and sync latency targets:** "Do we need strong consistency on file metadata/revisions so devices never see partial uploads, and how fast must remote edits appear on online devices?" (Default to propose: strongly consistent metadata/revisions, atomic multi-chunk commits, <5s sync notification to online devices.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Sync Event QPS:** 500M sync events/day / 86,400 s = ~5,787 (~6K sync events/s avg); ~30K events/s peak (~5x).
- **Concurrent online devices:** 50M DAU x 2-3 active devices = ~100-150M active devices (~20-30M concurrently online holding sync notification connections).
- **Block storage growth:** 500M events/day x 500 KB avg delta = ~250 TB/day raw before dedup/compression -> assuming ~50% combined dedup + compression savings, ~125 TB/day (~45 PB/year net) stored in object storage.
- **Metadata storage:** 200M total users x ~500 files/user = ~100B file rows x ~500 B = ~50 TB raw metadata (~150 TB with 3x replication + version history). Active 50M DAU hot metadata working set ~12 TB; hot namespace/folder cache ~1-2 TB RAM across regional cache nodes.
- **Bandwidth:**
  - Upload ingress: 250 TB/day / 86,400 s = ~2.9 GB/s (~23 Gbps) raw avg (~14.5 GB/s / ~116 Gbps peak); ~1.45 GB/s (~11.5 Gbps) avg after ~50% dedup/compression.
  - Download egress (~2 other devices syncing each edit on avg): ~2.9 GB/s (~23 Gbps) net avg (~14.5 GB/s / ~116 Gbps net peak).
- **Chunk math for max file:** 10 GB / 4 MB avg chunk = ~2,500 chunks x 32 B SHA-256 = ~80 KB chunk-manifest payload per max-size file.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Sync & Block APIs (HTTPS/gRPC):**
  - `POST /v1/blocks/check` (`{namespace_id, chunk_hashes[]}`) -> `200 OK` `{missing_hashes[], presigned_upload_urls[]}` (uploads compressed chunks directly to Block/Object Storage, bypassing metadata servers).
  - `POST /v1/files/commit` (`{namespace_id, file_id, parent_folder_id, name, expected_revision, chunk_hashes[], total_size}`) -> `200 OK` `{new_revision, namespace_cursor}` or `409 Conflict` `{current_revision}` (triggers client conflict-copy flow).
  - `GET /v1/sync/poll?namespace_cursors={ns1:c1,...}` (long-poll or lightweight WebSocket notification signaling "namespace `ns1` advanced past `c1`").
  - `GET /v1/sync/delta?namespace_id={ns}&cursor={c}&limit=500` -> `200 OK` `{changes: [FileMetadataDelta], next_cursor, has_more}` (pull metadata deltas + download pre-signed URLs for missing chunks).
- **Storage choices & rationale:**
  - **Block / Chunk Store:** Content-addressed Object Storage (S3/GCS) keyed by `chunk_hash` (SHA-256 of compressed chunk), immutable once written, 11-nines durability.
  - **Metadata & Namespace Journal DB:** Sharded Relational DB (Postgres/MySQL) sharded by `namespace_id` (a user's root space or a shared folder gets its own `namespace_id`). Relational ACID transactions guarantee atomic folder renames/moves, optimistic revision checks (`WHERE file_id = ? AND current_revision = ?`), and strictly monotonic per-namespace sync cursors.
  - **Notification Tier:** Stateless/lightweight Notification Gateways (WebSocket or HTTP long-poll) backed by Redis Pub/Sub mapping `namespace_id -> subscribed_device_gateways`.
- **Key schema & sharding:**
  - `files` table (sharded by `namespace_id`): PK = `(namespace_id, file_id)`, columns = `parent_id`, `name`, `current_revision`, `status` (`ACTIVE`|`DELETED`), `updated_at`. Unique index on `(namespace_id, parent_id, name)` where `status = ACTIVE`.
  - `file_revisions` table: PK = `(namespace_id, file_id, revision)`, columns = `chunk_hash_list` (ordered SHA-256 list or manifest pointer), `size_bytes`, `author_id`, `created_at` (retained 30 days for version restore).
  - `namespace_journal` table: PK = `(namespace_id, seq_cursor)` (monotonic sequence per namespace; every commit appends a row inside the SAME DB transaction as `files` + `file_revisions` -> guarantees gap-free delta sync).
  - `namespace_acl` table: PK = `(namespace_id, user_id)`, column = `role` (`OWNER`|`WRITE`|`READ`).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Desktop Client A]                                   [Desktop Client B]
   (Watcher + CDC Chunker + Local SQLite)               (Local SQLite + Cursor)
     |  (1) Check missing hashes / (3) Commit rev             ^         |
     |  (2) Direct chunk PUT                                  | (5)     | (6) Pull delta
     v                        v                               | Alert   |     + GET chunks
  [Metadata / Sync API]   [Block Storage (S3)]      [Notification GW]   |
     |            |          ^  (content-addressed)           ^         |
     | (ACID tx)  |          +--------------------------------|---------+
     v            v                                           |
  [Sharded Metadata DB] --(4) Emit {namespace_id, cursor}-----+
   (files, revisions, journal, ACLs)   (via Kafka / Redis PubSub)
```

- **Upload / edit commit path (Atomic multi-chunk protocol):**
  1. Local Watcher detects a save on Client A. Client splits the file using **Content-Defined Chunking (FastCDC / Rabin fingerprinting, avg 4 MB)** so inserting bytes at offset 0 only changes the first chunk instead of shifting every downstream block.
  2. Client computes SHA-256 hashes, compresses chunks, and calls `POST /v1/blocks/check`. Server verifies which hashes already exist in the user's namespace/block index and returns pre-signed upload URLs only for missing chunks.
  3. Client uploads missing chunks directly to Block Storage in parallel (verified by content-hash checksum).
  4. Client calls `POST /v1/files/commit` with `expected_revision` and ordered `chunk_hashes[]`. Inside one ACID DB transaction on `namespace_id`'s shard: verify user has `WRITE` ACL, check `current_revision == expected_revision`, verify all chunks exist, insert `file_revisions(rev+1)`, update `files`, and append a new `seq_cursor` to `namespace_journal`.
  5. Post-commit, publish `{namespace_id, new_cursor}` to the Notification Service -> alerts online devices in <5s.
- **Sync / download path (Client B):**
  1. Client B receives a tiny "cursor advanced" ping over WebSocket/long-poll (or reconnects after being offline) and calls `GET /v1/sync/delta?namespace_id=N&cursor=last_cursor`.
  2. Server returns ordered `namespace_journal` entries since `last_cursor` (coalescing multiple rapid edits to the same file to its latest revision).
  3. Client B diffs the new `chunk_hashes[]` against its local SQLite block cache, downloads only missing chunks directly from Block Storage (verifying SHA-256), reconstructs the file in a temporary local path, and atomically swaps (`rename()`) it into the synced folder so local apps never read half-written files.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Concurrent offline edits (conflict resolution without data loss):** Laptop A and Desktop B both edit `budget.xlsx` offline at `v5`. Laptop A reconnects first and commits `expected_revision=5 -> v6`. Desktop B reconnects next with `expected_revision=5`; the DB's optimistic concurrency check rejects with `409 Conflict (current=6)`. Desktop B downloads `v6` as `budget.xlsx`, then re-commits its local chunks as a new file `budget (Desktop B's conflicted copy).xlsx` (`expected_revision=0`), preserving both edits safely.
- **Core Bottleneck 2 - Shared-folder fan-out (500 teammates) & instant permission revocation:** Giving each shared folder its own `namespace_id` means editing 100 files writes metadata **once** in that shared namespace (not 500 copies!). All 500 collaborators hold cursors on that `namespace_id` and receive one lightweight pub/sub ping. Because every `/files/commit` and `/sync/delta` checks `namespace_acl` inside the shard's strongly consistent DB, revoking a departing employee's `WRITE` role immediately blocks in-flight commits and cuts off future delta pulls.
- **Core Bottleneck 3 - Safe chunk garbage collection vs. in-flight dedup race:** Deleting a 5 GB file or expiring 30-day versions cannot immediately delete chunks because (a) other files/revisions may reference the same hash, and (b) an in-flight upload may have just checked `/blocks/check`, saw chunk `H` existed, and skipped uploading it before committing. Solve with **delayed mark-and-sweep GC + grace period**: never delete a chunk created or referenced within the last 24-48h, mark chunks with `ref_count == 0` as `PENDING_GC` for a grace window (during which `/blocks/check` treats `PENDING_GC` chunks as missing and forces re-upload, or revives them atomically), and sweep only after the window elapses.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not design OT/CRDT real-time collaborative document merging, full-text OCR/search indexing, media transcoding galleries, or cross-user global deduplication with proof-of-ownership cryptography (stick to per-namespace/per-user dedup and call out the side-channel privacy risk of global dedup).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Cleanly separates the immutable content-addressed Block Plane (direct to object storage) from the strongly consistent ACID Metadata/Sync Plane sharded by `namespace_id`.
  - Uses content-defined chunking (explaining why fixed-size chunks fail on front-of-file insertions), atomic multi-chunk commit (`upload chunks first -> commit metadata with expected_revision`), and cursor-based delta sync.
  - Handles offline conflict copies, shared-folder `namespace_id` modeling without 500x metadata duplication, and the GC-vs-in-flight-upload race cleanly.
- **Lean No Hire signals:**
  - Uploads whole 10 GB files on every minor edit, proxies raw file bytes through metadata servers, or updates file metadata before all chunks finish uploading (exposing corrupt/half-uploaded files).
  - Uses last-write-wins timestamps (silently clobbering offline edits) or polls every folder every second from 100M devices.
  - Deletes chunks immediately upon file delete without addressing shared references, 30-day version retention, or GC races.
