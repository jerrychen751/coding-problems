# 12 - Distributed Message Queue - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/12 - Distributed Message Queue.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Topic management with configurable partition counts, replication factors, and retention windows.
  - Durable keyed message publishing with configurable producer acknowledgments and retry safety.
  - Consumer groups supporting both competing work-queue semantics and multi-group pub-sub fan-out, with offset commits and historical replay.
  - Broker log storage layout, leader/follower replication (ISR and high-watermark), and consumer rebalancing.
- **Out of scope:**
  - Delayed/scheduled messages, per-message priority queues, and complex content-based routing/filtering.
  - Cross-topic distributed ACID transactions (2PC) and built-in stream processing (joins/windowing).
  - Multi-region active-active topic mirroring, schema registry UI, and tenant billing.

## Opening Prompt (Given Upfront)

Design a high-throughput, durable distributed message broker that supports both point-to-point work queues and multi-consumer pub-sub with the ability to replay past messages.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Ordering scope:** Strict FIFO ordering is required only within the same partition key, not globally across an entire topic.
  - **Delivery semantics:** At-least-once delivery is the required baseline, with configurable producer acks and idempotent retry handling so transient producer timeouts do not store duplicate messages. Full cross-topic exactly-once distributed transactions are out of scope for 45 min.
  - **Retention and replay:** Messages remain durably stored for 7 days regardless of whether consumers have already read them. Independent consumer groups can seek and replay from any retained offset or timestamp.
  - **Pull vs. push consumption:** Slow consumers must not be overwhelmed by fast producers, consumers must be able to read in batches at their own pace, and multiple groups must read different offsets independently. Do not dictate pull vs. push delivery; bounce that mechanism choice back to the candidate.
  - **Delayed or priority queues:** Out of scope; strictly FIFO ordered message streams per partition key with consumer groups.
  - **Topic and group operations:** Create topics (configurable partition count, replication factor, retention), publish keyed messages, consume via consumer groups (each partition owned by at most one consumer per group), and commit consumer offsets.
- **Scale, Traffic & Payload Numbers**
  - **Publish throughput:** 5M messages/sec sustained (2x peak bursts to 10M messages/sec), ~1 KB average message size (cap at 1 MB max) -> ~5 GB/s avg write ingest bandwidth (~10 GB/s peak).
  - **Read fan-out throughput:** Assume average fan-out of 3 independent consumer groups per topic -> 15M messages/sec avg (~15 GB/s avg read bandwidth, ~30 GB/s peak).
  - **Storage over retention:** 5 GB/s * 86,400 s/day * 7 days = ~3.02 PB raw data before replication; at replication factor N = 3, ~9.07 PB (~9.1 PB) total replicated storage across the broker fleet.
  - **Topic & partition footprint:** Thousands of topics, tens of thousands of partitions total across hundreds of brokers.
- **Non-Functional SLOs & Consistency**
  - **End-to-end latency:** <20ms p99 publish-to-consume latency under normal load.
  - **Durability & HA:** Zero loss of acknowledged messages across a single-broker crash or single-AZ failure.
  - **Read visibility:** Consumers must never read uncommitted records that could vanish after a broker crash or replica failover.
  - **Availability:** High availability for publishes and consumes (99.99%), degrading cleanly only if too few healthy replicas remain to meet durability settings.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Single cloud region spanning 3+ Availability Zones (partition replicas placed across distinct AZs).
  - **Clients:** Internal backend services (producers and consumer workers) connecting via long-lived TCP/binary protocol clients.
  - **Out of scope:** End-to-end payload encryption/KMS, multi-tenant ACL administration UI, dead-letter queue orchestration inside the broker, and schema evolution registries.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Pull-based vs. push-based consumer delivery:** Ask how each handles slow consumers (backpressure), batching efficiency, and arbitrary historical offset replay.
