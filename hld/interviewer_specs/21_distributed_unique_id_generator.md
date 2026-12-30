# 21 - Distributed Unique ID Generator (Snowflake) - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Generating globally unique, roughly time-sortable 64-bit integer IDs across multiple datacenters and hundreds of generator nodes without a central database bottleneck, node identity assignment, clock-skew handling, and high availability under node or datacenter failures.
- **Out of scope:** Authentication and tenant billing, cryptographic unpredictability or non-guessable external tokens, custom per-tenant ID formats, full database sharding design of downstream callers, and global strict linearizability across datacenters.

## Opening Prompt (Given Upfront)

Design a distributed unique ID generation service that internal services can call to get globally unique identifiers for newly created records.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **ID format and size:** IDs must be numeric and fit inside a signed 64-bit integer (63 positive value bits) so downstream databases can index them compactly.
  - **Sortability:** IDs must be roughly sortable by creation time across the fleet. Strictly monotonic ordering with no gaps across different nodes is not required.
  - **Uniqueness scope:** Every generated ID must be globally unique across all regions, datacenters, and retries forever within the system's lifetime.
  - **Batch generation:** Callers mainly request one ID per call, though supporting small batches (up to 100 IDs per request) is helpful if asked.
  - **Predictability / security:** IDs are used for internal primary keys and public record handles where rough creation-time visibility is acceptable; cryptographic randomness is not required.
  - **No central DB bottleneck:** Generation cannot require a synchronous round-trip to a single centralized database on every ID request.

- **Scale, Traffic & Payload Numbers**
  - **Throughput:** 1M IDs/s sustained globally across hundreds of generator nodes, with peak bursts up to 5M IDs/s during traffic spikes (a hot node may see 10K-100K IDs/s).
  - **Fleet size:** Hundreds of active generator nodes distributed across multiple datacenters (plan for up to 1,000 concurrent generator workers across up to ~20-30 datacenters).
  - **Epoch lifetime:** The ID scheme must last at least 69+ years from a custom epoch without overflowing.
  - **Payload size:** Each ID is 8 bytes raw; a single-ID RPC envelope is ~64 bytes request + ~64 bytes response (~128 bytes total), and a 100-ID batch response is ~900 bytes.
  - **Retention:** The ID generator itself is stateless with respect to issued IDs and does not store a historical log of generated IDs; only tiny operational state (active worker registrations and last-timestamp watermarks, a few KB fleet-wide) is persisted.

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 1ms p99 intra-datacenter generation latency (RPC network + compute).
  - **Availability:** 99.999% availability (~5.3 minutes/year downtime); ID generation is on the critical write path of nearly every product service.
  - **Uniqueness invariant:** Zero duplicate IDs is a hard correctness requirement, even across node restarts, network partitions, or clock drift.
  - **Clock behavior & failure handling:** Host clocks synchronize via NTP and can occasionally step backward by tens of milliseconds (small rollback, e.g., 5-100ms) or rarely by multiple seconds (large rollback, e.g., >1s). If a node's clock moves backward, it must delay or refuse ID generation rather than risk emitting a duplicate, letting callers fail over to healthy peer nodes.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Multi-region deployment across 3 to 5 regions (multiple datacenters per region), with callers talking to local-region generators.
  - **Clients:** Internal backend microservices (order service, messaging, feeds, storage) requesting IDs for newly created records.
  - **Out of scope:** Public internet exposure, user authentication, multi-tenant quota enforcement, and cryptographic anti-enumeration tokens.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Centralized ticket server vs. decentralized bit-packed IDs vs. UUID:** If the candidate asks whether they can use UUIDs or a DB auto-increment service, reflect it back: ask how each option satisfies the 64-bit numeric requirement, time-sortability, and 1M+ IDs/s target without a central bottleneck.
