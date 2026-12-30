# 27 - Distributed Object Storage (S3-Style) - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Multi-tenant immutable blob storage organized into buckets and keys, PUT/GET/DELETE and prefix-based LIST operations, multipart uploads for large objects, object versioning, strong read-after-write consistency, extreme durability (11 nines), and background corruption detection/repair plus orphan garbage collection.
- **Out of scope:** POSIX file-system semantics (in-place byte edits, directory renames, file locks), full IAM policy language evaluation engine, cross-region active-active replication, storage-class glacier tape logistics, and customer billing/metering UI.

## Opening Prompt (Given Upfront)

Design a multi-tenant distributed object storage service where applications can organize files in buckets and reliably store, retrieve, list, and delete objects of varying sizes.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Data model:** Flat namespace inside each bucket mapping `(bucket_name, object_key)` to an immutable binary blob plus small user/system metadata (`Content-Type`, `ETag`, size, custom tags). Keys may contain `/` characters for prefix-based listing.
  - **Core API operations:** `CreateBucket`, `PutObject`, `GetObject` (including byte-range reads), `DeleteObject`, `ListObjects` (paginated prefix listing, default 1,000 keys/page), and multipart upload (`Initiate`, `UploadPart`, `Complete`, `Abort`) for large files (parts 5 MB to 5 GB, up to 10,000 parts).
  - **Immutability and versioning:** Objects are immutable once written; overwriting an existing key replaces it (or creates a new `version_id` when bucket versioning is enabled, with deletes adding a delete marker rather than erasing old versions).
  - **Metadata vs. payload:** System metadata is small (~1 KB per object); objects are opaque binary blobs with no server-side schema parsing.

- **Scale, Traffic & Payload Numbers**
  - **Total storage:** 1 EB (10^18 bytes) logical stored data in a single large region across ~1 trillion (10^12) objects and ~10M multi-tenant buckets (average object ~1 MB, heavily bimodal between KB-scale small files and multi-MB/GB data-lake objects).
  - **Request rate:** 2M total ops/s sustained in the region (~1.4M GET/s, ~400K PUT/DELETE/s, ~200K LIST/s), peaking at 5M ops/s; hot buckets/prefixes can hit 50K req/s.
  - **Object sizes:** From 0 bytes up to 5 TB (via multipart upload, with single-PUT cap at 5 GB).
  - **Bandwidth:** ~500 GB/s (4 Tbps) sustained aggregate data-plane throughput (~350 GB/s reads + ~150 GB/s writes), peaking at ~1.5 TB/s (12 Tbps) across storage nodes.

- **Non-Functional SLOs & Consistency**
  - **Durability:** 99.999999999% (11 nines) annual object durability; must survive concurrent disk failures, rack outages, and a full Availability Zone (AZ) failure without losing acknowledged data.
  - **Consistency:** Strong read-after-write consistency for PUTs, overwrites, DELETEs, and LISTs across all objects (once a PUT or DELETE returns 200 OK, any subsequent GET or LIST reflects the new state).
  - **Availability:** 99.99% availability for reads and writes across 3+ AZs within a region.
  - **Latency:** Under 30ms p99 TTFB for small-object (<=64 KB) GET/PUT within the region; under 100ms p99 for paginated LIST.
  - **Failure behavior:** Uncommitted or abandoned multipart uploads expire and are garbage-collected after a lifecycle window (e.g., 7 days); silent bit corruption on disk must be detected via end-to-end checksums and automatically repaired.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Focus on a single multi-AZ region (3+ physically isolated AZs) for the core design; cross-region replication is out of scope unless asked as a brief extension.
  - **Clients:** Internal and external cloud applications, data-lake jobs, web backends, and SDKs over HTTPS REST APIs.
  - **Out of scope:** Fine-grained IAM policy compiler, POSIX mount semantics, server-side structured querying on objects, and billing/invoicing pipelines.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Durability scheme (3x replication vs. Reed-Solomon erasure coding):** If the candidate asks how to store chunks durably, bounce it back: ask how replication and erasure coding compare on storage overhead (3x vs. ~1.3-1.5x), small-object write latency, CPU overhead, and recovery bandwidth.
