# 11 - Distributed Key-Value Store - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/11 - Distributed Key-Value Store.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Point-lookup APIs (`get(key)`, `put(key, value, context)`, `delete(key)`) with opaque version/context support for concurrent updates.
  - Horizontal key partitioning and replication across N distinct failure domains (racks/AZs).
  - Per-request or per-table tunable read quorum (R) and write quorum (W) consistency.
  - Handling transient node outages, permanent node failures, and cluster membership changes / scaling.
  - High-level single-node storage engine write and read path (durability and fast disk reads).
- **Out of scope:**
  - Range queries, ordered scans, secondary indexes, and SQL/query planners.
  - Multi-key ACID transactions and cross-region active-active replication protocols.
  - Authentication, fine-grained RBAC, billing, and cluster provisioning control planes.

## Opening Prompt (Given Upfront)

Design a horizontally scalable, fault-tolerant distributed key-value store that supports reading and writing values by key with high availability and configurable consistency.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **AP vs. CP priority:** Prioritize high availability (AP) with tunable per-request or per-table quorums (R and W over replication factor N), allowing callers to choose stronger read-your-writes freshness (`R + W > N`) or lower-latency eventual reads (`R = 1`).
  - **Key and value sizes:** Keys are up to 100 bytes; values average ~1 KB and are capped at 10 KB (large binary blobs are out of scope).
  - **Query patterns:** Point lookups only (`get(key)`, `put(key, value, context)`, `delete(key)`). Range queries, secondary indexes, and multi-key transactions are out of scope.
  - **Node topology (symmetric vs. leader-follower):** The product requirement is no single-leader availability bottleneck and continuous read/write availability through single-node or single-AZ outages. Do not dictate leaderless vs. leader-follower per shard; bounce that topology choice back to the candidate.
  - **Concurrent conflicting writes:** Concurrent writes during network partitions or races must not silently corrupt data. The API accepts an opaque version/context token on `put` and can either return sibling versions on `get` for client-side reconciliation or apply a configured resolution policy (bounce the versioning and conflict-resolution mechanism back to the candidate).
  - **Cluster lifecycle:** Must support adding/removing storage nodes smoothly with minimal data movement, plus surviving both brief node restarts and permanent disk/node loss.
- **Scale, Traffic & Payload Numbers**
  - **Logical and replicated data:** 100 TB logical dataset; 300 TB total replicated data at replication factor N = 3 across hundreds of storage nodes.
  - **Throughput:** 1M operations/sec sustained across the cluster (assume ~70% reads / 30% writes, ~3x peak bursts to 3M ops/sec).
  - **Payload & bandwidth:** ~1 KB average value size -> ~1 GB/s average cluster payload bandwidth (~300 MB/s logical writes, ~900 MB/s replicated write traffic at N = 3).
  - **Retention & deletes:** Keys live until overwritten or explicitly deleted; deletes must propagate reliably so deleted keys do not reappear after a downed node returns.
