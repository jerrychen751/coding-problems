# 03 - Distributed Cache - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/03 - Distributed Cache.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Supporting `get(key)`, `set(key, value, ttl_ms)`, and `delete(key)` over a low-overhead protocol; automatically partitioning keys across a fleet of cache nodes and rebalancing when nodes join or leave; evicting items under memory pressure and expiring keys past TTL; surviving single-node and single-rack failures without causing database meltdowns; and providing basic health monitoring and per-tenant quota isolation.
- **Out of scope:** Full relational/secondary indexing, ACID multi-key transactions, cross-DC active-active cache replication, disk-backed durable database semantics, and complex data-structure command suites (sorted sets, Lua scripting engines, pub/sub) beyond opaque blobs.

## Opening Prompt (Given Upfront)

Design a high-throughput distributed in-memory cache service used by internal product teams to offload primary databases.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Persistence vs. volatility:** Purely volatile, best-effort cache. Backing databases remain the source of truth; durability snapshots (disk checkpoints or append-only logs) are not required, though the system must minimize cold-start shock after a node crash.
  - **Value sizes and data types:** Opaque byte blobs keyed by string keys (max key size 256 bytes; average value 1 KB; max value 1 MB). Structured collections (lists, sets, hashes) are out of scope for the core design.
  - **Client routing topology (smart client vs. proxy vs. redirects):** Internal services talk to the cache via a lightweight client SDK or internal endpoint within the same data center; leave the routing architecture (smart client vs. proxy tier vs. server-side redirect) to the candidate.
  - **Eviction policy and TTL semantics:** Evict least-recently-used (or approximated LRU/LFU) items when a tenant or node hits its memory cap. Expired keys must never be returned on `get(key)` (expired items should be reclaimed without stalling foreground reads).
  - **Node crash and scaling behavior:** When a shard crashes or new nodes are added, the cluster must heal automatically within seconds (target <5-10s failover) with minimal key remapping and avoid blasting backing databases with simultaneous cache misses.
  - **Multi-tenancy:** Shared by dozens (~50) of internal product teams; one noisy tenant writing huge bursts of keys must not evict another tenant's working set or saturate shared CPU/network.
- **Scale, Traffic & Payload Numbers**
  - **Throughput:** 10M ops/s sustained cluster-wide (~90% reads -> ~9M reads/s; ~10% writes -> ~1M writes/s), with short peak bursts up to ~20M ops/s.
  - **Capacity:** 10 TB total hot dataset across the cluster (~10B keys at 1 KB average value; max value 1 MB; plus ~100 bytes/item metadata overhead -> ~11 TB primary RAM before replication).
  - **Node sizing assumptions (if asked):** Assume commodity cache servers with 256 GB RAM (~200 GB usable after OS/fragmentation), ~150K-200K ops/s capacity, and 25 Gbps NICs per node (candidate should compute whether RAM, QPS, or NIC bottlenecks first: ~55-100 primary nodes for 11 TB usable RAM and 10M-20M ops/s, and ~10 GB/s sustained egress bandwidth).
  - **TTL range:** Keys carry TTLs from a few seconds up to 24 hours (optional default cap if omitted).
- **Non-Functional SLOs & Consistency**
  - **Latency:** <1ms p99 within the same data center.
  - **Availability:** High availability (99.99% cluster availability); must survive single-node and single-rack failures without triggering upstream database meltdowns.
  - **Consistency:** Eventual consistency across replicas is acceptable (best-effort cache); read-your-writes on a single shard primary is expected during normal operation.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Single region / intra-data-center cluster spread across multiple racks/availability zones for fault tolerance (each region runs its own independent cache cluster).
  - **Clients:** Dozens of internal backend microservices calling over a fast binary TCP/RPC protocol within the same DC.
  - **Out of scope:** Multi-key transactions, durable disk persistence, cross-region replication, secondary queries, and public internet exposure.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Routing and topology discovery:** Smart client (consistent hashing / hash slots + config service) vs. stateless proxy tier (e.g., Twemproxy/Envoy) vs. server-side redirects -> Ask how each affects extra network hops, client language support, and topology propagation speed.