- **Metadata store architecture (hash-partitioned vs. range-partitioned by `(bucket, key)`):** Ask how each partitioning strategy handles `ListObjects` with a prefix versus hot-key traffic on sequential prefixes (like `logs/2026/01/01/...`).
- **Storage engine layout on data nodes (one OS file per object vs. append-only packed chunks/volumes):** Ask what happens to filesystem inodes, disk seeks, and fragmentation when storing billions of 4 KB objects.
- **Data placement / routing (consistent hashing vs. placement service with virtual extents/volumes):** Ask how each handles heterogeneous disks, AZ failure-domain constraints, rebalancing, and tracking degraded shards.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Multipart upload atomicity and abandoned-part garbage collection:** A client uploads 500 parts of a 50 GB file, and either crashes before calling `CompleteMultipartUpload` or retries `Complete` twice concurrently while another client overwrites the same key. How do you make `Complete` atomic and consistent, and how do you reclaim terabytes of orphaned parts without deleting active uploads?
- **Bit rot, silent corruption, and full-AZ outage recovery:** A storage node loses 2 drives in one AZ while silent disk corruption flips bits on a cold object that has not been read in 2 years. Walk through checksum verification, background scrubbing, and how your repair coordinator reconstructs missing chunks without saturating cluster network bandwidth.
- **Hot prefix in a range-partitioned metadata tier:** One enterprise tenant writes 50K PUTs/s into keys prefixed with `events/2026-05-01/...`, hammering a single metadata partition while still needing sorted `ListObjects` queries. How do you detect and split hot partitions dynamically without breaking strong read-after-write consistency?
- **Small objects vs. erasure coding overhead:** Erasure coding (e.g., 8+4) saves petabytes on 100 MB objects, but splitting a 2 KB object into 8 tiny 256-byte stripes across 12 disks across 3 AZs destroys IOPS and tail latency. How do you handle tiny objects alongside multi-GB objects cleanly in one storage system?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** If you store metadata and raw multi-GB object payloads in the same database, or store every 10 KB object as an individual OS file on disk, where does the system break at exabyte scale?
- **Level 2 (Constraint/Property):** Notice two distinct requirements: `ListObjects` and strong read-after-write consistency govern tiny mutable metadata records, while 11-nines durability at exabyte scale governs large immutable byte streams spread across independent AZ failure domains.
- **Level 3 (Conceptual Pivot):** Separate the system into a strongly consistent, range-partitioned Metadata Service (mapping `(bucket, key, version)` -> ordered chunk/extent pointers) and an immutable Data Storage layer that packs small objects into large append-only volumes and protects data across AZs with erasure coding (or replication for hot/tiny writes) plus checksummed background scrubbing.
- **Level 4 (Direct Rescue):** Route API requests through stateless frontends; write object bytes first to append-only data-node volumes across >=3 AZs (3x replication for small/hot writes compacted asynchronously into Reed-Solomon erasure-coded stripes for large/cold chunks) with end-to-end checksums; commit the object pointer atomically in a range-partitioned, consensus-backed Metadata DB to guarantee strong read-after-write consistency; track multipart staging IDs with TTL leases for async GC and run rate-limited background scrubbers to detect and rebuild degraded stripes.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before separating the metadata plane from the data plane:

1. **Object semantics, versioning, and listing:** "Are objects strictly immutable (no in-place byte edits), must we support prefix-based `ListObjects`, byte-range reads, multipart uploads, and optional bucket versioning?"
   - *Optimal default to propose:* Flat `(bucket, key)` namespace, immutable blobs, prefix `ListObjects`, byte-range GETs, multipart uploads (up to 5 TB), and optional versioning.
2. **Scale, object size distribution, and throughput:** "What regional storage capacity, object count, size distribution, and ops/s should we design for?"
   - *Optimal default to propose:* 1 EB logical storage across ~1T objects (0 B to 5 TB, bimodal small + large), 2M sustained / 5M peak ops/s, 500 GB/s sustained bandwidth.
3. **Consistency model:** "Do PUTs, overwrites, DELETEs, and LISTs require strong read-after-write consistency, or is eventual consistency allowed?"
   - *Optimal default to propose:* Strong read-after-write consistency across all operations (modern S3 standard).
4. **Durability and failure domain:** "What durability target and failure domains must we survive in a single region?"
   - *Optimal default to propose:* 11 nines (99.999999999%) annual durability across 3+ AZs, surviving concurrent disk failures and a full AZ outage with zero data loss.
5. **Scope cuts:** "Should we focus on a single multi-AZ region and treat IAM policy compilation, POSIX semantics, and cross-region replication as out of scope?"
   - *Optimal default to propose:* Yes - single multi-AZ region core storage architecture.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Physical Raw Storage (Replication vs. Erasure Coding):**
  - Logical data: `1 EB` (`10^18 B`) across `1 trillion` (`10^12`) objects.
  - Naive 3x replication across 3 AZs: `3.0 EB` raw disk (150,000 x 20 TB HDDs).
  - Reed-Solomon `RS(8,4)` erasure coding (`8` data shards + `4` parity shards spread 4 per AZ across 3 AZs = `1.5x` overhead, survives any 4 simultaneous shard losses including an entire 4-shard AZ outage!): `1.5 EB` raw disk (saves `1.5 EB` = 75,000 drives!).
  - Practical hybrid: tiny/hot objects use 3x replication on ingest (~5-10% of bytes) and compact asynchronously into large erasure-coded stripes (`~1.55 EB` total raw).