- **Leader-follower replication with ISR vs. leaderless quorum writes per partition:** Ask how each affects strict per-partition ordering, high-watermark visibility, and failover recovery.
- **External coordination service (e.g., ZooKeeper) vs. integrated Raft metadata quorum:** Ask how broker membership, leader election, and partition metadata scale as partition counts grow.
- **OS page cache + zero-copy disk I/O vs. custom in-broker application RAM cache:** Ask how each affects GC pauses, memory doubling, and sustaining 15 GB/s fan-out reads.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - Log Storage & Zero-Copy I/O:** "How does a single broker sustain hundreds of MB/s of writes and reads on commodity disks without random disk seeks? Walk through the on-disk layout for a partition, how a consumer finds offset 48,192,000 quickly, and how 7-day retention deletes old data without rewriting gigabytes of files."
- **Probe 2 - Replication, ISR & Producer Acks (Wrench: Leader Crash Mid-Write):** "A producer sends a batch with `acks=all` (or `acks=1`), and the partition leader crashes right after writing locally or right before returning the ack to the producer. Walk through what happens to the In-Sync Replicas (ISR), the high-watermark, what consumers are allowed to see, and how producer retries avoid writing duplicate records."
- **Probe 3 - Consumer Groups & Rebalancing (Wrench: Rolling Deploy / Crash Mid-Batch):** "A consumer group has 60 consumers reading 120 partitions. One consumer crashes while processing a batch of 500 messages, and then a rolling deploy restarts 10 consumers. Contrast commit-before-process vs. commit-after-process, and explain how you avoid stop-the-world rebalances pausing the whole group."
- **Probe 4 - Hot Partitions & Poison Pills (Wrench: Skewed Key + Stuck Consumer):** "One celebrity tenant's `partition_key` generates 30% of a topic's traffic, overloading a single partition and consumer. Separately, a single malformed message causes a consumer to crash in a loop. How do you mitigate hot keys (and what ordering tradeoff does that introduce) and handle poison-pill records without stalling the partition?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "If a broker writes messages into a general-purpose B-tree database or deletes individual consumed rows at 5M msgs/s, what happens to disk I/O and read fan-out?"
- **Level 2 (Constraint/Property):** "All writes to a partition happen strictly at the tail in arrival order, and consumers almost always read sequentially from an offset."
- **Level 3 (Conceptual Pivot):** "Model each partition as an append-only segmented log on disk with sparse offset indexes, track consumer progress via per-group offsets rather than deleting messages, and gate consumer visibility behind a replicated high-watermark."
- **Level 4 (Direct Rescue):** "Partition topics by key across leader/follower broker replicas in separate AZs; store each partition as immutable segment files plus sparse offset/timestamp indexes served via OS page cache and zero-copy `sendfile`; use ISR + high-watermark for durable acks and pull-based consumer groups committing offsets to an internal compacted topic."

## Optimal Clarifying Questions (Candidate Checklist)

- **Ordering and partitioning scope:** Is strict FIFO ordering required globally across a topic, or only within the same partition key? Default assumption: strict FIFO only per partition key.
- **Delivery guarantees and replay:** Do we need at-least-once or cross-topic exactly-once delivery, and should consumed messages stay retained for historical replay by multiple consumer groups? Default assumption: at-least-once with idempotent producer retries, 7-day time-based retention regardless of consumption, and independent offset replay per consumer group.
- **Scale, payload size, and fan-out:** What are the sustained/peak publish rates, average/max message sizes, and average consumer-group fan-out? Default assumption: 5M msgs/s avg (10M peak), ~1 KB avg (1 MB cap), 3 consumer groups per topic.
- **Latency and durability SLOs:** What is the end-to-end publish-to-consume latency target, and must acknowledged messages survive a single-broker or single-AZ outage? Default assumption: <20ms p99 end-to-end, N = 3 replicas across 3 AZs with zero loss of acknowledged records.
- **Out-of-scope features:** Are delayed/scheduled delivery, priority queues, or multi-region mirroring in scope? Default assumption: out of scope for 45 minutes.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Publish writes: 5M msgs/s sustained, 10M msgs/s peak (batched by producers into ~50K-100K batch RPCs/s).
  - Consumer reads (3x fan-out): 15M msgs/s sustained, 30M msgs/s peak (fetched in batches).
- **Bandwidth:**
  - Producer ingress: 5M/s * 1 KB = 5 GB/s avg (10 GB/s peak).
  - Internal replication traffic (2 followers per leader at N = 3): 10 GB/s avg (20 GB/s peak).
  - Consumer egress (3x fan-out): 15 GB/s avg (30 GB/s peak).
- **Storage over 7-Day Retention:**
  - Raw ingest/day: 5 GB/s * 86,400 s/day = 432 TB/day.
  - 7-day raw: 432 TB * 7 = 3,024 TB (~3.02 PB).
  - Replicated at N = 3: 3.024 PB * 3 = 9.072 PB (~9.1 PB) total disk (+ ~10% headroom + sparse indexes -> ~10 PB provisioned).
  - Fleet sizing: ~250 brokers across 3 AZs (~40 TB disk/broker, ~20 MB/s write + ~60 MB/s consumer egress + ~40 MB/s replication per broker).
- **Hot Cache / Memory Estimate (OS Page Cache):**
  - Healthy consumers read near the log tail. Keeping the last 5 minutes of active tail in leader OS page cache requires 5 GB/s * 300 s = 1.5 TB cluster-wide (~6 GB/broker across 250 brokers).
  - Provisioning 64-128 GB RAM per broker keeps ~30-60 minutes of hot tail in OS page cache so almost all real-time consumer reads hit RAM via zero-copy `sendfile` with zero disk seeks.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core Binary TCP Protocol APIs:**
  - `createTopic(topic, num_partitions, replication_factor, retention_ms)`
  - `produce(topic, partition_id, producer_id, seq_num, acks, batch[]) -> {base_offset}`
  - `fetch(topic, partition_id, offset, max_bytes) -> {messages[], high_watermark}`
  - `commitOffset(group_id, topic, partition_id, offset)` / `fetchOffset(group_id, topic, partition_id) -> {offset}`
