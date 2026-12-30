# 31 - Distributed Lock and Configuration Service - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Strongly consistent key-value coordination API (`put`, `get`, `delete`, conditional compare-and-swap), lease-based distributed locks and leader election, monotonic revision history, and live config watch notifications for key prefixes.
- **Out of scope:** Storing large application blobs or bulk analytics data, cross-continent multi-region active-active writes, fine-grained RBAC/TLS certificate management, and full consensus proof derivations.

## Opening Prompt (Given Upfront)

Design a distributed lock and configuration service that internal backend services can use for leader election, cluster metadata storage, and live configuration updates.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Core operations: hierarchical or prefix-keyed `put`, `get`, `delete`, atomic compare-and-swap (CAS / conditional transactions), lease creation with heartbeat keep-alive and automatic TTL expiration, and `watch` on a key or prefix starting from a given version/revision.
  - Leases bind to one or more keys; when a lease expires without renewal, all attached keys are automatically deleted so dead lock holders or crashed leaders release ownership cleanly.
  - Leader election and distributed locking are built on top of atomic conditional writes plus leases; clients must be able to detect stale lock holders (e.g., via a monotonically increasing token/revision issued on lock acquisition).
  - Watch clients must receive ordered change notifications without missing updates between an initial read and watch start, and must receive a clear error if their requested historical revision has already been compacted.
  - Only small coordination metadata and configuration records belong in this store; bulk data storage is out of scope.
- **Scale, Traffic & Payload Numbers**
  - Target throughput: 10,000 strongly consistent operations/sec average (~8,000 reads/sec, ~2,000 writes/sec), with bursts up to 25,000 ops/sec (~20,000 reads/sec, ~5,000 writes/sec) during cluster-wide failovers or deploys.
  - Leases: up to ~50,000 active leases with typical TTLs of 10-30 seconds and keep-alive heartbeats every 3-10 seconds (~10,000 lightweight lease renewals/sec).
  - Concurrent watch clients: 20,000 to 50,000 long-lived watch streams across the fleet (hot shared config keys can be watched by all 50,000 clients simultaneously).
  - Dataset size: up to 1 million active keys, average key ~100 bytes, average value ~2 KB (typical range 1-4 KB, hard max 1 MB per value), total active logical dataset ~2-5 GB (fits in RAM on a single cluster, with disk persistence).
  - Revision history retention before compaction: 15 minutes (configurable 5-15 minute window) to support lagging watch reconnects.
- **Non-Functional SLOs & Consistency**
  - Strong consistency (linearizable reads and writes) is the default for all lock, leader election, and CAS operations; clients may optionally request stale reads for non-critical config reads if they accept slightly outdated values.
  - Availability target: 99.99% within a region; must tolerate 1 or 2 node/AZ failures without losing acknowledged writes or permitting split-brain (two simultaneous leaders). If majority quorum is lost, the cluster must reject writes and linearizable reads with a retryable error rather than accepting divergent state.
  - Latency targets: linearizable read p99 < 10 ms, strongly consistent write p99 < 25 ms intra-region, watch notification delivery p99 < 100 ms after commit.
  - Durability: zero loss of acknowledged writes across node crashes or single-AZ outages (RPO = 0).
- **Geography, Clients & Out-of-Scope Components**
  - Single-region deployment spanning 3 or 5 availability zones (AZs) inside one cloud region; multi-region federation is out of scope for the baseline design.
  - Callers are trusted internal microservices and orchestrator agents inside a private VPC; multi-tenant public internet access, user authentication/RBAC, and admin web UI are out of scope.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Consensus protocol (Raft vs. Paxos vs. Zab):** If asked which consensus algorithm to use, reflect back: "What tradeoffs do you see in leader-based log replication, understandability, and failover behavior, and which would you pick here?"
- **Read path optimization (leader-only log round-trip vs. ReadIndex / leader leases vs. follower reads):** Do not prescribe how linearizable reads are served; ask how their choice avoids stale reads during a network partition while meeting 8K+ reads/sec.
- **Watch fan-out transport (server-push streaming over HTTP/2 or gRPC vs. long-polling vs. proxy fan-out tier):** Ask how their choice handles 50,000 concurrent watchers and bursts of config changes without overloading the consensus leader.
- **On-disk storage engine (copy-on-write B+ tree vs. LSM tree vs. in-memory snapshots + WAL):** Ask how MVCC revision lookups, range prefix scans, and periodic compaction behave on their chosen storage engine.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Split-brain and GC-pause fencing (Key Challenge: fencing tokens & preventing split-brain):**
  - Probe: "Client A acquires a lock with a 10-second lease, then freezes for 15 seconds in a stop-the-world GC pause. The lease expires, Client B acquires the lock and writes to a downstream storage server, and then Client A wakes up and sends its delayed write. How do you prevent Client A from corrupting state?"
  - Signal: Distinguishes lock expiration from storage-side safety; introduces monotonically increasing fencing tokens validated by the downstream resource rather than relying solely on client-side lease checks.
