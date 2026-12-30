# 32 - Multi-Region SQL Database - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Horizontal sharding of relational tables, multi-region replication that survives a full-region outage, single-shard and cross-shard ACID transactions, timestamp/clock ordering for external consistency, and low-latency regional read paths.
- **Out of scope:** SQL parser and cost-based query optimizer internals, complex multi-way OLAP analytics/joins across petabytes, stored procedures/triggers, and user authentication/RBAC.

## Opening Prompt (Given Upfront)

Design a globally distributed relational database that scales horizontally across multiple geographic regions while supporting ACID transactions and surviving a full-region outage.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Core SQL subset: point lookups, primary-key range scans, secondary index lookups, inserts/updates/deletes, and multi-row/multi-table ACID transactions (including transactions spanning multiple shards).
  - Active-active multi-region writes: applications in any region can issue both reads and writes against the same logical tables without manual sharding in application code.
  - Tables have defined primary keys and secondary indexes; schema changes happen infrequently and are out of scope for deep-dive locking mechanics unless asked.
  - Must support strong transactional reads by default, plus an optional explicit stale/historical read mode for applications that prioritize local latency over seeing the latest global write.
- **Scale, Traffic & Payload Numbers**
  - Cluster footprint: multi-region active-active deployment across 3 to 5 geographic regions (e.g., US-West, US-Central, US-East, EU, APAC).
  - Data volume: ~50 TB logical user data across the cluster (tens of TB scale), partitioned into range shards holding millions of rows each (e.g., ~1M-5M rows or ~64 MB - 512 MB per shard chunk for fast splitting and rebalancing).
  - Throughput: ~150,000 TPS average (~120,000 read TPS, ~30,000 write TPS) and up to 200,000 TPS peak (~160,000 read TPS, ~40,000 write TPS) aggregate across regions; roughly 15-20% of write transactions span more than one shard.
  - Payload size & history: average row ~1 KB, average transaction touches ~5 rows (range 1-10 rows); retain 1-24 hours of historical row versions for optional stale reads and consistent backups.
