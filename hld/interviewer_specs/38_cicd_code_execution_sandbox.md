# 38 - CI/CD Build and Code Execution Sandbox - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Job submission and scheduling queue, isolated multi-tenant sandbox execution with strict CPU/memory/disk/PID/network limits, warm sandbox pools for fast startup, real-time build/test log streaming, and build/dependency artifact caching.
- **Out of scope:** Git repository hosting and pull-request UI, complex DAG pipeline YAML editors with visual approvals, production deployment/Canary orchestration (CD rollouts), and billing/usage invoicing.

## Opening Prompt (Given Upfront)

Design a code execution and CI build platform that safely runs untrusted user code or repository test suites in isolated sandboxes and streams live output back to users.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - Two closely related workloads (ask/confirm which to focus on, or cover both cleanly): Online Judge untrusted code submissions run against hidden test cases (verdicts: `AC`, `WA`, `TLE`, `MLE`, `RE`, `CE`), and CI/CD commit build-and-test jobs triggered by git pushes across common languages (Python, C++, Java, Go, Node.js).
  - Security boundary: all submitted code is completely untrusted and potentially hostile (may attempt privilege escalation, kernel exploits, fork bombs, disk filling, crypto mining, or scanning internal cloud metadata/VPC networks).
  - Execution controls: strict per-job quotas for CPU cores/time, memory limit, ephemeral disk quota, max process/thread count, and wall-clock timeout; zero inbound/outbound internet access by default for Online Judge jobs, and restricted allowlisted dependency-proxy access only when configured for CI builds.
  - Real-time visibility: users can watch live stdout/stderr build logs while a job runs, download build artifacts/test reports afterward, and cancel an in-flight job.
  - Determinism & fairness: a crashing worker node should transparently re-queue and retry the job without leaving duplicate final verdicts, whereas a user code runtime failure or timeout must NOT be retried.
- **Scale, Traffic & Payload Numbers**
  - Concurrency & throughput: ~5,000-10,000 concurrent jobs average (~20M jobs/day mixed workload: e.g., ~200 Online Judge jobs/sec averaging 5s -> ~1,000 concurrent OJ runs, plus ~33 CI builds/sec averaging 120s -> ~4,000 concurrent CI builds); bursts up to 10,000 OJ submissions/sec at a coding-contest start -> up to 50,000 concurrent sandboxes at peak.
  - Job & resource profile: Online Judge jobs run 1-10 seconds (avg 5s; 1 vCPU, 512 MB RAM, 1 GB ephemeral disk, source payload < 100 KB, test case inputs up to tens of MB); CI build jobs run 30 seconds to 10 minutes (avg 2 min, hard max timeout 15 minutes; 2-4 vCPU, 4-8 GB RAM, 20 GB ephemeral disk; repo + dependency cache hundreds of MB to a few GB).
  - Log & artifact volume: Online Judge outputs ~20 KB avg; CI build logs ~500 KB avg (capped at 10-50 MB per job) plus ~5 MB build artifacts on ~20% of CI builds; retain logs and test artifacts for 30 days (~30-50 TB/month compressed).
- **Non-Functional SLOs & Consistency**
  - Startup latency: < 3 seconds p99 cold sandbox startup (time from worker dequeue to user code beginning execution; warm pooled sandboxes should start in < 500 ms).
  - Log streaming lag: < 1 second p95 from stdout write inside sandbox to user browser display.
  - Isolation & reliability: zero cross-tenant escape or noisy-neighbor CPU/memory starvation; 99.9% job completion availability; accurate state transitions (`queued -> running -> passed/failed/timed_out/canceled`) with no stuck zombie jobs.
- **Geography, Clients & Out-of-Scope Components**
  - Multi-AZ deployment inside 1-2 primary cloud regions; users connect from global web browsers or git webhook triggers.
  - Out of scope: source code hosting/Git server internals, IDE web editor, plagiarism detection, and production Kubernetes deployment pipelines.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Sandbox isolation runtime (lightweight microVMs like Firecracker vs. user-space kernel sandboxes like gVisor vs. hardened Linux containers with seccomp/AppArmor/namespaces):** If asked which isolation technology to use, reflect back: "How do those compare on kernel attack surface, cold-start latency (< 3s), memory overhead, and syscall compatibility for compilers, and which would you pick?"