- **Metadata Footprint:**
  - `1 trillion` objects x `1 KB` metadata = `1 PB` logical metadata (`~3 PB` raw with 3x Raft/Paxos replication across AZs). Requires a horizontally sharded, range-partitioned distributed KV/SQL store across thousands of metadata partitions.
- **Request & Bandwidth Breakdown:**
  - Sustained: `2M ops/s` (`1.4M GET/s` @ ~250 KB avg = `350 GB/s`; `400K PUT/DELETE/s` @ ~375 KB avg = `150 GB/s`; `200K LIST/s`) -> `500 GB/s` (`4 Tbps`) aggregate; peak `5M ops/s` -> `1.5 TB/s` (`12 Tbps`).
- **Hot Cache / Index Memory:**
  - Metadata partition routing map (`~1M` range partitions x `200 B` = `~200 MB`) fits completely in every Frontend's RAM!
  - Per storage node (e.g., 24 x 20 TB drives = `480 TB` raw): each append-only volume holds `1-10 GB` of packed blobs; in-RAM volume index (`~32 B` per packed chunk) uses `<32-64 GB` RAM per node so small-object reads take a single disk seek.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTPS REST API:**
  - `PUT /{bucket}/{key}` (single PUT `<=5 GB`, headers `Content-MD5` / `x-amz-checksum-sha256`) -> `200 OK { ETag, version_id }`.
  - `GET /{bucket}/{key}` (optional `Range: bytes=start-end`, `versionId`) -> streams bytes + `ETag`.
  - `DELETE /{bucket}/{key}` -> removes key (or writes a delete marker if versioned).
  - `GET /{bucket}?prefix={p}&delimiter=/&continuation_token={t}&max_keys=1000` -> paginated lexicographical key listing.
  - Multipart: `POST /{bucket}/{key}?uploads` -> `upload_id`; `PUT /{bucket}/{key}?partNumber=N&uploadId=id`; `POST /{bucket}/{key}?uploadId=id` (atomic `Complete`); `DELETE` (`Abort`).
- **Metadata Service Data Model (Range-Partitioned Raft/Paxos KV Store, e.g., FoundationDB / Spanner-style):**
  - Rationale: Range-partitioning by `(bucket_id, object_key)` keeps keys lexicographically sorted so `ListObjects(prefix)` is a fast sequential range scan, while per-partition Raft/Paxos consensus across 3 AZs provides linearizable strong read-after-write consistency.
  - Table `objects`: Primary key `(bucket_id, object_key, version_id DESC)` -> `{ status: ACTIVE|DELETE_MARKER, size_bytes, etag, checksum_sha256, content_type, manifest_extents: [{ extent_id, offset, length, ec_group_id }], created_at }`.
  - Table `multipart_uploads`: Primary key `(bucket_id, upload_id)` -> `{ object_key, status: OPEN|COMPLETED|ABORTED, expires_at }` + `multipart_parts (upload_id, part_number) -> { extent_id, size_bytes, etag }`.
- **Data Storage Layer (Append-Only Packed Volumes / Extents):**
  - Rationale: Storing 1 trillion small objects as individual OS files exhausts ext4/XFS inodes and causes random-I/O fragmentation. Instead, data nodes pack immutable objects sequentially into large `1-10 GB` **append-only volume files** (`(volume_id, byte_offset, length)`), paired with an Extent Placement Service tracking `(extent_id -> [12 data nodes across 3 AZs], health_state)`.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Client SDK] --HTTPS--> [L7 Frontend Fleet (Auth, TLS, Checksums, Routing Cache)]
                               |                          |
                1. Data write  |                          | 2. Atomic metadata commit
                   (or read)   v                          v
                  [Data Plane Storage Nodes]    [Range-Partitioned Metadata Service]
                   (3+ AZs, Append-Only          (Raft/Paxos across 3 AZs,
                    Packed Volumes + RS(8,4)      sorted by (bucket_id, key))
                    Erasure-Coded Extents)                |
                               ^                          |
                               |     3. Health / Scrub /  |
                               +---  Repair & Async GC ---+
                                   [Placement & Repair Coordinator]