- **Network partition and quorum failure (Key Challenge: consensus quorums & split-brain):**
  - Probe: "In a 5-node cluster across 3 AZs, a network partition isolates the current leader and 1 follower from the other 3 nodes. Walk through what happens to in-flight writes, leader-lease reads, and leader election on both sides of the partition."
  - Signal: Explains majority quorum (`floor(N/2) + 1`), why the minority side cannot commit writes, why clock-skewed leader leases can risk stale reads if not bounded, and how higher term numbers depose the old leader on heal.
- **Watch storm and history compaction (Key Challenge: watch stream compaction):**
  - Probe: "A deploy script updates a shared routing config key watched by 40,000 service instances, and 2,000 slow clients fall 20 minutes behind while compaction runs. What breaks first, and how do you protect the core consensus cluster?"
  - Signal: Decouples watch fan-out (read-only watch proxies or learner/follower relays), bounds per-watcher send buffers, drops/forces re-sync on compacted revisions with a fresh full read + watch from current revision, and avoids blocking commits on slow watchers.
- **Lease renewal storm during failover (Wrench):**
  - Probe: "Suppose 30,000 clients hold short 5-second leases and the leader node crashes. Election takes 1-2 seconds. How do you avoid cascading mass lease expirations and a thundering herd of re-elections?"
  - Signal: Discusses lease TTL vs. election timeout budgeting, resetting lease timers cleanly on leader takeover, batching/aggregating leases per client session, and jittered client keep-alives.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if two clients call `acquire_lock` at the exact same moment while the current leader loses network connectivity to the rest of the cluster."
- **Level 2 (Constraint/Property):** "A single node cannot survive an AZ outage, and asynchronous primary-backup replication can acknowledge a write that disappears on failover. What replication property prevents two nodes from believing they are both the leader?"
- **Level 3 (Conceptual Pivot):** "Separate the problem into three layers: a small quorum-replicated state machine for linearizable writes and revisions, a lease manager tied to revision/fencing tokens, and an async fan-out path for watch streams that does not stall consensus commits."
- **Level 4 (Direct Rescue):** "Use a 3- or 5-node Raft-style consensus group storing a versioned MVCC key-value log. Tie locks to TTL leases that issue the commit revision as a fencing token checked by downstream resources, and offload 50K watch streams through read-only watch proxies or followers with revision-based reconnection after compaction."

## Optimal Clarifying Questions (Candidate Checklist)