- **Worker capacity strategy (warm pre-booted sandbox pool per language image vs. on-demand cold boot + autoscaling):** Ask how they handle sudden 50K contest bursts without paying for 50K idle workers all day.
- **Build & dependency caching (node-local SSD cache with sticky routing vs. distributed content-addressed object-store cache):** Ask how they prevent cross-tenant cache poisoning while speeding up repeat CI builds.
- **Log streaming path (pub-sub + WebSocket/SSE gateway vs. chunked append to object storage + client polling):** Ask how they support both live tailing during a 10-minute build and persistent post-build log viewing.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Malicious code escape and resource exhaustion attacks (Key Challenge: microVM/container isolation & cgroups):**
  - Probe: "A user submits code that spawns a fork bomb (`while(1) fork()`), allocates 50 GB of sparse memory, writes 100 GB of zeros to `/tmp`, and tries to `curl 169.254.169.254` to steal cloud IAM credentials. Walk through every defense layer that stops each attack and protects sibling jobs on the same host."
  - Signal: Enforces hardware/VM boundary (microVM or sandboxed kernel) rather than bare Docker alone; sets cgroup v2 `pids.max`, `memory.max` (swap disabled), `cpu.max`, read-only rootfs + quota-limited ephemeral disk, wall-clock watchdog outside the guest, and default-deny network namespace (no host bridge/metadata route, outbound CI deps only via authenticated egress proxy).
- **Contest-start thundering herd (Key Challenge: warm worker pools):**
  - Probe: "At 12:00:00 sharp, a global contest starts and 40,000 users submit Python and C++ solutions within 15 seconds. Booting fresh cloud VMs takes 45 seconds, and downloading 2 GB toolchain images saturates NAT bandwidth. How do you meet the < 3s startup SLO?"
  - Signal: Maintains pre-baked base snapshots/images on host NVMe (or lazy-loaded rootfs snapshots), keeps a dynamically sized warm pool of pre-booted idle sandboxes per popular language/runtime (using VM snapshot/restore for sub-second boot), queues excess bursts with fair per-user/per-tenant scheduling, and pre-warms fleet ahead of scheduled contests.
