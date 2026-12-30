# 13 - Distributed Task Scheduler - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/13 - Distributed Task Scheduler.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Scheduling one-shot delayed jobs (`run_at` timestamp) and recurring cron/interval jobs.
  - Canceling, pausing, updating pending jobs, and inspecting job status and recent execution history.
  - Reliable at-least-once dispatch to worker fleets with lease/heartbeat recovery, per-job timeouts, exponential backoff retries, and dead-letter routing.
  - Handling top-of-minute/top-of-hour trigger spikes and multi-tenant fairness isolation.
- **Out of scope:**
  - Arbitrary untrusted user code execution sandboxes (containers/VMs) and DAG workflow orchestration (Airflow-style multi-step dependencies).
  - Real-time log streaming from workers, complex calendar-holiday rules, and tenant billing.
  - Multi-region active-active job deduplication.

## Opening Prompt (Given Upfront)

Design a distributed job and cron scheduler that lets internal services schedule one-shot delayed tasks and recurring jobs and executes them reliably when they are due.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Execution model:** Tasks do not run arbitrary untrusted code in sandboxes. Workers dispatch HTTP/RPC calls or enqueue trigger messages with a job payload to registered internal target services.
  - **Delivery guarantee:** At-least-once execution with a unique `execution_id` (idempotency token) attached to each dispatch so downstream target services can deduplicate retries.
  - **Firing jitter & max task runtime:** <1s p99 trigger delay under normal load, with bounded lag during top-of-hour bursts. Typical task runtimes are a few seconds up to 15 minutes (per-job configurable timeout up to 1 hour max).
  - **Lifecycle management & history:** Yes, callers can cancel, pause, resume, or update pending jobs before execution, inspect current execution state (`scheduled -> leased -> running -> succeeded/failed/dead-lettered`), and query recent execution history (e.g., last 30 days).
  - **Retries, backoff, timeouts & DLQ:** Each job configures max retries (default 3-5), exponential backoff with jitter, and an execution timeout. Jobs that exceed max retries move to a dead-letter queue/state for operator inspection and manual replay.
  - **Recurring job misfire policy:** Support a configurable policy when a recurring job misses runs or is delayed (default: skip missed intervals or coalesce into one immediate run rather than triggering a storm of backlogged runs).
- **Scale, Traffic & Payload Numbers**
  - **Stored jobs:** 100M stored future one-shot and recurring job definitions (~1 KB metadata + payload per job -> ~100 GB active job store, plus execution history logs).
  - **Trigger rate:** ~5,000 executions/sec average, spiking to 50K job triggers/sec at top-of-minute and top-of-hour boundaries (`00:00:00`).
  - **Submission/mutation & read rate:** ~5K create/update/cancel API calls/sec average (~10K/sec peak); ~10K status/history read queries/sec average (~30K/sec peak).
  - **History volume:** 5,000 executions/sec * 86,400 s/day = ~432M execution records/day; 30-day retention -> ~13B records (~6.5 TB raw at ~500 bytes/record, ~2-3 TB compressed).
- **Non-Functional SLOs & Consistency**
  - **Trigger accuracy:** <1s p99 trigger jitter under normal load; bounded degradation under 50K/s top-of-hour spikes.
  - **Reliability & fault tolerance:** Survive scheduler node crashes and worker crashes without dropping due jobs or leaving jobs stuck in `leased`/`running` indefinitely.
  - **Multi-tenancy:** One noisy tenant scheduling millions of jobs or having a failing/slow downstream endpoint must not starve other tenants' due jobs.
  - **Consistency:** Strong consistency on job state transitions and lease claims so two scheduler instances do not concurrently dispatch the same execution under normal operation (with idempotency tokens defending against rare split-brain retries).
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Single cloud region across 3+ Availability Zones.
  - **Clients:** Internal microservices registering jobs via REST/gRPC APIs and exposing callback endpoints or consuming from worker dispatch queues.
  - **Out of scope:** Multi-step DAG dependencies, arbitrary code sandboxes, user-facing cron builder UI, and global timezone daylight-savings legal edge cases beyond standard IANA timezone library evaluation.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Relational DB (sharded SQL with `SELECT ... FOR UPDATE SKIP LOCKED` / CAS) vs. NoSQL time-bucketed store (e.g., DynamoDB/Cassandra) for durable jobs:** Ask how each handles scanning 100M jobs by `next_run_at`, atomic claiming, and hot-minute partition keys.