- **Partitioning scheme:** Consistent hashing with virtual nodes vs. fixed hash-slot table -> Ask how each handles node additions, rebalancing, hot shards, and deterministic replica placement across racks.
- **High availability strategy:** Primary-replica replication (async failover) vs. un-replicated volatile shards (accepting miss spike on crash) -> Ask how each trades 2x RAM cost against database meltdown risk when a node or rack fails.
- **Single-node memory and concurrency model:** Single-threaded event loop vs. multi-threaded sharded/slab allocator -> Ask how each handles CPU scaling, lock contention, memory fragmentation across 1 KB vs. 1 MB values, and tail latency.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Sharding, rack awareness, and live rebalancing:** Probe how clients learn a node died or joined without dropping traffic, how replicas are placed in different racks, and how keys migrate when adding 20% more capacity.
- **Wrench 1 - Hot key expiry and thundering herd (cache stampede):** A single celebrity profile key gets 200K reads/s, and its TTL expires at the exact same second (or 1M keys loaded in a batch share the same TTL and expire together). Probe how they protect the primary DB (request coalescing/singleflight, probabilistic early refresh, TTL jitter, local L1 caching/replicated hot keys).
- **Wrench 2 - Single-rack power loss (1/3 of nodes vanish):** An entire rack goes dark at peak load. Probe how failover promotes replicas in other racks, what happens if a split-brain occurs, and how cold replacement nodes warm up without causing a DB outage.
- **Cache-aside consistency and noisy-neighbor isolation:** Probe how concurrent DB update + cache populate can leave permanently stale data in cache (and mitigations like delete-on-write, versioning/leases, short TTLs), plus how memory/QPS quotas isolate 50 tenants.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Calculate how many machines you need for 10 TB of RAM, for 10M ops/s, and for 10 GB/s of read bandwidth, then check what happens to the backing DB if one of those machines crashes.
- **Level 2 (Constraint/Property):** Modular hashing (`hash(key) % N`) remaps almost every key when `N` changes, and a single node cannot hold a hot key receiving 500K reads/s on its own.
- **Level 3 (Conceptual Pivot):** Separate the data plane (partitioned cache nodes using consistent hashing or hash slots with cross-rack replicas) from the control plane (health checking and membership/topology distribution).
- **Level 4 (Direct Rescue):** Partition the 10 TB dataset across ~100 primary shards (with rack-aware async replicas) using hash slots or consistent hashing with virtual nodes managed by a coordination service; route via smart clients or a proxy; use per-tenant memory slabs/quotas with lazy+active TTL expiry; and guard the DB against stampedes with TTL jitter, negative caching, and request coalescing/leases.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Persistence vs. pure volatility:** "Is this a purely volatile best-effort cache where backing databases remain the source of truth, or do we need disk snapshots and durability?" (Default to propose: purely volatile cache with no disk persistence, using replicas to prevent DB meltdown on node crash.)
2. **Data types and value size distribution:** "Are we caching opaque byte blobs or rich structures like sorted sets, and what are the typical and maximum key/value sizes?" (Default to propose: opaque byte blobs, max 256 B key, 1 KB avg value, 1 MB max value.)
3. **Throughput, capacity, and latency SLOs:** "What total RAM footprint, read/write QPS, and p99 latency must the cluster sustain?" (Default to propose: 10 TB dataset, 10M ops/s sustained at 90% reads / 10% writes, <1ms p99 intra-DC.)
4. **Failure tolerance and eviction rules:** "Must we survive single-node and single-rack failures without cascading DB load, and how should eviction and TTL expiration behave across tenants?" (Default to propose: survive single-rack loss via cross-rack replicas, never return expired keys, LRU/LFU eviction with per-tenant memory isolation.)
5. **Consistency and multi-region scope:** "Is this a single-region intra-DC cluster with eventual replica consistency, or cross-region active-active?" (Default to propose: independent per-region clusters, read-your-writes on shard primary, eventual consistency to replicas.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Throughput:** 10M ops/s sustained (~9M reads/s, ~1M writes/s; 9:1 read:write); ~20M ops/s short peak bursts (2x).
- **Cluster RAM:** 10 TB raw values (~10B keys x 1 KB avg) + ~100 B/item metadata overhead (key, LRU pointers, TTL, hash entry = ~1 TB) = ~11 TB primary usable RAM. With 1 cross-rack async replica per shard -> ~22 TB total usable RAM.
- **Bandwidth:**
  - Read egress: 9M reads/s x 1 KB = ~9 GB/s (~72 Gbps) sustained (~18 GB/s peak).
  - Write ingress: 1M writes/s x 1 KB = ~1 GB/s (~8 Gbps) sustained (~2 GB/s peak).
  - Total cluster throughput: ~10 GB/s (~80 Gbps) sustained (~20 GB/s peak).
- **Node sizing (checking RAM vs. QPS vs. NIC bottlenecks):** Assume commodity node = 256 GB RAM (~200 GB usable), ~150K ops/s sustained (~200K peak), 25 Gbps (~3 GB/s) NIC.
  - By RAM: 11 TB / 200 GB = 55 primary shards (provision ~80-100 primary shards for headroom and eviction breathing room).
  - By QPS: 10M / 150K = ~67 primary shards (~100 shards at 200K peak ops/s).
  - By NIC: 10 GB/s / 100 shards = ~100 MB/s (~0.8 Gbps) per shard (~1.6 Gbps peak), comfortably below a 25 Gbps NIC.
  - **Sizing conclusion:** ~100 primary shards + ~100 cross-rack replicas = ~200 nodes total (RAM and QPS bottleneck together at ~100 shards).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core binary TCP/RPC client API:**
  - `get(tenant_id, key) -> {found: bool, value?: bytes, lease_token?: uint64}`
  - `set(tenant_id, key, value, ttl_ms, lease_token?) -> {ok: bool}` (rejects keys > 256 B or values > 1 MB; enforces per-tenant memory/QPS quota).
  - `delete(tenant_id, key) -> {ok: bool}`
  - `mget(tenant_id, keys[])` (batched per shard by client SDK to cut RTT overhead).
- **Node storage engine & in-memory data structure:**
  - Per-shard hash table + approximated LRU (or segmented slab allocator by size class, e.g., 64 B -> 1 MB slabs, to eliminate heap fragmentation across 1 KB vs. 1 MB blobs).
  - Each entry stores `{key, value_ptr, expires_at_ms, last_access_ts, tenant_id}`.
  - Per-tenant quota accounting tracks `used_bytes` and `max_bytes` so eviction first reclaims LRU items within the overflowing tenant's own slab/pool rather than evicting another tenant's working set.
- **Partitioning & rack-aware replica placement:**
  - Fixed hash-slot table (e.g., 16,384 slots) mapped to ~100 primary shards (or consistent hashing with ~100-200 virtual nodes per shard). Hash key = `CRC16(tenant_id + ":" + key) % 16384`.
  - Control plane guarantees each shard's replica lives in a different rack / availability zone from its primary so losing one rack promotes healthy replicas in <5-10s with zero total shard loss.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Internal Microservices (50+ teams)]
     (Smart Client SDK + Local Topology Map + Tiny L1 Hot Cache)
        |                                     ^
        | (1) Direct binary TCP to shard      | (0) Async topology watch
        |     (zero extra proxy hop)          |     (slot -> primary/replica)
        v                                     |
  +-------------------------------------+   [Control Plane / Cluster Manager]
  | Data Plane (~100 Shards x 2 Nodes)  |   (etcd/ZooKeeper + Health Monitors)
  |  Rack A: [Shard 1 Primary]  [S2 Rep]|<----------+
  |  Rack B: [Shard 1 Replica]  [S2 Pri]|   (heartbeat, failover, slot move)
  |  Rack C: [Shard 3 Primary]  [S4 Rep]|
  +-------------------------------------+
        |  (on shard miss -> client reads DB)
        v
  [Backing Product Databases (Source of Truth)]
```

- **Read path (`get(tenant_id, key)`):**
  1. Smart Client SDK hashes `tenant_id:key` -> slot -> target shard primary IP from its cached cluster map (zero proxy hop, preserving <1ms p99).
  2. Shard node looks up key in memory; if `expires_at_ms <= now`, lazily deletes the entry and returns `MISS` (never returns expired data).
  3. On `HIT`, updates approximate LRU metadata and returns value bytes.
  4. On `MISS`, shard can optionally issue a short-lived **lease token** (preventing thundering herd so only one client queries the backing DB while peers briefly retry/coalesce).
- **Write / invalidation path (`set` / `delete`):**
  1. Smart Client sends `set(key, value, ttl_ms)` to the shard primary; primary checks tenant memory quota (evicting that tenant's LRU entries if full), writes to memory, and returns `OK` immediately (<1ms).
  2. Primary asynchronously streams the mutation log to its cross-rack replica over a persistent replication link.
  3. Background active-expiry thread samples a bounded batch of keys with TTLs every ~100ms (e.g., 20 random keys per tick; repeat if >25% expired) to reclaim unaccessed expired memory without stalling foreground reads.
- **Failover & rebalancing path:**
  1. Control plane health checkers detect a dead primary or dark rack (e.g., 3 missed heartbeats -> 3-5s), fence the old primary with an incremented `epoch`, promote the cross-rack replica, and push the updated slot map to all smart clients.
  2. Adding 20% more nodes moves a slice of hash slots (e.g., 20% of 16,384 slots) incrementally: during migration, writes dual-write or pause briefly per slot while background copy warms the destination shard before flipping slot ownership.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Thundering herd / cache stampede on hot-key expiry:** If a 200K reads/s key expires at once, 200K misses hammer the backing DB simultaneously. Combine three defenses: (a) **TTL jitter** (`ttl + random(0, 10%)`) to break synchronized batch expirations; (b) **Request coalescing / leases** (Memcache-style lease token: first miss gets a lease to query DB; concurrent misses wait 10-20ms and retry); and (c) **Local L1 cache** or **key replication** (`key#0..key#k` read across replicas) for keys exceeding a single node's ~150K ops/s ceiling.
- **Core Bottleneck 2 - Single-rack loss and cold-start shock:** Rack-aware placement ensures every lost primary has a warm replica in another rack ready to promote in <5-10s. While a new replacement replica spins up cold, throttle replication snapshot bandwidth so it does not starve live serving NICs, and use a **epoch/generation number** on shard commands to prevent split-brain writes from a partitioned old primary.
- **Core Bottleneck 3 - Cache-aside stale-data races & noisy tenants:** Concurrent `Client A: read DB (v1)` + `Client B: write DB (v2) & delete cache` + `Client A: set cache (v1)` leaves `v1` stuck until TTL. Solve via **lease invalidation** (delete invalidates outstanding lease tokens so `Client A`'s late `set` is rejected) plus bounded TTLs. Enforce **per-tenant memory caps** (separate LRU lists/slab quotas) and per-tenant QPS rate limits at the node/client layer so one team cannot flush another's cache.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not build strong Paxos/Raft synchronous replication per cache write (destroys <1ms latency for volatile data), do not design cross-region active-active cache coherence, and do not invent custom rich data-structure engines or disk AOF persistence.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Sizes the fleet across all three dimensions (11 TB RAM, 10M-20M ops/s, 10 GB/s NIC), landing on ~80-100 primary shards + cross-rack replicas.
  - Clearly separates data plane from control plane (consistent hashing/hash slots + epoch-fenced failover + smart client vs. proxy tradeoffs) and explains slab allocation + lazy/active TTL expiry.
  - Tackles real cache failure modes crisply: stampede protection (leases/singleflight + TTL jitter), hot-key scaling (L1 / replicated keys), rack-aware failover, and per-tenant quota isolation.
- **Lean No Hire signals:**
  - Uses `hash(key) % N` sharding, puts a single unsharded proxy in the critical path without checking bandwidth/QPS, or ignores replication and accepts losing 1/3 of cache capacity on a rack outage.
  - Cannot explain how expired keys are reclaimed without freezing reads, or confuses a volatile cache with a durable ACID database (adding Raft/disk fsync to every `set`).
  - Has no concrete defense against cache stampedes or cache-aside stale-write races when probed.