- **Scope & value size:** "Are we storing small coordination metadata and config records (a few KB per key), or arbitrary large blobs?" (Default to propose: small keys up to 1 MB max, ~2 KB average; bulk storage out of scope.)
- **Consistency & failure mode:** "Do locks, leader election, and CAS require strict linearizability with zero split-brain even during an AZ partition, and should we reject writes on minority partitions?" (Default to propose: linearizable by default, CP over AP on quorum loss, optional explicit stale reads for non-critical config.)
- **Scale & watch fan-out:** "What are the read/write QPS, dataset size, and maximum concurrent watch clients on a single hot config key?" (Default to propose: ~10K ops/sec avg / 25K peak, ~1M keys fitting in RAM, up to 50K concurrent watchers.)
- **Lease expiration & stale lock holders:** "When a lock holder hangs or crashes, how quickly must its lock expire, and do downstream resources support monotonic fencing tokens?" (Default to propose: 10-30s TTL leases with keep-alive heartbeats and monotonic commit revisions exposed as fencing tokens.)
- **Deployment topology:** "Is this deployed inside a single cloud region across multiple AZs, or do we need active-active multi-region writes?" (Default to propose: single region across 3-5 AZs; multi-region federation out of scope.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read & Write QPS:**
  - Average: 10,000 ops/sec = 8,000 reads/sec + 2,000 writes/sec.
  - Peak burst: 25,000 ops/sec = 20,000 reads/sec + 5,000 writes/sec.
  - Lease keep-alives: 50,000 active leases renewed every 5s = ~10,000 lightweight lease heartbeats/sec (handled as lease-timer resets without creating new KV revisions on every tick).
- **Storage & Memory Working Set (per replica):**
  - Live dataset: 1M keys * (~100 B key + ~2 KB avg value + ~200 B MVCC metadata) ~= 2.3 GB raw (up to ~4.3 GB at 4 KB avg value).
  - 15-minute MVCC revision history (before compaction): 2,000 writes/sec * 900s = 1.8M revisions * ~2.5 KB ~= 4.5 GB avg (at 5,000 writes/sec peak sustained for 15 min -> 4.5M revisions ~= 11.25 GB).
  - Total working set per node (live + 15-min history + B-tree/index overhead ~1.5x): ~10-24 GB -> fits completely in RAM on each node (32-64 GB RAM + NVMe SSD for WAL and snapshots).
- **Network & Disk Bandwidth:**
  - WAL write throughput: 2,000 writes/sec * 2.5 KB = 5 MB/sec avg; 5,000 writes/sec * 2.5 KB = 12.5 MB/sec peak (latency-bound by fsync + quorum RTT, not disk throughput).
  - Direct read egress: 8,000 reads/sec * 2 KB = 16 MB/sec avg; 20,000 reads/sec * 2 KB = 40 MB/sec peak.
  - Watch storm egress (critical bottleneck): 1 config update of 4 KB watched by 50,000 clients = 200 MB burst; 10 such hot-key updates/sec = 2 GB/sec egress -> proves mathematically why watch fan-out must be offloaded from the consensus leader.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core RPC API (gRPC / HTTP/2 streaming):**
  - `Get(key_or_prefix, min_revision?, serializable_stale?) -> (entries[], current_revision)`
  - `Put(key, value, lease_id?) -> (revision)`
  - `Delete(key_or_prefix) -> (deleted_count, revision)`
  - `Txn(compare[], success_ops[], failure_ops[]) -> (succeeded, responses[], revision)` (atomic CAS: e.g., `compare(create_revision == 0) then Put(key, owner, lease_id)` for lock acquisition)
  - `LeaseGrant(ttl_sec) -> (lease_id, ttl)`, `LeaseKeepAlive(stream lease_id)`, `LeaseRevoke(lease_id)`
  - `Watch(key_or_prefix, start_revision) -> stream(Event{type, kv, revision} | CompactedError{compact_rev})`
- **Storage Engine & Data Model:**
  - Single 5-node Raft consensus group (tolerates 2 node/AZ failures; 3-node group tolerates 1) backed by a local embedded MVCC key-value store (copy-on-write B+ tree like BoltDB or LSM like RocksDB) + append-only Raft WAL on NVMe.
  - **Primary MVCC Store:** keyed by `(main_revision, sub_revision)` -> `{key, value, create_revision, mod_revision, version, lease_id}` so every committed write appends a new immutable revision without mutating past versions.
  - **In-Memory B-Tree Key Index:** maps `user_key -> [list of revision generations]` for fast O(log N) latest lookups, prefix range scans, and historical revision reads.
  - **Lease Table (replicated via Raft):** `lease_id -> {ttl, expire_at, attached_keys[]}`.
  - **Sharding:** intentionally NOT horizontally sharded in the baseline design. At 2-8 GB and 2K-5K writes/sec, one Raft group easily handles the load and preserves global monotonic revisions and cross-key atomic CAS (`Txn`) without distributed 2PC overhead.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Internal Services (Locks / Leader Election / Config Writers)
       |  gRPC (Put / Get / Txn / Lease)
       v
  +--------------------------+       Watch Streams (50K gRPC streams)
  |  5-Node Raft Cluster     |<---------------------------------------+
  |  (Across 3-5 AZs)        |                                        |
  |  +--------------------+  |   Single Upstream Watch Stream         |
  |  | Raft Leader        |  |   per Prefix / Keyspace                |
  |  | - Lease Manager    |==+===================================+    |
  |  | - MVCC Engine +WAL |  |                                   |    |
  |  +---------+----------+  |                                   v    |
  |    Raft    | AppendEntries                        +--------------------+
  |    Quorum  v (3/5 ack)                            | Watch Proxy Tier   |
  |  +---------+----------+                           | (Stateless / Coalesce)
  |  | 4 Raft Followers   |                           | Fan-out to 50K     |
  |  | (MVCC + Snapshots) |                           | Service Watchers   |
  |  +--------------------+                           +--------------------+
  +--------------------------+
```

- **Write / Lock Acquisition Path:**
  1. Client creates a lease (`LeaseGrant(15s)`) and starts a bidirectional keep-alive stream.
  2. Client sends `Txn(if key.create_revision == 0 -> Put("/locks/job-1", client_id, lease_id))` to the Raft leader (followers forward writes to the leader).
  3. Leader appends the command to its local WAL, replicates via `AppendEntries` to followers, and waits for majority quorum (3 of 5 nodes) to persist.
  4. Once committed, the leader assigns the next global `revision`, applies the mutation to the MVCC store + in-memory B-tree index, notifies the watch hub, and returns `succeeded=true, revision=R` to the client.
  5. The client passes `R` as its monotonic fencing token on every call to downstream storage/resources, which reject any request carrying a token `< max_seen_token`.
- **Linearizable Read Path:**
  1. Client sends `Get(key)` to the leader (or any node, which asks the leader for the current committed index).
  2. Leader performs a `ReadIndex` round (lightweight heartbeat quorum confirmation, or bounded leader lease) to prove it has not been deposed by a partition, waits until its local state machine has applied up to `commit_index`, reads from the in-memory B-tree + MVCC store, and returns `(value, revision)`.
  3. For explicit stale reads (`serializable=true`), any follower serves directly from its local MVCC store with zero quorum round-trip.
- **Watch Path:**
  1. Client runs `Get(prefix)` receiving `(snapshot, rev=R)`, then opens `Watch(prefix, start_revision=R+1)` through the Watch Proxy tier.
  2. Proxies coalesce identical prefix watches into one upstream watch stream to the cluster (or read-only learners/followers), replaying any events between `R+1` and head from MVCC history so no update is missed between initial read and watch start.
  3. If `R+1 < compacted_revision`, the cluster returns `CompactedError`, prompting the client to re-run `Get(prefix)` and re-establish the watch.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Fencing Tokens & Preventing Split-Brain:** Leases expire on wall-clock timers, so a GC-paused lock holder can wake up after its lease expired and send stale writes. The service solves this by exposing the strictly monotonic Raft commit `revision` (or `create_revision`) as a fencing token; downstream storage systems store `last_seen_token` per resource and reject stale writes (`token < last_seen_token`). Inside the cluster, majority quorum (`floor(N/2)+1`) guarantees at most one leader can commit per term.
- **Core Bottleneck 2 - Linearizable Reads at 20K QPS Without Writing to the Log:** Appending reads to the Raft log wastes disk fsyncs. `ReadIndex` batches concurrent read requests into a single lightweight quorum heartbeat check (confirming leadership without touching disk) and reads directly from memory, easily hitting 20K+ reads/sec under 10 ms p99. Leader leases avoid even the heartbeat RTT but require bounded clock drift (`election_timeout > max_clock_skew`); calling out that clock-skew risk is a strong signal.
- **Core Bottleneck 3 - Watch Storms, Compaction & Lease Renewal Storms:** Offloading 50K watch streams to stateless Watch Proxies (which coalesce duplicate key/prefix watches) keeps the Raft leader's CPU and NIC free for consensus. Bounded per-client send queues drop/disconnect slow consumers instead of stalling commits, and background MVCC compaction reclaims revisions older than 15 minutes. On leader failover, the new leader resets lease countdown timers from its takeover time (and clients batch keys onto a single session lease with jittered heartbeats) to prevent mass false expirations.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Multi-Raft dynamic range sharding across hundreds of consensus groups (unnecessary for a 2-8 GB coordination dataset and breaks simple single-group atomic CAS).
  - Full formal Raft safety proofs, log-matching induction, or joint-consensus membership-change state machines (mentioning quorum + term fencing is enough).
  - Custom kernel bypass networking, cross-continent active-active consensus, or fine-grained RBAC/mTLS certificate-rotation control planes.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Recognizes why a single small Raft/Paxos quorum group (3 or 5 nodes) is right-sized for 2-8 GB and explicitly explains majority quorum (`N/2 + 1`) + why minority partitions must fail closed.
  - Clearly explains the GC-pause stale lock holder problem and introduces monotonic fencing tokens verified by the downstream resource.
  - Solves the gapless watch handoff (`Get` returning revision `R` -> `Watch` from `R+1`, plus `CompactedError` recovery) and decouples 50K watch fan-out from the consensus leader via proxies or followers.
  - Distinguishes linearizable reads (`ReadIndex` / leader leases) from stale follower reads and bounds MVCC memory via periodic revision compaction.
- **Lean No Hire signals:**
  - Proposes an asynchronous primary-backup database or uncoordinated Redis `SETNX` locks without addressing failover data loss, split-brain, or GC-pause fencing.
  - Shards the coordination store horizontally by key hash by default without realizing it breaks multi-key atomic CAS and isn't needed for 2-8 GB.
  - Terminates all 50,000 watch connections directly on the single Raft leader or blocks Raft commits waiting for slow watch clients.
  - Ignores revision compaction or drops updates occurring between initial `Get` and `Watch` subscription.