- **Bit-layout allocation (timestamp vs. datacenter vs. worker vs. sequence bits):** Do not hand out the 41/5/5/12 split. Ask how many years, datacenters, workers, and IDs per millisecond per node they need, and let them derive and defend their bit budget.
- **Worker ID assignment mechanism (static config vs. coordination store vs. lease service):** Ask what tradeoffs they see in operational overhead, collision safety during autoscaling, and failure recovery when assigning unique worker IDs.
- **Deployment model (dedicated RPC service vs. embedded library/sidecar):** Ask how each choice affects p99 latency, worker ID exhaustion across thousands of app instances, and rollout complexity.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **NTP clock rollback on a hot node:** Suppose NTP steps a generator host's clock backward by 80ms while it is issuing 10K IDs/s, and later another host jumps backward by 5 seconds. How do you guarantee zero duplicate IDs in both cases, and what happens to availability while the clock is behind?
- **Worker ID collision during autoscaling or crash recovery:** Two nodes accidentally boot with the same worker ID after a network partition or stale configuration deploy, or a node crashes and restarts within the same millisecond. How do you prevent overlapping IDs?
- **Bit-budget exhaustion and burst overflow:** One hotspot datacenter needs more than 4,096 IDs/ms on a single worker during a flash sale, or a team asks whether the timestamp precision should be 1ms vs. 10ms. How does your generator behave when the per-millisecond sequence counter wraps, and how do you evolve the bit layout safely?
- **Full datacenter outage and cross-region failover:** An entire datacenter goes dark and traffic shifts to a secondary region. How do callers fail over cleanly without exceeding per-worker sequence limits or breaking rough time ordering?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** What happens to uniqueness and throughput if every ID request has to coordinate across regions or write to a single database row?
- **Level 2 (Constraint/Property):** You have 63 usable bits, need 69+ years of millisecond-level time ordering, hundreds of independent nodes, and over 1M IDs/s with zero per-ID cross-node network hops. What independent pieces of information does a single node already know locally?
- **Level 3 (Conceptual Pivot):** Consider partitioning the 64-bit integer into fixed bit fields - a custom-epoch timestamp, a unique node/datacenter identifier assigned out-of-band, and a per-millisecond local sequence counter - so each node generates IDs independently in memory.
- **Level 4 (Direct Rescue):** Use a Snowflake-style layout (1 sign bit + 41-bit ms timestamp for ~69 years + 10-bit datacenter/worker ID for 1,024 nodes + 12-bit sequence for 4,096 IDs/ms per node), assign worker IDs via leased coordination state, and refuse or wait out small clock rollbacks while tracking the last-used timestamp durably.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before proposing a bit layout or service topology:

1. **ID format, bit width, and sortability:** "Must IDs fit in a signed 64-bit integer, and is rough creation-time ordering across nodes sufficient rather than gap-free global monotonicity?"
   - *Optimal default to propose:* Signed 64-bit integer (63 usable positive bits) that is roughly time-sortable across nodes; gaps are fine.
2. **Throughput and fleet size:** "What sustained and peak global IDs/s do we need, and how many datacenters and generator workers should we plan for?"
   - *Optimal default to propose:* 1M IDs/s sustained, 5M IDs/s peak across ~500-1,000 nodes in 3-5 regions, with a 69+ year epoch lifetime.
3. **Uniqueness vs. availability under clock skew:** "Is zero duplicates a strict invariant if a host's NTP clock steps backward, and can callers retry a peer node if one generator refuses requests?"
   - *Optimal default to propose:* Zero duplicates is a hard invariant; wait out tiny rollbacks (<=5-10ms) and return an error so callers fail over to a healthy peer on larger rollbacks.
4. **Security / unpredictability:** "Do IDs need to be cryptographically unguessable, or is exposing rough creation timestamp acceptable?"
   - *Optimal default to propose:* Internal/record primary keys where rough timestamp visibility is fine; cryptographic randomness is out of scope.
5. **Latency SLO and caller pattern:** "Are callers internal microservices expecting <1ms p99 intra-DC latency, and do they mostly ask for single IDs or batches?"
   - *Optimal default to propose:* Internal RPC callers in the same region expecting <1ms p99, mostly single IDs with optional small batches (up to 100 IDs).

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Bit-budget derivation (64-bit signed integer):**
  - `1 bit` sign (always `0` so IDs stay positive).
  - `41 bits` millisecond timestamp from a custom epoch (e.g., `2025-01-01T00:00:00Z`): `2^41 ms = 2.199 x 10^12 ms / (1000 x 86,400 x 365.25) = ~69.7 years` (runs until ~2094).
  - `10 bits` node identity (`5 bits` datacenter ID = 32 DCs, `5 bits` worker ID = 32 workers/DC, or a flat 10-bit worker ID = `1,024` concurrent workers).
  - `12 bits` per-millisecond sequence counter = `4,096` IDs/ms per worker = `4.096M` IDs/s per single worker.