- **Storage Choice & On-Disk Layout:**
  - Append-only segmented log files per partition on local NVMe/HDD (not a B-tree DB), because sequential disk I/O + OS page cache + Linux `sendfile()` zero-copy transfers saturate NICs at hundreds of MB/s without GC pause amplification.
  - Each partition is split into immutable 1 GB segment files named by base offset (e.g., `0000000048000000.log`), paired with a sparse `.index` file (offset -> physical byte position every ~4 KB) and `.timeindex` file (timestamp -> offset). Retention expiry simply deletes whole expired segment files in O(1) without rewriting data.
- **Metadata & Offsets:**
  - Cluster metadata (brokers, topics, partition leaders, ISR sets) managed by a small Raft metadata quorum (KRaft-style, 3-5 controller nodes) so control plane scales to tens of thousands of partitions.
  - Consumer offsets stored in an internal compacted topic (`__consumer_offsets`), partitioned by `hash(group_id)`.
- **Sharding Key:**
  - Messages route to `partition_id = hash(partition_key) % num_partitions` (round-robin if no key), guaranteeing per-key FIFO ordering while spreading load across brokers.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Producers (Batch + PID/Seq)                 Consumer Group A / B / C (Pull)
              |                                             ^
              v (hash(key) % P)                             | fetch(offset, max_bytes)
     +------------------+   follower fetch   +-------------------------+
     | Partition Leader | -----------------> | Follower Replicas (AZ2, |
     | (Broker in AZ1)  | <----------------- | AZ3) - In-Sync (ISR)    |
     | Segmented Log +  |    replicate ACK   +-------------------------+
     | OS Page Cache    |
     +------------------+
              ^
              | leader election / ISR / metadata
     +------------------+             +----------------------------+
     | Metadata Quorum  |             | Group Coordinator +        |
     | (Raft 3-5 nodes) |             | __consumer_offsets topic   |
     +------------------+             +----------------------------+
```

- **Write Path (`produce`):**
  1. Producer hashes `partition_key`, looks up the partition leader from cached cluster metadata, batches messages, and attaches `(producer_id, epoch, seq_num)` for idempotency.
  2. Leader validates `seq_num` (ignoring retried duplicates), appends the batch sequentially to the active segment file (writing into OS page cache), and assigns monotonically increasing offsets.
  3. Followers pull new batches from the leader; once all replicas in the In-Sync Replica (ISR) set have appended the batch, the leader advances the **high-watermark (HW)** and returns `ACK` to the producer (under `acks=all` + `min.insync.replicas=2`).
- **Read Path (`fetch` + offset commit):**
  1. Each consumer in a group is assigned a disjoint subset of partitions by the Group Coordinator.
  2. Consumer sends `fetch(partition, next_offset, max_bytes)` to the partition leader (pull model provides natural backpressure and batching).
  3. Leader binary-searches the segment list and sparse `.index` to find the byte offset, caps reads at the **high-watermark** (so uncommitted records are never exposed), and streams bytes directly from OS page cache to the socket via zero-copy `sendfile`.
  4. Consumer processes the batch and commits the next offset (`commit-after-process` for at-least-once delivery).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - High-Throughput Disk & Zero-Copy Serving:** Append-only segments turn random writes into sequential writes; OS page cache avoids duplicating data in JVM/app heap; `sendfile` eliminates user-space copies; deleting expired 1 GB segments makes 7-day retention O(1).
- **Core Bottleneck 2 - Durability, ISR Failover & Producer Idempotency:** With `acks=all` and `min.insync.replicas=2` across 3 AZs, an acknowledged message survives a leader crash or full AZ loss. Followers lagging beyond a time threshold drop out of ISR; if the leader dies, the Raft controller elects a new leader strictly from ISR (never unclean election), and followers truncate uncommitted tail logs above HW. Producer `(producer_id, seq_num)` makes retries idempotent when an ACK is lost on the wire.
- **Core Bottleneck 3 - Consumer Rebalancing, Hot Keys & Poison Pills:** Cooperative incremental rebalancing reassigns only affected partitions instead of stop-the-world revocations during rolling deploys. Hot keys are mitigated via key salting (`key + rand(0..k-1)`, trading strict single-key FIFO for throughput) or dedicated high-partition topics. Poison-pill messages are routed after N bounded retries to a consumer-side dead-letter topic so one bad payload never blocks the partition.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design full Kafka EOS cross-topic two-phase commit transaction coordinators, tiered S3 segment offloading protocols, custom Raft log-compaction internals, or multi-region active-active MirrorMaker offset translation.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Picks pull-based consumer groups with per-group offset tracking (naturally unifying work queues and pub-sub plus 7-day replay) and justifies sequential segmented logs + sparse indexes + OS page cache / zero-copy.
  - Correctly explains ISR + high-watermark visibility gating, `acks=all` with `min.insync.replicas`, and producer `(PID, seq)` retry deduplication.
  - Handles real operational failure modes cleanly: commit-after-process vs. commit-before-process, cooperative rebalancing, hot-key salting tradeoffs, and poison-pill dead-letter routing.
- **Lean No Hire Signals:**
  - Uses a relational DB or deletes messages on consume, breaking 5M/s throughput or multi-group 7-day replay.
  - Allows consumers to read past the high-watermark or fails to explain what happens when a leader crashes right after writing locally.
  - Uses push delivery without solving slow-consumer backpressure or misses how a single hot key stalls one partition.