- **Direct DB polling by workers vs. two-tier architecture (durable job store + short-horizon in-memory/queue dispatch tier):** Ask how each behaves at 50K triggers/sec on `00:00:00` and during a scheduler crash.
- **Leader-assigned partition ownership vs. stateless competing scheduler pollers:** Ask how each avoids double-dispatch and handles scheduler failover latency.
- **Push dispatch from scheduler to worker vs. message queue + pull workers:** Ask how each provides backpressure, retries, and per-tenant isolation.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - Partitioning by Time & Hot Minutes (Wrench: Midnight `00:00:00` Spike):** "You have 100M stored jobs, and 2M tenants all scheduled daily reports for `00:00:00 UTC`. If your partition key is `minute_bucket`, every one of those jobs hits the exact same shard at midnight. How do you partition durable storage and preload due jobs without full-table scans or melting one hot shard?"
- **Probe 2 - Avoiding Double-Dispatch & Recurring Cron Atomicity:** "Three scheduler nodes wake up at the same second to claim due jobs. How do you ensure a job is claimed once, and for a recurring cron job, when do you compute and persist the *next* run timestamp so a crash never causes either a skipped recurrence or an infinite duplicate loop?"
- **Probe 3 - Worker Crashes & Lease Recovery (Wrench: Slow Worker vs. Dead Worker):** "A worker leases a job whose timeout is 10 minutes, then gets stuck in a 45-second GC pause (or loses network connectivity) while the job is actually still running downstream. How do heartbeats, visibility timeouts, and fencing tokens / `execution_id` prevent silent corruption or permanent stalls?"
- **Probe 4 - Retries, DLQ & Multi-Tenant Fairness (Wrench: Noisy Failing Tenant):** "Tenant A's target service goes down and 20K of its jobs begin timing out after 30 seconds and retrying. Walk through how your worker fleet, dispatch queues, circuit breakers, or per-tenant quotas prevent Tenant A from consuming every worker thread and delaying Tenant B's healthy jobs."

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "If 100M jobs sit in one table indexed only by `job_id`, how does a scheduler find the 50,000 jobs due in the next second without scanning the whole table?"
- **Level 2 (Constraint/Property):** "Most of the 100M jobs are not due for hours or days, while only the next few minutes of jobs need sub-second dispatch."
- **Level 3 (Conceptual Pivot):** "Separate the durable long-term job store (partitioned by time bucket + shard suffix to spread hot minutes) from a short-horizon dispatch queue/buffer that preloads upcoming jobs and tracks leased executions with expiring heartbeats."
- **Level 4 (Direct Rescue):** "Shard the durable job table by `(time_bucket, shard_id)` so top-of-hour jobs spread across shards; have partitioned scheduler feeders atomically claim due jobs into a short-horizon queue (updating `next_run_at` atomically for cron jobs); run isolated/quota-bounded worker pools using lease heartbeats + visibility timeouts + unique `execution_id` tokens, with exponential backoff and a DLQ after max retries."

## Optimal Clarifying Questions (Candidate Checklist)

- **Execution model and runtime bounds:** Do workers execute arbitrary untrusted code in sandboxes, or dispatch HTTP/RPC/queue triggers to internal services? What is the max task runtime? Default assumption: internal HTTP/RPC/queue dispatch (no untrusted sandboxes), typical runtime seconds to 15 min (max 1 hr timeout).
- **Delivery guarantees and recurring misfires:** Is at-least-once delivery with an idempotency token acceptable, and what should happen if a recurring cron job misses intervals during an outage? Default assumption: at-least-once with unique `execution_id`, configurable misfire policy (default coalesce/skip backlog).
- **Scale and burst shape:** How many stored jobs, what is the average vs. top-of-hour trigger QPS, and what history retention is needed? Default assumption: 100M stored jobs, 5K triggers/s avg spiking 10x to 50K/s at `00:00:00`, 30-day execution history.
- **Trigger accuracy and lifecycle operations:** What is the acceptable firing jitter, and must callers support cancel/pause/update of pending jobs? Default assumption: <1s p99 jitter under normal load, full cancel/pause/update support before execution.
- **Multi-tenancy and failure isolation:** Can one tenant's slow or failing downstream target starve other tenants' due jobs? Default assumption: strict multi-tenant fairness isolation with per-tenant quotas, retries, and DLQ.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS:**
  - Job mutations (create/update/cancel): 5K writes/s avg, 10K writes/s peak.
  - Job trigger dispatches: 5K executions/s avg, 50K triggers/s peak at top-of-minute / top-of-hour (`00:00:00`).
  - Status & history reads: 10K reads/s avg, 30K reads/s peak.
  - Execution-state writes (lease + finish + heartbeats): ~15K-20K state writes/s avg, ~150K/s peak.