- **Noisy-neighbor cache poisoning and CI build speed (Key Challenge: artifact/build caching):**
  - Probe: "CI jobs spend 80% of their time downloading `node_modules` or rebuilding unchanged C++ objects. If you share a build cache across jobs to cut build time, how do you prevent Repo A from poisoning Repo B's dependencies or reading Repo B's secrets?"
  - Signal: Scopes cache keys strictly by `(tenant_id, repo_id, branch/trust_level, lockfile_hash)` (never sharing writable caches across tenants or allowing untrusted PR forks to overwrite `main`'s cache), uses content-addressed immutable cache entries with read-only mount/copy-on-write into the sandbox, and runs a separate trusted cache-proxy outside the untrusted sandbox.
- **Mid-job worker crash and zombie prevention (Wrench):**
  - Probe: "A bare-metal host running 80 active sandboxes loses power mid-execution. How does the scheduler detect those 80 dead jobs, avoid marking them as user runtime errors, and prevent duplicate execution if the host was merely network-partitioned?"
  - Signal: Uses worker leases/heartbeats with visibility timeouts + monotonic attempt IDs (`job_id`, `attempt_id`); only the current attempt ID is allowed to commit final state/artifacts, expired leases re-enqueue as infrastructure retries (capped), and partitioned workers self-terminate sandboxes upon losing coordinator heartbeat.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "If you run untrusted user code inside standard containers sharing the host Linux kernel, what happens when a user triggers a kernel exploit or fills host `/tmp`?"
- **Level 2 (Constraint/Property):** "Untrusted execution demands two separate guarantees: strong kernel/network isolation per job, and fast startup (< 3s) despite sudden 50K-job spikes. Why does booting a full cloud VM per job fail that second constraint?"
- **Level 3 (Conceptual Pivot):** "Separate the control plane (API, fair priority queue, job state DB, log broker) from a fleet of bare-metal/large host workers running lightweight microVMs or sandboxed kernels from a pre-warmed snapshot pool with strict cgroup/network limits."
- **Level 4 (Direct Rescue):** "Accept jobs via an API into a partitioned fair queue; assign them via leased worker claims to bare-metal hosts running Firecracker microVMs (or gVisor sandboxes) restored in < 1s from pre-baked language snapshots with cgroup CPU/RAM/PID/disk limits and zero direct VPC/internet access. Stream stdout chunks asynchronously through a pub-sub/WebSocket gateway while persisting logs and tenant-scoped caches to object storage."

## Optimal Clarifying Questions (Candidate Checklist)

- **Workload profile (Online Judge vs. CI builds):** "Are we primarily running short untrusted Online Judge submissions (1-10s), longer multi-minute CI repository builds (30s-15m), or both?" (Default to propose: support both profiles cleanly with separate resource/network classes.)
- **Threat model & network policy:** "Should we treat all submitted code as actively hostile (kernel exploits, fork bombs, SSRF to cloud metadata), and do jobs need internet access?" (Default to propose: fully hostile untrusted code; zero internet for OJ, allowlisted egress proxy only for CI dependency downloads.)
- **Scale & burstiness:** "What are average vs. peak concurrency, contest burst arrival rates, and startup latency SLOs?" (Default to propose: ~5K-10K concurrent avg, 50K concurrent peak from 10K jobs/sec contest bursts, < 3s cold start, < 500 ms warm start.)
- **Live log streaming & retention:** "Do users need real-time streaming stdout/stderr while jobs run, and how long must logs and artifacts be kept?" (Default to propose: < 1s live log streaming lag, 30-day retention for logs and artifacts.)
- **Failure & retry semantics:** "How should worker crashes vs. user code crashes/timeouts behave?" (Default to propose: worker infra crashes re-queue automatically with idempotent attempt fencing; user runtime errors/TLE/MLE never retry.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Throughput & Concurrency (Little's Law: `Concurrency = Rate * Avg Duration`):**
  - Average load (~20M jobs/day, ~233 jobs/sec):
    - OJ workload: ~200 jobs/sec * 5s avg = 1,000 concurrent sandboxes (~17.3M OJ runs/day).
    - CI workload: ~33 jobs/sec * 120s avg = 4,000 concurrent sandboxes (~2.85M CI builds/day).
    - Combined average: ~5,000 concurrent sandboxes (up to 10,000 during busy workday hours).
  - Peak contest burst: 10,000 OJ submissions/sec * 5s avg = **50,000 concurrent sandboxes**.
- **Compute Fleet & Warm Pool Sizing:**
  - Peak OJ burst (50,000 sandboxes * 1 vCPU, 512 MB RAM): 50,000 vCPUs + 25.6 TB RAM -> ~800 bare-metal hosts (64 vCPU / 128 GB RAM each, using spot/pre-warmed autoscaling pools for scheduled contests).
  - Steady CI fleet (4,000 sandboxes * 2 vCPU, 4 GB RAM): 8,000 vCPUs + 16 TB RAM -> ~150-250 bare-metal hosts.
  - Warm snapshot pool: keeping 5,000 pre-booted idle microVMs across top 5 languages (~50 MB RSS idle snapshot each) costs only **~250 GB RAM** fleet-wide while enabling < 500 ms startup.
- **Storage Over 30-Day Retention:**
  - Logs: (2.85M CI * 500 KB = 1.43 TB/day) + (17.3M OJ * 20 KB = 346 GB/day) = ~1.77 TB/day raw -> ~355 GB/day compressed (at 5x).
  - CI build artifacts (~20% of 2.85M CI builds * 5 MB): ~2.85 TB/day raw -> ~1.0 TB/day compressed.
  - Combined 30-day object storage: ~1.35 TB/day * 30 ~= **~40 TB/month** compressed.
  - Job metadata DB (30 days): 20M jobs/day * 30 = 600M rows * ~500 B = **~300 GB**.
- **Live Log Streaming Bandwidth:**
  - 5,000 avg concurrent jobs * ~4 KB/sec stdout = 20 MB/sec avg; 50,000 peak * 4 KB/sec = **200 MB/sec peak**.

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - `POST /v1/jobs` (`Idempotency-Key`, `{tenant_id, type: OJ|CI, runtime_image, source_ref_or_code, resource_limits, test_suite_id?, network_profile}`) -> `{job_id, status: QUEUED}`
  - `GET /v1/jobs/{job_id}` -> `{job_id, status, verdict, attempt_id, cpu_ms, peak_mem_kb, exit_code, artifact_urls[]}`
  - `POST /v1/jobs/{job_id}/cancel` -> signals assigned worker to terminate sandbox immediately
  - `GET /v1/jobs/{job_id}/logs/stream` (WebSocket / SSE) -> live sequence-numbered stdout/stderr chunks; falls back to S3 range reads after completion
- **Data Model & Storage Choices:**
  - **Job State DB (Sharded PostgreSQL / MySQL, sharded by `tenant_id` or `job_id`):**
    - `jobs`: PK `job_id` -> `tenant_id, type, runtime_image, status (QUEUED|RUNNING|PASSED|FAILED|TLE|MLE|RE|CE|CANCELED), current_attempt_id, worker_id, lease_expires_at, verdict_metrics_json, log_s3_key, created_at, finished_at`.
    - Secondary index on `(tenant_id, created_at DESC)` for job history; partial index on `(status, lease_expires_at) WHERE status = 'RUNNING'` for dead-worker lease recovery.
  - **Scheduling Queue (Partitioned Fair Queue: Kafka/SQS + per-tenant weighted fair scheduler or Redis Streams per runtime class):** Separates `oj-fast` and `ci-heavy` queues by `runtime_image` so warm worker pools pull matching jobs with zero image-pull delay, and enforces per-tenant/per-user concurrency fairness so one noisy tenant cannot starve a contest.
  - **Artifact, Log & Build Cache Store (S3/GCS + Host NVMe Read-Only Cache):**
    - Immutable content-addressed cache keys scoped strictly by `(tenant_id, repo_id, trust_level, lockfile_hash)` to prevent cross-tenant or untrusted-PR cache poisoning.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  Users / Contestants / Git Webhooks
       |  POST /v1/jobs                               ^  WS/SSE Live Logs
       v                                              |  (200 MB/s peak)
  +------------------+      Status/Verdict     +------+-----------+
  | Control Plane    |<----------------------->| Log Streaming    |
  | API + Job DB     |                         | Gateway (Pub/Sub)|
  +--------+---------+                         +------+-----------+
           | Enqueue (per runtime_image,              ^
           | fair per-tenant queue)                   | Chunked stdout/stderr
           v                                          |
  +--------+---------+                         +------+-----------+
  | Fair Scheduler / |  Leased Claim           | Bare-Metal Host  |
  | Queue Service    |------------------------>| Worker Agent     |
  +------------------+  (job_id, attempt_id)   | + Warm Pool of   |
                                               |   Firecracker    |
                                               |   MicroVMs       |
  +------------------+  Read-Only Cache /      |   (cgroups v2,   |
  | Trusted Egress & |<-- Allowlisted Deps ----|    no host net)  |
  | Cache Proxy      |    (CI only; OJ=NONE)   +------+-----------+
  +--------+---------+                                | Final Logs & Artifacts
           |                                          v
           +---------------------------------->+------------------+
                                               | Object Storage   |
                                               | (S3: 40 TB/mo)   |
                                               +------------------+
```

- **Job Execution Path (Write Path):**
  1. User or Git webhook calls `POST /v1/jobs`; Control Plane validates quotas, persists `jobs` row (`QUEUED`), uploads source/payload to S3 (or inline if < 100 KB), and pushes a task message onto the runtime-specific fair queue.
  2. A Bare-Metal Worker Agent with free capacity claims a task, receives a monotonic `attempt_id` and short lease (e.g., 30s heartbeat), and grabs a pre-booted **Firecracker microVM** (restored in < 200-500 ms from a local NVMe base language snapshot) from its warm pool.
  3. Worker Agent attaches a read-only base rootfs + quota-limited ephemeral block device (e.g., 1 GB for OJ, 20 GB for CI), injects source code + read-only test cases/cache snapshot via vsock/virtio, configures zero network for OJ (or routes CI traffic exclusively through an external allowlisted Egress/Cache Proxy with `169.254.169.254` and private VPC CIDRs blocked), and starts an external wall-clock + cgroup watchdog (`cpu.max`, `memory.max` with swap off, `pids.max`).
  4. Inside the microVM, code compiles and runs; the host-side agent reads stdout/stderr over virtio-serial, enforces log size caps, publishes chunks to the Log Streaming Pub/Sub (for < 1s browser display), and buffers chunks to S3.
  5. On exit (or watchdog kill -> `TLE`/`MLE`), the microVM is **immediately destroyed** (never reused for another job, preventing cross-job state leakage), final logs/artifacts flush to S3, and the worker executes a conditional state update (`WHERE job_id = :id AND current_attempt_id = :attempt`) to record the final verdict.
- **Log Viewing & Status Read Path:**
  1. While `status = RUNNING`, the browser subscribes via WebSocket/SSE to the Log Streaming Gateway, which replays buffered recent chunks and streams live stdout lines in < 1s p95.
  2. Once finished, log reads stream directly from compressed S3 objects (via pre-signed URLs or range reads).

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Defense-in-Depth Against Hostile Untrusted Code:** Plain Docker containers share the host Linux kernel, meaning one kernel syscall exploit compromises all sibling jobs on the host. Running every job inside a **Firecracker microVM** (hardware KVM virtualization with a dedicated guest kernel) or **gVisor** (user-space sentry kernel) isolates kernel exploits, while outer host cgroups v2 (`pids.max`, `memory.max` no-swap, `cpu.max`), fixed-size ephemeral loopback/thin-provisioned disks, an outer wall-clock watchdog, and default-deny network namespaces (no host bridge, zero route to `169.254.169.254` metadata) neutralize fork bombs, OOM/disk-fill bombs, and SSRF. Every microVM is strictly single-use and destroyed after one job.
- **Core Bottleneck 2 - Sub-Second Startup During 50K Contest Bursts:** Booting fresh cloud VMs takes 30-60s and pulling 2 GB images melts NAT gateways. Pre-baking language runtime images onto local host NVMe + restoring Firecracker microVMs from saved memory/CPU snapshots cuts cold start to < 500 ms. Pre-warming bare-metal capacity ahead of scheduled contests and using weighted fair queuing per tenant prevents one noisy user from monopolizing the fleet.
- **Core Bottleneck 3 - Tenant-Isolated Caching & Zombie-Job Recovery:** Sharing a writable CI cache lets an untrusted PR poison `main`'s dependencies. Always scope caches by `(tenant_id, repo_id, trust_level, lockfile_hash)` (untrusted PRs can read `main`'s immutable cache but write only to a PR-scoped key) and terminate cache I/O through a trusted host-side proxy outside the sandbox. For crashed or network-partitioned workers, lease timeouts re-enqueue the job with `attempt_id + 1` (infrastructure retry only, never retrying user errors/TLE); conditional DB writes reject late results from zombie attempts, and workers self-kill sandboxes if heartbeats fail.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Full Git server hosting, PR diff UI, or multi-stage DAG workflow YAML engines with manual approval gates.
  - Custom hypervisor/KVM kernel development, GPU sandbox scheduling, or production Kubernetes CD canary rollout orchestration.
  - Plagiarism detection AST pipelines or per-second cloud billing/invoicing engines.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Chooses strong kernel-level isolation (microVMs like Firecracker or gVisor) over plain shared-kernel Docker containers, destroys sandboxes after every single job, and systematically blocks fork bombs, disk fills, memory bombs, and cloud metadata (`169.254.169.254`) SSRF.
  - Uses Little's Law to size concurrency/fleet and solves the < 3s / < 500 ms startup SLO via local pre-baked snapshots + warm pre-booted sandbox pools + fair per-tenant queues.
  - Separates worker infrastructure crashes (lease timeout + monotonic `attempt_id` fencing + automatic retry) from user code failures (`WA`/`TLE`/`MLE`/`RE`, never retried).
  - Prevents CI cache poisoning via tenant/trust-level-scoped immutable caches and decouples live log streaming (pub-sub + WS/SSE) from durable S3 log persistence.
- **Lean No Hire signals:**
  - Runs untrusted user code directly via `subprocess` or plain unhardened Docker containers, or reuses a warm container across two different users' jobs.
  - Boots full EC2 VMs on demand per submission (45s+ startup) or pulls container images over the internet on every job.
  - Retries user `TLE`/runtime-error jobs as if they were worker crashes, or lacks fencing against partitioned zombie workers overwriting verdicts.
  - Lets untrusted sandboxes talk directly to the VPC/internal DB or share one global writable dependency cache across tenants.