- **Throughput & headroom:**
  - Sustained global demand: `1M IDs/s`; peak global demand: `5M IDs/s`.
  - Across `500` active workers: average `2,000 IDs/s` (`2 IDs/ms`) per worker; peak `10,000 IDs/s` (`10 IDs/ms`) per worker.
  - Theoretical maximum fleet capacity (`1,024` workers x `4.096M IDs/s`): `4.19B IDs/s` (>800x peak burst headroom). Even a hot worker hitting `100K IDs/s` uses only `100 / 4,096 = ~2.4%` of its per-ms sequence space.
- **Bandwidth:**
  - Raw ID stream: `1M IDs/s x 8 B = 8 MB/s` sustained (`40 MB/s` peak).
  - With `~128 B` RPC envelope (request + response): `1M x 128 B = 128 MB/s (~1.02 Gbps)` sustained globally; `5M x 128 B = 640 MB/s (~5.12 Gbps)` peak globally (~10 Mbps per node across 500 nodes).
- **Storage & memory:**
  - Issued IDs are not stored (`0 B` historical storage).
  - Coordination store state for `1,024` worker leases + high-water-mark timestamps (`~256 B` per worker): `~256 KB` total (fits trivially in RAM of a 3- or 5-node consensus cluster).
  - Per-worker hot memory: a few KB for atomic state (`last_ts`, `sequence`, `worker_id`, lease TTL) plus RPC connection buffers (~50-100 MB per process).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core RPC / HTTP API (gRPC over persistent HTTP/2 connections inside each DC):**
  - `GenerateId() -> { id: int64 }` (single ID, `<1ms` p99).
  - `GenerateBatch(count: int32) -> { ids: int64[] }` (`1 <= count <= 100`; loops locally in memory, waiting for next ms if sequence wraps).
  - `HealthCheck() -> { status: SERVING | CLOCK_SKEW | LEASE_EXPIRED }` (drives local load-balancer / service-mesh ejection).
- **Bit Layout (64-bit signed big-endian integer):**
  - `[0 (1b)] [timestamp_ms - custom_epoch (41b)] [datacenter_id (5b)] [worker_id (5b)] [sequence (12b)]`
- **Coordination Store Data Model (etcd or ZooKeeper, regional 3-5 node Raft/ZAB cluster):**
  - Rationale: Only touched at startup, periodic lease renewal (every ~10s), and graceful shutdown - never on the per-ID hot path. Provides linearizable Compare-And-Swap (CAS) so two nodes can never hold the same `(datacenter_id, worker_id)` lease simultaneously.
  - Key: `/idgen/dc/{dc_id}/workers/{worker_id}`
  - Value: `{ host_id, lease_id, lease_expires_at_ms, last_flushed_ts_ms }`
  - No secondary indexes needed; lookup is direct by key path, and DC prefix ranges (`dc_id`) naturally partition worker slots by datacenter.
  - Local disk watermark file (`/var/lib/idgen/last_ts`) written asynchronously every ~1-5s as a fast local guard against crash-and-reboot clock rollback.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Internal Microservices in DC-A]
        |  gRPC (persistent HTTP/2, client-side LB / Envoy)
        v
  +---------------------------------------------------------+
  |         Regional ID Generator Pool (DC-A)               |
  |  +----------------+  +----------------+  +-----------+  |
  |  | Worker 0 (RAM) |  | Worker 1 (RAM) |  | Worker N  |  |
  |  | ts + seq lock  |  | ts + seq lock  |  | ...       |  |
  |  +-------+--------+  +-------+--------+  +-----+-----+  |
  +----------|-------------------|-----------------|--------+
             | startup / 10s lease renew / watermark flush
             v
  +---------------------------------------------------------+
  |   Regional Coordination Store (etcd / ZooKeeper, 3-5x)  |
  |   - Unique (dc_id, worker_id) leases with TTL           |
  |   - High-water-mark timestamp per worker slot           |
  +---------------------------------------------------------+