- **Non-Functional SLOs & Consistency**
  - Consistency: strong ACID isolation (serializable / externally consistent transactions: if transaction T1 commits before T2 starts in real time, T2 must see T1's writes). Conflicting concurrent transactions must abort cleanly with a retryable serialization error; a region isolated from majority quorum must reject writes and strong reads rather than serving divergent state.
  - Regional survival: must survive the sudden loss of an entire region with zero committed data loss (RPO = 0) and automatic failover in under 30 seconds (RTO < 30s).
  - Latency targets: local-region strong read p99 < 15 ms (when the shard's authoritative replica is local), optional bounded-staleness local read p99 < 10 ms, multi-region write commit p99 < 150-250 ms (bounded by inter-region network RTT).
  - Availability target: 99.999% read/write availability across surviving regions.
- **Geography, Clients & Out-of-Scope Components**
  - Clients are global backend services deployed in the same regions as database nodes; cross-region RTT is ~40-70 ms intra-continent and ~100-150 ms inter-continental.
  - Out of scope: SQL parsing, query planner cost models, backup/restore to cold storage, and client driver connection pooling.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Sharding strategy (sorted range partitioning vs. hash partitioning):** If asked how to split tables, reflect back: "What tradeoffs do you see for range scans, hot sequential primary keys, and dynamic shard splitting, and which fits a general SQL database better?"
- **Distributed timestamping / clock sync (bounded-uncertainty hardware clocks like TrueTime vs. software Hybrid Logical Clocks / HLC):** Do not pick a clock design; ask how each achieves or approximates external consistency and what happens under clock skew.
- **Cross-shard transaction protocol (two-phase commit over replicated shard leaders vs. single-coordinator lock manager vs. optimistic concurrency with MVCC intents):** Ask how their protocol handles coordinator crashes mid-commit without blocking indefinitely.
- **Read-local optimization (pinning shard leaseholders per geo-partition vs. bounded-staleness follower reads vs. read-only non-voting regional replicas):** Ask what consistency tradeoffs each option makes for users in distant regions.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Full-region outage during cross-shard commit (Key Challenge: range partitioning + Raft groups & 2PC across shards):**
  - Probe: "A transaction updates a user balance on Shard A and inserts a ledger row on Shard B. Right after Shard A and Shard B vote `prepare`, the entire region hosting the transaction coordinator goes dark. What happens to locks on Shard A and Shard B, and how does the cluster recover?"
  - Signal: Explains why the coordinator itself must be a consensus-replicated shard/group (so a new leader finishes committing or aborting the prepared state) rather than a single stateless node, preventing indefinite blocking.
- **Clock skew and external consistency anomaly (Key Challenge: TrueTime vs. HLC):**
  - Probe: "Client 1 in US-East commits a write at real time `t = 100ms`, then calls Client 2 in EU over RPC at `t = 105ms`, and Client 2 immediately runs a read. If EU's local clock is 50ms behind US-East's clock, how do you prevent Client 2 from reading a snapshot that misses Client 1's write?"
  - Signal: Explains commit-wait with bounded clock uncertainty (wait out `2 * epsilon` before acknowledging commit) vs. HLC read-restart / uncertainty-window retries when encountering a timestamp within max clock offset.
- **Hot range split on monotonically increasing keys (Key Challenge: range partitioning):**
  - Probe: "An application creates a table with an auto-incrementing integer primary key or `created_at` timestamp and sends 40,000 inserts/sec. All writes hit the rightmost shard and saturate one leader. How does your database detect and mitigate this?"
  - Signal: Explains range splitting vs. why splitting alone still leaves the new tail range hot, recommends UUID/hash-prefixed keys or hash-sharded indexes, and discusses load-based leaseholder rebalancing.
- **Read latency for globally dispersed users (Key Challenge: read-local latency):**
  - Probe: "An EU user loads their profile, which lives in a shard whose voting replicas are in US-East, US-Central, and EU with the leader in US-East. Every strong read takes 120ms across the Atlantic. How can you get EU reads under 15ms without breaking correctness?"
  - Signal: Compares geo-partitioning/row-level locality pinning (placing EU user rows with EU leaseholders) against follower reads using closed timestamps / bounded staleness (e.g., `AS OF SYSTEM TIME - 5s`).

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens to a single transaction that modifies two rows living on different shards if the network drops between the two writes."
- **Level 2 (Constraint/Property):** "Surviving a full-region outage with zero data loss means every write must be durable in at least two regions before acknowledging, and every shard must replicate independently without a single global bottleneck."
- **Level 3 (Conceptual Pivot):** "Combine two mechanisms: replicate each key-range shard with its own consensus group across at least 3 regions, and layer a distributed atomic commit protocol with MVCC timestamps on top of those replicated groups for multi-shard transactions."
- **Level 4 (Direct Rescue):** "Partition tables into sorted key-range shards (~64-512 MB), replicate each range via a multi-region Raft group (3 or 5 replicas across regions), run 2PC across participating Raft groups using a replicated transaction record, and order MVCC versions with either commit-wait bounded clocks (TrueTime) or HLC with uncertainty-window read restarts; use geo-partitioned leaseholders or closed-timestamp follower reads for low-latency local reads."

## Optimal Clarifying Questions (Candidate Checklist)

- **Consistency & isolation level:** "Do we need strict serializability / external consistency across regions, or is snapshot isolation enough, and can callers opt into bounded-staleness local reads?" (Default to propose: strict serializability by default, plus explicit `AS OF SYSTEM TIME` stale local reads.)
- **Failure & durability domain:** "Must the database survive a full-region outage with RPO = 0 and automatic failover, and across how many regions are we deployed?" (Default to propose: 3-5 regions, survive 1 full-region loss with RPO = 0 and RTO < 30s.)
- **Workload & cross-shard mix:** "What are the total data size, read/write TPS, and percentage of write transactions spanning multiple shards?" (Default to propose: ~50 TB logical data, ~150K-200K TPS at 80/20 read/write, ~15-20% cross-shard writes.)
- **Query patterns & latency expectations:** "Do we need primary-key range scans and secondary indexes, and what write commit latency is acceptable across regions?" (Default to propose: point lookups, range scans, secondary indexes; < 15 ms local strong reads, ~150-250 ms cross-region write commit bounded by inter-region RTT.)
- **Scope boundary:** "Should we focus on distributed storage, replication, consensus, and cross-shard ACID transactions while treating SQL parsing and query optimization as out of scope?" (Default to propose: yes, focus on the distributed transactional KV + replication layer.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Transaction & Row QPS:**
  - Average: 150,000 TPS = 120,000 read TPS + 30,000 write TPS.
  - Peak: 200,000 TPS = 160,000 read TPS + 40,000 write TPS.
  - Cross-shard write transactions (~20% of writes): 6,000 avg / 8,000 peak distributed 2PC transactions/sec.
  - Row operations (avg 5 rows/tx): 600K row reads/sec avg (800K peak); 150K row writes/sec avg (200K peak).
- **Storage & Shard Count:**
  - Logical user rows: 50 TB / 1 KB per row = 50 billion rows.
  - With secondary indexes (~1.5x logical size): 75 TB logical data.
  - Multi-region replication (3x minimum across 3 regions to survive 1 full-region outage with RPO = 0): 75 TB * 3 = 225 TB raw replicated storage (~280 TB including ~25% MVCC history/WAL/compaction overhead; ~470 TB if 5x across 5 regions).
  - Range shard count (at ~256 MB avg per range): 75 TB / 256 MB ~= 300,000 ranges (at 512 MB -> ~150,000 ranges).
  - Range routing metadata: 300,000 ranges * ~500 B descriptor ~= 150 MB -> fits effortlessly in RAM on every SQL gateway node.
- **Network Bandwidth:**
  - Logical write ingress: 30,000 write TPS * 5 KB = 150 MB/sec avg; 40,000 * 5 KB = 200 MB/sec peak.
  - Cross-region Raft replication egress (leader -> 2 remote followers): 2 * 150 MB/sec = 300 MB/sec avg; 400 MB/sec peak cluster-wide.
  - Read egress: 120,000 read TPS * 5 KB = 600 MB/sec avg; 160,000 * 5 KB = 800 MB/sec peak.
- **Cache / Memory Sizing:**
  - At ~2.5 TB raw storage per node across ~120 storage nodes (40 nodes/region across 3 regions), keeping a hot 5-10% working set (2.5-5 TB) in block/row cache requires ~25-50 GB RAM per node plus 150 MB for the range routing cache.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Interfaces:**
  - External SQL wire protocol (`BEGIN`, `SELECT ... [AS OF SYSTEM TIME ...]`, `INSERT/UPDATE/DELETE`, `COMMIT`, `ROLLBACK`) terminated at any stateless regional SQL Gateway node.
  - Internal Distributed Transactional KV RPCs between SQL Gateways and Storage Nodes: `BatchGet(keys, read_ts)`, `WriteIntent(key, value, txn_id, write_ts)`, `ResolveIntent(key, txn_id, status, commit_ts)`, `UpdateTxnRecord(txn_id, status, commit_ts)`.
- **Key Encoding & Storage Engine:**
  - Relational rows and secondary indexes are mapped onto one globally sorted byte-ordered MVCC keyspace backed by local LSM trees (RocksDB/Pebble) on each node:
    - Primary row key: `/<table_id>/<index_id=0>/<primary_key_cols>/<mvcc_timestamp> -> row_value`
    - Secondary index key: `/<table_id>/<index_id>/<indexed_cols>/<primary_key_cols>/<mvcc_timestamp> -> empty_or_covering_cols`
  - **Sharding Strategy:** Sorted key-range partitioning (contiguous 64-512 MB ranges, split automatically on size or write-QPS threshold, merged when small). Supports efficient primary-key range scans; hot sequential keys are mitigated via UUID/hash-prefixed primary keys or hash-sharded indexes.
  - **Replication Unit (Multi-Raft):** Each key-range shard is its own independent 3- or 5-replica Raft consensus group whose voting replicas are placed in distinct geographic regions. One replica per range holds a time-bounded **lease** (typically co-located with the Raft leader) to serve linearizable reads without a Raft round-trip.
  - **Transaction Record Table:** Each multi-shard transaction writes one authoritative `TxnRecord(txn_id -> {status: PENDING|COMMITTED|ABORTED, commit_ts, intent_keys[]})` stored on the Raft group of the transaction's first written key.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Client (US-East)                                   Client (EU)
       | SQL                                              | SQL
       v                                                  v
  +------------------+                               +------------------+
  | SQL Gateway      | (Stateless, caches            | SQL Gateway      |
  | (Txn Coordinator)|  150 MB Range Directory)      | (Txn Coordinator)|
  +--------+---------+                               +--------+---------+
           |                                                  |
           | 1. Route by key range (2PC / MVCC intents)       | Local leaseholder read
           v                                                  | or follower read (AS OF)
  +-----------------------------------------------------------+-------------------+
  | Multi-Region Storage Tier (Multi-Raft: ~300K sorted 256 MB Range Groups)      |
  |                                                                               |
  |  Range R1 [A..M] (Leaseholder: US-East)     Range R2 [N..Z] (Leaseholder: EU) |
  |  +-----------+   Raft    +-----------+      +-----------+   Raft  +---------+ |
  |  | US-East L |==========>| US-Cent F |      | EU (L)    |========>| US-E F  | |
  |  +-----+-----+  (Quorum) +-----------+      +-----+-----+ (Quorum)+---------+ |
  |        |===============> | EU (F)    |            |==============>| APAC F  | |
  |                          +-----------+                            +---------+ |
  +-------------------------------------------------------------------------------+
```

- **Multi-Shard Write Path (2PC over Multi-Raft + Parallel Commits):**
  1. SQL Gateway receives `BEGIN ... UPDATE rowA (Range R1); INSERT rowB (Range R2); COMMIT`. It assigns a `txn_id` and picks a candidate timestamp `write_ts` (from TrueTime or local HLC).
  2. Coordinator writes **provisional MVCC write intents** (locked versions tagged with `txn_id`) in parallel to Range R1 and Range R2; each range replicates its intent via its own multi-region Raft group (1 cross-region RTT to nearest majority region).
  3. If any intent hits a conflicting lock or newer committed version (`mvcc_ts > read_ts`), the coordinator aborts or pushes/restarts the transaction cleanly.
  4. Once all participant Raft groups acknowledge intent durability (serving as 2PC `prepare`), the coordinator flips the replicated `TxnRecord` to `COMMITTED` via Raft (1 atomic durability point). For TrueTime, it performs a short commit-wait (`2 * epsilon`, ~5-7 ms) before replying `COMMIT OK` to guarantee external consistency; for HLC, it records `commit_ts` and relies on readers checking the uncertainty window.
  5. Asynchronously after replying to the client, the coordinator resolves (cleans up) the intents on R1 and R2 into ordinary committed MVCC values.
- **Read Path (Local Strong Read vs. Bounded-Staleness Follower Read):**
  1. **Strong read:** Gateway routes to the range's **leaseholder** replica. If the leaseholder is in the local region, it reads directly from its local RocksDB MVCC state at `read_ts` with zero cross-region RTT (< 15 ms p99). If it encounters a `PENDING` write intent, it checks the `TxnRecord` to decide whether to wait or ignore.
  2. **Bounded-staleness read (`AS OF SYSTEM TIME - 5s`):** Any regional follower periodically receives a **closed timestamp** from the leaseholder promising no future writes will commit at `ts <= closed_ts`, allowing local followers in distant regions to serve consistent historical reads in < 10 ms.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Non-Blocking Cross-Shard 2PC Under Region Failure:** Classic 2PC blocks forever if a single coordinator node crashes after `prepare`. Placing the `TxnRecord` inside a multi-region Raft group makes the commit decision itself fault-tolerant: if the coordinator's entire region goes dark, any reader encountering a `PENDING` intent inspects the surviving Raft group holding `TxnRecord` to learn whether the transaction committed or timed out/aborted, and cleans up the intent.
- **Core Bottleneck 2 - External Consistency Under Clock Skew (TrueTime vs. HLC):**
  - *Hardware bounded clocks (Spanner TrueTime):* GPS + atomic clocks bound uncertainty to `epsilon` (~1-7 ms). Waiting out `2 * epsilon` before acknowledging commit guarantees `T2.start_ts > T1.commit_ts` in real time across regions without reader restarts.
  - *Commodity software clocks (CockroachDB HLC):* Combine physical wall time + logical counter, bounded by max NTP skew (e.g., 250-500 ms). If a reader encounters a committed write inside its uncertainty interval `[read_ts, read_ts + max_offset]`, it bumps `read_ts` and restarts the read so causal order is never violated.
- **Core Bottleneck 3 - Geo-Partitioning & Eliminating Hot Sequential Tail Shards:** To keep strong reads under 15 ms globally, geo-partition user tables by `(region_code, user_id)` so EU rows live in ranges whose Raft leaseholders are pinned in EU (with voting replicas in EU, US-East, and APAC). To prevent 40K inserts/sec on an auto-incrementing primary key from melting the rightmost range, use UUIDs or hash-prefixed composite keys so inserts spread evenly across all ranges.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Cost-based SQL query optimizer internals, distributed hash-join execution planning, or online schema-change multi-state state machines (F1 protocol).
  - Optimizing 2PC from 2 RTTs down to 1 RTT via Parallel Commits + pipelined intents (worth a 2-sentence mention as a bonus, not required to draw in full).
  - Implementing custom Raft snapshots, witness-only non-data voting replicas, or multi-cloud WAN traffic engineering.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Uses Multi-Raft (per-range consensus groups across >= 3 regions) rather than a single global consensus log, explaining why that achieves both horizontal scaling and full-region survival with RPO = 0.
  - Solves coordinator-crash blocking in cross-shard 2PC by replicating the transaction state/coordinator inside a consensus group.
  - Clearly articulates the clock-skew problem for external consistency and compares TrueTime commit-wait vs. HLC read-restarts accurately.
  - Addresses local read latency via geo-partitioned leaseholders and/or closed-timestamp follower reads, and recognizes hot-tail range splits on monotonic keys.
- **Lean No Hire signals:**
  - Proposes asynchronous active-active multi-master replication (last-write-wins) while claiming strict serializable ACID transactions and RPO = 0.
  - Uses a single stateless 2PC coordinator node without explaining how locks/intents recover when the coordinator's region fails.
  - Ignores physical clock skew across regions or assumes NTP clocks are synchronized to the millisecond.
  - Runs every read through a global cross-region Raft quorum, violating the < 15 ms local read latency SLO.