- **Storage over 30-Day Retention:**
  - Active job definitions: 100M jobs * ~1 KB = ~100 GB logical (~300 GB at 3x replication).
  - Execution history: 5,000/s * 86,400 s/day = 432M records/day * 30 days = ~13B records. At ~500 B raw/record = ~6.5 TB raw (~2-3 TB compressed; ~7.5 TB replicated).
- **Bandwidth:**
  - API submission ingest: 5K/s * 1 KB = 5 MB/s avg (10 MB/s peak).
  - Dispatch traffic (feeders -> queue -> workers): 5K/s * 1 KB = 5 MB/s avg, 50K/s * 1 KB = 50 MB/s peak.
  - Execution history log ingest: 5K/s * 500 B = 2.5 MB/s avg (25 MB/s peak).
- **Hot Cache & Memory Estimate (Short-Horizon Dispatch Buffer):**
  - Preloading the next 5 minutes at average load: 5,000/s * 300 s = 1.5M jobs * 1 KB = ~1.5 GB RAM.
  - Preloading a heavy midnight `00:00:00` minute (e.g., 2M-3M jobs): ~2-3 GB RAM. A small sharded in-memory dispatch tier (32-64 GB RAM total) easily holds the hot scheduling horizon and active worker lease heartbeats.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core REST / gRPC APIs:**
  - `POST /v1/jobs` (`tenant_id, schedule_type, run_at | cron_expr, timezone, payload, callback_url, max_retries, timeout_s, idempotency_key`) -> `{job_id}`
  - `PATCH /v1/jobs/{job_id}` (pause, resume, update schedule) / `DELETE /v1/jobs/{job_id}` (cancel)
  - `GET /v1/jobs/{job_id}` and `GET /v1/jobs/{job_id}/executions?limit=50`
- **Storage Choices & Rationale:**
  - **Sharded Relational DB (e.g., PostgreSQL / CockroachDB) for durable jobs & active leases:** 100 GB fits easily across 8-16 shards and gives strong transactional state transitions (atomically advancing `next_run_at` for cron jobs and creating the `execution` row in one transaction).
  - **Separate Append-Only / Partitioned Time-Series or Wide-Column Store (e.g., daily-partitioned Postgres/Cassandra/ClickHouse) for 30-day execution history:** Decouples 432M/day historical logs from hot active scheduling tables and allows instant daily partition drops.
- **Tables, Keys & Sharding:**
  - `jobs`: Primary key `job_id` (UUID). Indexed and **sharded by `(time_bucket_minute, shard_id)`** where `shard_id = hash(job_id) % K` (e.g., K = 64) so 2M midnight jobs spread evenly across 64 shards instead of melting one hot shard. Secondary lookup index `(job_id -> current time_bucket, shard_id)` (or a `job_lookup` table sharded by `job_id`) handles fast O(1) cancels/updates.
  - `executions`: Primary key `execution_id` (globally unique idempotency token), columns `(job_id, tenant_id, scheduled_for, status, attempt, lease_owner, lease_expires_at, fencing_token)`. Secondary index `(status, lease_expires_at)` for fast expired-lease recovery and `(job_id, scheduled_for DESC)` for history queries.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Internal Services (Create/Cancel/Query)
                     |
                     v
            +----------------+
            |  API Gateway / | ---> Job Lookup + Sharded Job DB
            |  Job Service   |      sharded by (time_bucket, shard_id)
            +----------------+                     |
                                                   | preload due buckets
                                                   v (partitioned ownership)
                                          +-------------------+
                                          | Scheduler Feeders | (lease-owned shards)
                                          +-------------------+
                                                   | atomic claim + advance cron
                                                   v
                                          +-------------------+
                                          | Short-Horizon     | (per-tenant quotas /
                                          | Dispatch Queue    |  priority / fairness)
                                          +-------------------+
                                                   | pull + heartbeat
                                                   v
                                          +-------------------+
                                          | Worker Fleet      | ---> Target Services
                                          | (Timeout/Retry)   |      (with execution_id)
                                          +-------------------+
                                             |             |
                                             v             v
                                       Execution Log     Dead-Letter Queue (DLQ)
                                       (30-day store)    (operator replay)