```

- **ID Generation Path (Hot Path - Zero External I/O):**
  1. Caller sends `GenerateId()` over a pooled gRPC connection to a local-DC generator worker via client-side load balancing (or a local sidecar/L4 LB).
  2. Worker acquires a lightweight mutex (or lock-free CAS loop on a packed `(last_ts, sequence)` 64-bit word) and reads wall clock `now_ms`.
  3. If `now_ms < last_ts`: trigger clock-rollback handler (wait if within small threshold, else fail fast with `UNAVAILABLE` and flip health check unhealthy so LB routes around this node).
  4. If `now_ms == last_ts`: increment `sequence = (sequence + 1) & 0xFFF`. If `sequence == 0` (4,096 exhausted in this ms), spin/sleep until `now_ms > last_ts`.
  5. If `now_ms > last_ts`: reset `sequence = 0`, set `last_ts = now_ms`.
  6. Bit-pack `(now_ms - epoch) << 22 | (dc_id << 17) | (worker_id << 12) | sequence` and return immediately in ~50-200 microseconds.
- **Worker Startup & Lease Renewal Path (Control Path):**
  1. On boot, worker queries regional etcd/ZooKeeper for an unleased `worker_id` in its `dc_id` whose `lease_expires_at_ms` has passed and whose `last_flushed_ts_ms < now_ms`.
  2. Worker acquires a leased slot via atomic CAS (e.g., 30s TTL, renewed every 10s) and sets `last_ts = max(now_ms, last_flushed_ts_ms + safety_buffer_ms)` before opening traffic.
  3. Background goroutine/thread renews the lease and periodically writes `last_flushed_ts_ms` (e.g., every 1-5s with a +5s forward watermark margin); if lease renewal fails before TTL expiry, the worker self-fences (stops issuing IDs immediately) to prevent split-brain collisions.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - NTP Clock Rollback Protection:**
  - *Small rollback (`<= 10-50ms`):* Wait until wall clock catches up to `last_ts` (or absorb using a small bounded drift allowance only if strictly monitored) so transient NTP steps do not trigger errors.
  - *Large rollback (`> 50ms`, e.g., 5 seconds):* Immediately reject requests (`503/UNAVAILABLE`), mark the node unhealthy in service discovery, and alert ops so the caller retries a healthy peer node in `<1ms`.
  - *Prevention:* Configure NTP/chrony in slew mode (gradually speeding/slowing clock ticks rather than stepping backward) after initial boot sync.
- **Core Bottleneck 2 - Preventing Worker ID Collisions Across Crashes & Partitions:**
  - Use monotonic lease fencing in etcd/ZooKeeper: a worker only serves IDs while `now_monotonic < lease_deadline - safety_margin` (say 5s before server TTL expires).
  - Never immediately reassign a crashed worker's `worker_id` until `now_ms > last_flushed_ts_ms + watermark_margin` (e.g., wait 5-10s cooldown or advance past the stored future watermark), eliminating same-millisecond crash-restart duplicates.
  - Dedicated RPC service vs. embedded library: a dedicated regional RPC pool of ~50-200 nodes avoids exhausting the 1,024 worker-ID budget across tens of thousands of microservice pods while still meeting `<1ms` p99 over local gRPC.
- **Core Bottleneck 3 - Sequence Exhaustion & Failover:**
  - A single node emits `4,096 IDs/ms` (`4.096M/s`); if a burst wraps `sequence`, blocking <=1ms for the next tick naturally smooths spikes. Client-side load balancers spread traffic across dozens of local workers, and if a full DC fails, callers fail over to a neighboring region's pool (whose distinct `dc_id` guarantees zero collisions even with cross-region clock skew).
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design custom hardware atomic clocks (TrueTime GPS/atomic receivers), cryptographic format-preserving encryption (FPE) over IDs, dynamic online bit-layout re-sharding protocols, or full Paxos/Raft implementation details from scratch. Naming etcd/ZooKeeper for leases and describing the self-fencing contract is the exact right depth.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Derives the 64-bit bit allocation quantitatively from the spec (69+ years -> 41-bit ms, ~1,000 workers -> 10-bit node ID, peak throughput -> 12-bit sequence) instead of reciting magic numbers blindly.
  - Explicitly eliminates centralized DB round-trips on the hot path and separates the zero-I/O generation path from out-of-band worker-ID lease management.
  - Proactively addresses NTP backward clock jumps (slew mode + small wait vs. large-jump fail-fast + self-fencing) and crash/partition worker-ID collision safety.
  - Justifies dedicated regional RPC service vs. embedded library using the 1,024-worker ceiling and `<1ms` intra-DC latency budget.
- **Lean No Hire / No Hire Signals:**
  - Proposes UUIDv4 (128-bit, random B-tree page splits, non-sortable) or a centralized MySQL `AUTO_INCREMENT` / ticket DB as the final answer without fixing the 64-bit or 5M IDs/s constraints.
  - Ignores clock rollback or assumes NTP keeps clocks strictly monotonic, allowing duplicate IDs on backward steps.
  - Assigns `worker_id` via uncoordinated random numbers or static env vars with no collision protection on autoscaling or network partitions.
  - Calls etcd/ZooKeeper synchronously on every ID generation request, violating the `<1ms` p99 and 5M IDs/s targets.