- **Non-Functional SLOs & Consistency**
  - **Latency:** <10ms p99 for quorum reads and writes within a single region.
  - **Availability:** Remain readable and writable during single-node and single-AZ outages (target 99.99% availability).
  - **Durability:** Zero loss of acknowledged writes once the required write quorum replicas have persisted them.
  - **Consistency:** Tunable per-request or per-table R and W; note that under temporary node failure or relaxed quorum fallback, `R + W > N` reduces staleness but does not guarantee strict linearizability.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Single cloud region spanning 3+ Availability Zones (each key's N replicas must land in distinct AZs). Multi-region active-active replication is out of scope.
  - **Clients:** Internal microservices within the same VPC calling over an RPC/binary client SDK or stateless coordinator tier.
  - **Out of scope:** Multi-tenant authentication/IAM, encryption-at-rest key management, backup/restore to cold storage, and administrative UIs.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Leaderless (Dynamo-style) vs. leader-follower per shard:** Ask how each handles single-AZ write availability, failover latency, and read/write consistency.
- **Consistent hashing with virtual nodes vs. fixed hash-slot range partitioning:** Ask how each balances load across heterogeneous nodes and limits data movement when adding or removing nodes.
- **Vector clocks / dotted version vectors (client conflict resolution) vs. physical timestamps (Last-Write-Wins):** Ask what fails under clock skew and what happens to concurrent cart/counter updates.
- **LSM-tree (WAL + MemTable + SSTables + Bloom filters) vs. B-tree on-node storage engine:** Ask how each trades write amplification, sequential write throughput, and point-read I/O at 1M ops/s.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - Partitioning & AZ-Aware Replication:** "You placed nodes on a ring and walk clockwise for N = 3 replicas. What happens if three consecutive virtual nodes belong to hosts in the same AZ, or one node is 2x beefier than others? How do you guarantee distinct failure domains and minimal rebalancing?"
- **Probe 2 - Quorums, Conflicts & Versioning (Wrench: AZ Network Partition):** "Suppose N = 3, W = 2, R = 2. An AZ is partitioned for 3 minutes, and your cluster keeps accepting writes via sloppy quorum / hinted handoff. Why can a reader still see stale data or two divergent versions even though R + W > N? If you pick LWW to resolve it, what breaks when one node's NTP clock is 500ms ahead?"
- **Probe 3 - Failure Detection & Anti-Entropy (Wrench: Transient vs. Permanent Failure):** "Walk through two failure cases: (a) Node B reboots for 2 minutes, and (b) Node B loses its disk permanently and stays offline for 12 hours while hints expire. How do gossip, hinted handoff, read repair, and background anti-entropy (like Merkle trees) handle each without saturating cluster bandwidth? Also, what happens if a key was deleted while Node B was offline?"
- **Probe 4 - Single-Node Storage Engine (Wrench: 10x Write Burst + Point-Read p99):** "Each node takes thousands of writes and reads per second under a <10ms p99 SLA. Trace an exact write from network socket to durable disk, then trace a `get(key)` for a key that does not exist. Why doesn't compaction or checking dozens of on-disk files blow up your p99 read latency?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if you add one new storage node to a simple `hash(key) % num_nodes` scheme with 100 TB stored, or trace what happens to `put` when one of the three replicas is temporarily unreachable."
- **Level 2 (Constraint/Property):** "We need writes to succeed during a single-AZ outage with <10ms p99 latency, and we cannot scan every key across 100 TB to find diverged replicas after a node fails."
- **Level 3 (Conceptual Pivot):** "Separate steady-state routing and replication (consistent hashing with AZ-aware replica placement) from failure recovery (short-term hinted handoff + read repair for brief outages, and tree-hashed background anti-entropy for permanent divergence) and on-disk sequential writes (append-only WAL + sorted immutable files)."
- **Level 4 (Direct Rescue):** "Use consistent hashing with virtual nodes placing N = 3 replicas across 3 distinct AZs; coordinate quorum reads/writes with R + W > N and version vectors (or explicit LWW tradeoffs); recover transient outages with gossip + hinted handoff + read repair and permanent gaps with Merkle-tree anti-entropy; use an LSM engine (WAL -> MemTable -> SSTables + Bloom filters) per node."

## Optimal Clarifying Questions (Candidate Checklist)

- **CAP priority and consistency model:** Should we optimize for high availability (AP) with tunable quorums, or strict linearizability (CP)? Default assumption: AP-first with per-request tunable R and W over N = 3 replicas (`R + W > N` for read-your-writes freshness, `R = 1` for low-latency eventual reads).
- **Access patterns and payload bounds:** Are we only supporting point lookups (`get`, `put`, `delete`), or also range scans, secondary indexes, and multi-key transactions? What are the key/value size limits? Default assumption: point lookups only, keys <= 100 B, values avg ~1 KB (max 10 KB).
- **Scale and read/write ratio:** What is the total logical dataset size, replication factor, sustained/peak QPS, and read/write split? Default assumption: 100 TB logical (300 TB at N = 3), 1M ops/s sustained (70% reads / 30% writes, 3x peak bursts to 3M ops/s).
- **Latency and failure-domain SLOs:** What is the p99 latency target and what failures must we survive without downtime? Default assumption: <10ms p99 within a single 3-AZ region, surviving single-node and single-AZ outages with 99.99% availability.
- **Conflict semantics on concurrent writes:** Can concurrent writes during a partition use Last-Write-Wins, or must we preserve conflicting sibling versions via an opaque context token? Default assumption: accept an opaque version context on `put` and support returning siblings for client resolution (with configurable LWW where acceptable).

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Sustained: 1M ops/s total -> 700K reads/s (70%) and 300K writes/s (30%).
  - Peak (3x burst): 3M ops/s total -> 2.1M reads/s and 900K writes/s.
- **Storage & Fleet Sizing:**
  - Logical dataset: 100 TB at ~1 KB average item size -> ~100B logical keys.
  - Replicated data (N = 3): 300 TB raw; adding ~30% LSM compaction, SSTable index, and metadata overhead -> ~400 TB provisioned SSD capacity.
  - Fleet sizing: ~150 storage nodes (50 per AZ across 3 AZs) with 4 TB NVMe SSDs each (~2.7 TB used/node, ~20K peak ops/s per node).
- **Network Bandwidth:**
  - Client payload bandwidth: 700 MB/s avg read egress (2.1 GB/s peak) and 300 MB/s avg write ingress (900 MB/s peak) -> ~1 GB/s avg client payload (~3 GB/s peak).
  - Internal replication traffic (N = 3): 300 MB/s * 3 = 900 MB/s avg write traffic (2.7 GB/s peak); quorum reads at R = 2 add ~1.4 GB/s avg internal read traffic (4.2 GB/s peak).
- **Hot Cache & Memory Estimate:**
  - Assuming 1% hot working set: 1 TB logical hot data (~3 TB across 3 replicas -> ~20 GB/node across 150 nodes).
  - Per-node RAM budget (~64-128 GB/node): ~2.5 GB for Bloom filters (300B replicated keys * 10 bits/key = 375 GB cluster-wide / 150 nodes), ~512 MB for active/immutable MemTables, and remaining RAM for OS page cache / block cache.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core RPC / Binary Client API (gRPC or custom TCP binary protocol):**
  - `get(key, consistency_level) -> {values: [(bytes, version_context)], found}`
  - `put(key, value, version_context, consistency_level) -> {new_version_context}`
  - `delete(key, version_context, consistency_level) -> {tombstone_version_context}`
- **Storage Engine Choice & Rationale:**
  - Custom LSM-tree engine per storage node (e.g., RocksDB-style: append-only WAL + in-memory MemTable + immutable sorted SSTables + per-SSTable Bloom filters and sparse key index). Chosen over B-trees to convert 900K/s peak random writes into sequential disk appends while keeping point reads under <10ms p99 via Bloom filters and block cache.
- **Data Model & Partitioning:**
  - On-disk record: `(key, version_vector, timestamp_ms, is_tombstone, value_bytes)`.
  - Partitioning key: `hash(key)` mapped onto a consistent hash ring with ~100-200 virtual nodes (vnodes) per physical host, weighted by node hardware capacity.
  - Replica placement: Walk clockwise on the ring from `hash(key)`, selecting the first N = 3 physical nodes in **distinct Availability Zones** (skipping additional vnodes in already-selected AZs) to form the preference list.
  - Secondary indexes: None (strictly point lookups by primary key; out of scope).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Microservice Client (Smart SDK / Ring Map)
                      |
                      v (gRPC / Binary RPC)
         +-------------------------+
         | Stateless Coordinator   |  <-- Gossip Mesh (Cluster Membership & Ring)
         | (or Smart Storage Node) |
         +-------------------------+
            /         |         \
      (AZ-1)       (AZ-2)       (AZ-3)
        v            v            v
  +-----------+ +-----------+ +-----------+
  | Storage A | | Storage B | | Storage C |  <-- Background Merkle-Tree Anti-Entropy
  | WAL -> MT | | WAL -> MT | | WAL -> MT |      & Hinted Handoff Replay
  | -> SSTs   | | -> SSTs   | | -> SSTs   |
  +-----------+ +-----------+ +-----------+
```

- **Write Path (`put(key, value, context)`):**
  1. Client routes to a coordinator (any stateless router or storage node holding the gossip-synced ring map).
  2. Coordinator hashes `key`, resolves the N = 3 AZ-distinct preference-list replicas, increments the coordinator's entry in the version vector (derived from `context`), and sends parallel write RPCs to all N replicas.
  3. Each replica appends to its local WAL (fsynced per durability policy), inserts into its in-memory MemTable, and replies `ACK`.
  4. Once `W` replicas ACK (e.g., W = 2), coordinator returns success + new `version_context` to the client. If a primary replica is temporarily down, coordinator writes to the next healthy node on the ring with a hint header (sloppy quorum) so availability stays intact.
- **Read Path (`get(key)`):**
  1. Coordinator resolves the N = 3 preference-list replicas and fans out parallel read RPCs to at least `R` replicas (or all N with digest reads on secondary replicas to save bandwidth).
  2. Each storage node checks MemTable -> block cache -> SSTable Bloom filters (skipping SSTables that definitely do not contain `key`) -> sparse index -> SSTable block read.
  3. Coordinator waits for `R` responses, compares version vectors, returns the newest causally dominating value (or all concurrent siblings if conflicting), and asynchronously issues **read repair** writes to any replica that returned a stale version.
- **Delete Path (`delete(key)`):**
  1. Writes a tombstone marker with an incremented version vector through the normal quorum write path. Compaction drops tombstones only after a configurable grace period (e.g., 7-10 days) exceeding maximum node outage recovery time so deleted keys never resurrect.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Consistent Hashing, AZ Awareness & Rebalancing:** Using virtual nodes smooths key distribution and supports heterogeneous hardware (beefier nodes get more vnodes). Skipping duplicate AZs while walking the ring guarantees every key survives an entire AZ outage. Adding a node only streams affected vnode key ranges from immediate neighbors (~1/N of data instead of reshuffling all 100 TB).
- **Core Bottleneck 2 - Tunable Quorums, Conflicts & Anti-Entropy:** Under strict quorum (`R + W > N`), read and write sets overlap, but temporary sloppy quorums or network partitions can still create divergent versions. Version vectors (or dotted version vectors) detect true concurrency without relying on skewed physical clocks (unlike LWW, which can silently drop newer writes under 500ms NTP drift). Transient outages (minutes) heal via **gossip failure detection + hinted handoff + read repair**; permanent disk loss (hours, after hints expire) heals via **Merkle-tree anti-entropy** comparing hash trees per vnode range so only differing keys transfer over the network.
- **Core Bottleneck 3 - LSM Write/Read p99:** Append-only WAL + MemTable gives microsecond sequential writes; leveled compaction bounds space and read amplification; per-SSTable Bloom filters eliminate unnecessary disk reads for non-existent keys (cutting p99 read latency on misses to near-zero disk IOPS).
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design full Paxos/Raft consensus state machines per partition (unless pivoting explicitly to a CP store), distributed multi-key 2PC transactions, cross-region CRDT/active-active conflict resolution, custom gossip SWIM protocol bit layouts, or production compaction-throttling schedulers.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Designs AZ-aware consistent hashing with vnodes and accurately quantifies how N, R, and W trade latency, availability, and staleness (explicitly calling out why sloppy quorums relax `R + W > N`).
  - Cleanly separates transient failure recovery (gossip + hinted handoff + read repair) from permanent failure recovery (Merkle trees) and remembers tombstones for deletes.
  - Traces the on-node LSM storage engine path (WAL -> MemTable -> SSTables + Bloom filters) and explains why Bloom filters protect p99 read latency.
  - Calls out the concrete failure mode of physical timestamps / LWW (clock skew causing silent data loss) vs. version vectors.
- **Lean No Hire Signals:**
  - Uses `hash(key) % num_nodes` without noticing full-cluster reshuffling on resize, or ignores AZ placement when picking N replicas on a ring.
  - Claims `R + W > N` gives strict linearizability in all cases, or fails to explain how a permanently downed node catches up after hints expire.
  - Treats storage nodes as black-box SQL databases without addressing how each node sustains thousands of random writes/s under <10ms p99.
  - Forgets delete propagation (allowing zombie keys to reappear when a partitioned node recovers).