```

- **Write Path (`PutObject` - Data-Before-Metadata Commit):**
  1. Frontend authenticates, validates bucket quota, and streams bytes while computing end-to-end CRC32C/SHA-256 checksums.
  2. Placement Service allocates a writable extent/stripe spread across 3 AZs:
     - Small/hot objects (`<1 MB`): written synchronously with **3x replication** across 3 AZs (`<30ms` p99) into append-only journal volumes, then compacted asynchronously into `RS(8,4)` erasure-coded extents in the background.
     - Large objects (`>=1 MB` or multipart parts): striped directly into `RS(8,4)` (8 data + 4 parity shards, 4 shards per AZ) and flushed to disk across AZs.
  3. Only AFTER durable quorum writes succeed on storage nodes, Frontend commits the new `(bucket_id, key, version_id) -> manifest_extents` pointer atomically to the owning Metadata partition (Raft quorum across 3 AZs).
  4. Returns `200 OK`. Because metadata commits last via Raft, any immediate `GET` or `LIST` sees the new version with strong read-after-write consistency; any failed/abandoned write simply leaves unreferenced bytes for async GC.
- **Read Path (`GetObject` & `ListObjects`):**
  1. `GetObject`: Frontend looks up the metadata partition from its cached partition map, performs a linearizable read on the partition leader to get `manifest_extents` (plus byte-range slice offsets), reads only the needed data chunks from the nearest AZ's storage nodes (verifying checksums on read; reconstructing from parity shards transparently if a node/AZ is degraded), and streams bytes to the client.
  2. `ListObjects(prefix)`: Frontend scans the lexicographically sorted metadata partition(s) covering `(bucket_id, prefix)` up to `max_keys` and returns a `continuation_token` for the next page.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Small Objects vs. Erasure Coding (Bimodal Workload):**
  - Splitting a 4 KB object into 8 x 512-byte RS shards across 12 disks destroys IOPS and tail latency. Solve by ingesting small objects into **3x-replicated append-only log volumes** across 3 AZs (1 write per AZ, `<30ms` p99), then packing thousands of immutable small objects together into large 64-256 MB sealed chunks in the background and applying `RS(8,4)` erasure coding across the sealed chunk (achieving 1.5x raw overhead without paying small-object IOPS penalties).
- **Core Bottleneck 2 - Hot Prefix Partition Splits in Range-Partitioned Metadata:**
  - Sequential keys like `events/2026-05-01/...` hammer one metadata range partition (50K PUTs/s). The Metadata Service monitors per-partition QPS/latency continuously and executes **automatic dynamic range splits** (dividing a hot key range at its midpoint key into two independent Raft groups on separate servers within seconds) without breaking sorted `ListObjects` or strong consistency.
- **Core Bottleneck 3 - Atomic Multipart Complete, Abandoned GC & Bit-Rot Repair:**
  - *Multipart:* `UploadPart` writes immutable chunks and records `(upload_id, part_number)`. `CompleteMultipartUpload` executes an **atomic metadata transaction** assembling the ordered manifest of part extents into the final `(bucket, key, version_id)` (no copying of 50 GB of bytes!). Concurrent `Complete` retries are idempotent; overwritten keys or expired `OPEN` uploads (>7d TTL) become unreachable and are reclaimed asynchronously by a Mark-and-Sweep / reference-counted Volume Compactor.
  - *Bit rot & AZ repair:* Every chunk stores end-to-end checksums checked on every read and by continuous rate-limited **background scrubbers**. If a drive fails or checksum mismatches, the Repair Coordinator reads any 8 healthy shards of the `RS(8,4)` stripe, reconstructs the missing shard, and writes it to a healthy node (throttling repair bandwidth so customer traffic is never starved).
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT write Reed-Solomon Galois-field polynomial math, implement Raft leader election code from scratch, design Glacier tape-robot logistics, build an IAM JSON policy evaluation engine, or solve cross-region active-active multi-master conflict resolution.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Cleanly decouples the strongly consistent, range-partitioned **Metadata Plane** (enabling sorted `ListObjects` + atomic commits) from the immutable **Data Plane** (append-only packed volumes).
  - Writes data chunks durably BEFORE committing metadata, and explains how `CompleteMultipartUpload` is a zero-copy metadata manifest commit.
  - Contrasts 3x replication vs. cross-AZ `RS(8,4)` erasure coding quantitatively (3.0 EB vs 1.5 EB, surviving full AZ outage) AND handles small-object write amplification via replicated log compaction.
  - Covers dynamic hot-prefix range splitting, end-to-end checksum scrubbing/repair, and async orphan/multipart garbage collection.
- **Lean No Hire / No Hire Signals:**
  - Hash-partitions metadata by `hash(bucket, key)` and then cannot support lexicographical `ListObjects(prefix)` without scattering across every shard in the cluster.
  - Stores one OS file per object on ext4/XFS for 1 trillion objects or relies solely on 3x replication without discussing erasure coding at exabyte scale.
  - Commits metadata before data chunks are durable (breaking read-after-write consistency) or copies 50 GB of bytes on `CompleteMultipartUpload`.
  - Omits AZ-aware placement (putting multiple parity shards in the same AZ so one AZ outage loses data) or ignores silent disk corruption / abandoned multipart GC.