```

- **Write / Schedule Path:**
  1. Client calls `POST /v1/jobs`. Job Service validates schedule/timezone, computes `next_run_at`, derives `(time_bucket, shard_id)`, and writes `jobs` + `job_lookup` transactionally.
  2. Cancellation (`DELETE /v1/jobs/{job_id}`) looks up `(time_bucket, shard_id)` and sets `status = CANCELED`. Workers also re-check `status` (or a canceled-job cache) before firing if already preloaded.
- **Trigger & Execution Path (Two-Tier Dispatch):**
  1. Each Scheduler Feeder owns a disjoint subset of `shard_id`s (via coordination leases, e.g., etcd/ZooKeeper) and preloads jobs due within the next 60 seconds in small batches.
  2. In one DB transaction per batch (using `SELECT ... FOR UPDATE SKIP LOCKED` or version CAS), the feeder creates an `executions` row (`status = QUEUED`, unique `execution_id`), and for recurring cron jobs **atomically computes and updates `next_run_at`** in the same transaction (preventing skipped recurrences or duplicate storms on crash).
  3. Feeder pushes `(execution_id, tenant_id, payload, callback_url)` to the short-horizon dispatch queue.
  4. Workers pull tasks respecting per-tenant concurrency limits, transition `executions` to `RUNNING` with a short lease (`lease_expires_at = now + 30s`) and monotonically increasing `fencing_token`, and renew heartbeats until completion.
  5. On timeout or retryable failure, worker schedules an exponential-backoff retry (`run_at = now + base * 2^attempt + jitter`); after `max_retries`, moves execution to DLQ. A background Lease Sweeper re-enqueues any `RUNNING` execution whose `lease_expires_at < now`.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Midnight `00:00:00` Hot-Minute Spike:** Partitioning solely by `minute_bucket` puts 2M midnight jobs on one shard. Compounding `(time_bucket, hash(job_id) % 64)` spreads every hot minute across 64 shards. Feeders preload upcoming buckets 30-60 seconds early into the short-horizon queue with per-second pacing/jitter where allowed, isolating the DB from the 50K/s burst.
- **Core Bottleneck 2 - Double-Dispatch Prevention & Cron Atomicity:** Partitioned feeder ownership avoids contention in steady state, while atomic DB CAS / `SKIP LOCKED` protects against brief lease overlap during failovers. Updating `jobs.next_run_at` and inserting `executions` in the **same ACID transaction** ensures a feeder crash never drops a future recurrence or fires the same interval twice. Passing `execution_id` as an idempotency key to downstream services absorbs rare at-least-once retries.
- **Core Bottleneck 3 - Worker Crashes & Multi-Tenant Fairness:** Short-TTL heartbeats (e.g., 30s lease even for 15-min jobs) detect dead workers in seconds instead of waiting 15 minutes, while a monotonic `fencing_token` rejects stale status writes from a GC-paused worker that wakes up late. Per-tenant virtual queues / weighted fair queuing, per-tenant in-flight worker caps, and downstream circuit breakers isolate a failing tenant from healthy tenants.
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design full Airflow-style DAG topological schedulers, container/microVM code execution sandboxes, custom distributed consensus engines for feeder leases, or multi-region active-active cron deduplication.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Separates the durable long-term job store from a short-horizon dispatch queue and shards durable jobs by `(time_bucket, shard_id)` to defeat top-of-hour hot shards.
  - Solves recurring cron atomicity (updating `next_run_at` + creating the execution record in one transaction) and distinguishes lease heartbeat timeout from total job timeout.
  - Explicitly includes `execution_id` idempotency tokens, exponential backoff with jitter, DLQ, and concrete multi-tenant isolation (per-tenant concurrency caps / circuit breakers).
- **Lean No Hire Signals:**
  - Polls a single unsharded table every second (`WHERE next_run_at <= NOW()`) without addressing 100M rows or the 50K/s midnight spike.
  - Lets workers hold DB transactions open during 15-minute executions or lacks a lease/sweeper mechanism for dead workers.
  - Ignores noisy-neighbor isolation or forgets how cancellations interact with preloaded/queued jobs.
