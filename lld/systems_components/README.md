# Systems Components Practice Bank

A focused collection of 40 common backend, infrastructure, and systems-programming components for hands-on low-level design practice. Unlike business-domain OOP problems (parking lot, hotel booking, chess), every entry here drills an infrastructure building block that shows up in backend, systems, and platform engineering interviews.

Twenty core components ship with ready-to-edit Python starter stubs under `exercises/` and black-box `unittest` suites under `tests/`. The remaining twenty are outlined in the catalog below as follow-on builds.

## Quick Start

- Pick a starter exercise under `exercises/todo_<slug>.py` and read the specification at the top of the file.
- Implement the public classes and methods without changing the public signatures, then remove the `todo_` prefix once done (the test suites pick up either name).
- Run the test suite for one exercise from anywhere in the repo:
  - `python3 lld/systems_components/run_tests.py lru_cache`
  - Or run directly with `unittest`: `python3 -m unittest lld/systems_components/tests/test_lru_cache.py -v`
- List all 20 starter exercises:
  - `python3 lld/systems_components/run_tests.py --list`
- Run every test suite at once:
  - `python3 lld/systems_components/run_tests.py`
- After passing the base tests, pick one or two follow-up extensions from the top of the exercise file and implement them.

## Related Existing Files in This Repo

- [146_lru_cache.py](../../leetcode/146_lru_cache.py) - LeetCode LRU cache solution (the exercise here upgrades it with `None` miss semantics, `peek`, `delete`, `resize`, and stats)
- [session_load_balancer.py](../session_load_balancer.py) - O(1) session-balanced server manager

## Practice Conventions

- Every time-dependent exercise accepts an injectable integer millisecond `clock` (`Callable[[], int] | None = None`) so tests run deterministically with no sleeps.
- Starter files contain only public types, exceptions, and method stubs (`raise NotImplementedError`) with no data-structure hints or spoilers.
- Test suites are black-box and depend only on the documented public API.

## 1. Caching and Memory Management

- [ ] **LRU Cache**
  - Tier: Core
  - Starter: [exercises/todo_lru_cache.py](exercises/todo_lru_cache.py) | [tests/test_lru_cache.py](tests/test_lru_cache.py)
  - What to build: Fixed-capacity cache supporting O(1) `get`, `peek`, `put`, `delete`, dynamic `resize`, and hit/miss/eviction statistics.
  - Key concepts: O(1) recency tracking, separating read-with-touch (`get`) from non-mutating inspection (`peek`), eviction accounting.
  - Follow-ups: Thread-safe locking or striped locks, byte-weight capacity limit instead of item count, optional eviction callback.

- [ ] **LFU Cache**
  - Tier: Core
  - Starter: [exercises/todo_lfu_cache.py](exercises/todo_lfu_cache.py) | [tests/test_lfu_cache.py](tests/test_lfu_cache.py)
  - What to build: Fixed-capacity cache evicting the least frequently used entry in O(1) time with LRU tie-breaking on equal frequency, plus `delete` and `get_frequency`.
  - Key concepts: Frequency bucket maintenance, minimum-frequency tracking across updates and deletes, O(1) tie-breaking.
  - Follow-ups: Frequency aging/decay (W-TinyLFU style) to avoid stale hot keys dominating forever, thread safety.

- [ ] **TTL Expiring Cache**
  - Tier: Core
  - Starter: [exercises/todo_ttl_cache.py](exercises/todo_ttl_cache.py) | [tests/test_ttl_cache.py](tests/test_ttl_cache.py)
  - What to build: Bounded cache with default and per-entry millisecond TTL, injectable clock, lazy expiration, `purge_expired`, `get_ttl_remaining_ms`, and LRU eviction among live entries.
  - Key concepts: Lazy vs active expiration, keeping capacity pressure from evicting live items when expired items occupy slots, deterministic clock injection.
  - Follow-ups: Sliding TTL (refresh expiry on read), background reaper thread with bounded work per sweep, timing-wheel expiration.

- [ ] **Singleflight / Request Coalescing Loader**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Concurrent loader `do(key, loader_fn)` that collapses simultaneous cache misses for the same key so only one upstream call runs while other callers await and share its result or exception.
  - Key concepts: Thundering-herd mitigation, per-key in-flight tracking, thread synchronization, cleanup on failure or cancellation.
  - Follow-ups: Caller-specific timeout without aborting the shared load for other waiters, `forget(key)` to allow a fresh attempt while an old call is slow.

- [ ] **Two-Tier Write-Through / Write-Back Cache**
  - Tier: Advanced
  - Starter: Catalog only
  - What to build: Fast bounded L1 cache backed by a slower L2 store supporting configurable write-through and write-back policies, dirty tracking, and explicit `flush`.
  - Key concepts: Cache coherence, dirty-entry eviction flushing, write coalescing, handling backing-store write failures without silent data loss.
  - Follow-ups: Read-through loader, asynchronous background flush worker with backpressure, crash durability notes.

## 2. Rate Limiting and Traffic Shaping

- [ ] **Token Bucket Rate Limiter**
  - Tier: Core
  - Starter: [exercises/todo_token_bucket_rate_limiter.py](exercises/todo_token_bucket_rate_limiter.py) | [tests/test_token_bucket_rate_limiter.py](tests/test_token_bucket_rate_limiter.py)
  - What to build: Per-key token bucket supporting continuous refill, burst capacity, weighted token costs, `get_available_tokens`, and `get_retry_after_ms`.
  - Key concepts: Lazy token refill arithmetic without background timers, burst allowance vs steady-state throughput, non-destructive rejection.
  - Follow-ups: Idle key eviction to bound memory, hierarchical limits (per-user plus global), atomic Redis Lua script equivalent.

- [ ] **Sliding Window Rate Limiter**
  - Tier: Core
  - Starter: [exercises/todo_sliding_window_rate_limiter.py](exercises/todo_sliding_window_rate_limiter.py) | [tests/test_sliding_window_rate_limiter.py](tests/test_sliding_window_rate_limiter.py)
  - What to build: Per-key exact sliding window log enforcing at most `requests_max` accepted requests over any rolling `window_ms` interval, with `get_remaining` and `get_retry_after_ms`.
  - Key concepts: Half-open time window boundaries, avoiding fixed-window boundary bursts, pruning expired timestamps.
  - Follow-ups: Approximate sliding window counter in O(1) memory per key, comparing memory and accuracy trade-offs against the exact log.

- [ ] **Leaky Bucket Request Shaper**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Bounded FIFO queue draining at a fixed constant output rate, smoothing bursty arrivals into steady downstream calls and rejecting overflow when full.
  - Key concepts: Traffic shaping vs traffic policing, queue-delay calculation, backpressure signaling.
  - Follow-ups: Priority queues per tenant, dynamic drain rate adjustment based on downstream latency.

- [ ] **Concurrency Limiter / Bulkhead**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Per-tenant or per-dependency in-flight limiter capping simultaneous active operations, with fail-fast rejection or bounded wait timeout.
  - Key concepts: Fault isolation (bulkhead pattern), semaphore accounting with guaranteed release via context manager, preventing slow dependencies from exhausting shared threads.
  - Follow-ups: Adaptive concurrency limits (Little's Law / Vegas-style RTT tracking), weighted permits per request cost.

## 3. Load Balancing, Routing, and Pooling

- [ ] **Load Balancer (Weighted Round-Robin, Least Connections, Health Checks)**
  - Tier: Core
  - Starter: [exercises/todo_load_balancer.py](exercises/todo_load_balancer.py) | [tests/test_load_balancer.py](tests/test_load_balancer.py)
  - What to build: Backend pool supporting add/remove, health toggling, graceful draining, active connection tracking (`acquire_backend` / `release_backend`), and switchable `WEIGHTED_ROUND_ROBIN` and `LEAST_CONNECTIONS` strategies.
  - Key concepts: Smooth vs classic weighted round-robin, weighted least-connections scoring, graceful drain vs hard removal.
  - Follow-ups: Power-of-two-choices random selection, passive health checks (eject backend after N consecutive errors), slow-start warm-up for newly added backends.

- [ ] **Consistent Hash Ring with Virtual Nodes**
  - Tier: Core
  - Starter: [exercises/todo_consistent_hash_ring.py](exercises/todo_consistent_hash_ring.py) | [tests/test_consistent_hash_ring.py](tests/test_consistent_hash_ring.py)
  - What to build: Deterministic hash ring supporting weighted virtual nodes, `add_node`, `remove_node`, `get_node`, and `get_nodes(key, count)` returning distinct physical replicas.
  - Key concepts: Minimizing key remapping on topology change, virtual nodes for uniform load distribution, replica placement across distinct physical hosts.
  - Follow-ups: Bounded-load consistent hashing (cap max load factor per node), rack/zone-aware replica placement, jump consistent hash comparison.

- [ ] **HTTP / URL Path Router**
  - Tier: Core
  - Starter: [exercises/todo_http_router.py](exercises/todo_http_router.py) | [tests/test_http_router.py](tests/test_http_router.py)
  - What to build: Method-aware path router supporting static segments, `:param` captures, trailing `*wildcard` catch-alls, conflict detection, and deterministic precedence (static > param > wildcard) with backtracking.
  - Key concepts: Prefix/segment tree matching, route ambiguity validation at registration time, backtracking when a static prefix has no deeper match.
  - Follow-ups: Path-compressed radix tree, middleware chains per prefix, regex-constrained parameters, `405 Method Not Allowed` with `Allow` header list.

- [ ] **Service Registry and Heartbeat Monitor**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: In-memory service discovery registry where instances register under a service name with metadata and TTL, renew via heartbeats, and expire automatically when heartbeats stop.
  - Key concepts: Lease-based liveness detection, separating registration metadata from live instance health, watch/subscription notifications on instance list changes.
  - Follow-ups: Tag/zone filtering on lookup, grace period / self-preservation mode when a large fraction of heartbeats vanish simultaneously.

- [ ] **Thread-Safe Connection Pool**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Bounded pool of reusable resources with lazy creation up to `size_max`, blocking `acquire(timeout_ms)`, `release`, health validation on borrow, broken-connection replacement, and idle eviction.
  - Key concepts: Resource lifecycle state machine, avoiding lock holds during slow connection creation, leak detection and safe shutdown.
  - Follow-ups: Minimum idle warm pool maintenance, max connection lifetime rotation, wait-queue fairness (FIFO vs LIFO for cache locality).

## 4. Resilience and Fault Tolerance

- [ ] **Circuit Breaker**
  - Tier: Core
  - Starter: [exercises/todo_circuit_breaker.py](exercises/todo_circuit_breaker.py) | [tests/test_circuit_breaker.py](tests/test_circuit_breaker.py)
  - What to build: Closed -> Open -> Half-Open state machine wrapping callables, tripping on consecutive failures, fast-failing with `CircuitOpenError` during cooldown, and probing recovery in `HALF_OPEN`.
  - Key concepts: State-transition invariants, fail-fast protection against cascading failures, deterministic clock-driven state transitions.
  - Follow-ups: Sliding-window failure-rate threshold instead of consecutive count, capped concurrent probes in `HALF_OPEN`, configurable ignored exceptions (e.g., 4xx client errors).

- [ ] **API Idempotency Key Store**
  - Tier: Core
  - Starter: [exercises/todo_idempotency_store.py](exercises/todo_idempotency_store.py) | [tests/test_idempotency_store.py](tests/test_idempotency_store.py)
  - What to build: Stripe-style idempotency tracker distinguishing new requests, in-progress duplicates, completed replays, payload-fingerprint conflicts, explicit failure release for safe retries, and TTL expiry.
  - Key concepts: Exactly-once request semantics over at-least-once networks, state machine (`IN_PROGRESS` -> `COMPLETED` or released on failure), payload mismatch protection.
  - Follow-ups: Thread-safe atomic claim-or-wait for concurrent identical retries, durable backing store integration, recovery of stuck `IN_PROGRESS` leases.

- [ ] **Retry Policy with Exponential Backoff, Jitter, and Retry Budget**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Configurable retry executor supporting retryable exception predicates, capped exponential backoff, full or decorrelated jitter, max elapsed deadline, and a rolling retry budget to prevent retry storms.
  - Key concepts: Avoiding synchronized retry thundering herds with jitter, separating transient vs permanent errors, global retry-ratio caps.
  - Follow-ups: Respecting server `Retry-After` hints, per-attempt timeout combined with overall request deadline.

- [ ] **Hierarchical Cancellation and Deadline Context**
  - Tier: Advanced
  - Starter: Catalog only
  - What to build: Composable cancellation tree (Go `context.Context` style) supporting child derivation, manual cancel, inherited earliest deadline, `is_cancelled()`, `get_error()`, and cancel callbacks.
  - Key concepts: Top-down cancellation propagation without leaking child references after completion, thread-safe callback registration, deadline inheritance.
  - Follow-ups: Waitable cancellation event integration with blocking queues and worker pools.

## 5. Messaging, Queues, and Scheduling

- [ ] **In-Memory Pub/Sub Message Broker**
  - Tier: Core
  - Starter: [exercises/todo_pub_sub_broker.py](exercises/todo_pub_sub_broker.py) | [tests/test_pub_sub_broker.py](tests/test_pub_sub_broker.py)
  - What to build: Topic broker supporting dot-separated hierarchies, single-segment `*` and trailing multi-segment `#` wildcards, ordered delivery, callback error isolation, and safe unsubscribe during delivery.
  - Key concepts: Topic pattern matching, fault isolation between independent subscribers, snapshot-safe iteration during callbacks.
  - Follow-ups: Consumer groups (each message delivered to one worker per group), bounded per-subscriber async delivery queues with drop/block overflow policies.

- [ ] **Delayed and Priority Task Scheduler**
  - Tier: Core
  - Starter: [exercises/todo_delayed_task_scheduler.py](exercises/todo_delayed_task_scheduler.py) | [tests/test_delayed_task_scheduler.py](tests/test_delayed_task_scheduler.py)
  - What to build: Deterministic scheduler supporting one-shot and recurring tasks, priority ordering, cancellation, `poll_due`, and `get_next_run_at_ms`.
  - Key concepts: Priority scheduling ordered by `(run_at_ms, priority, insertion_order)`, handling cancellation cleanly without corrupting size or next-run queries, fixed-delay recurring rescheduling.
  - Follow-ups: Fixed-rate vs fixed-delay recurring modes with catch-up policies, background dispatcher thread waking via `Condition.wait(timeout)`.

- [ ] **Task Queue with Visibility Timeout and Dead-Letter Queue**
  - Tier: Core
  - Starter: [exercises/todo_visibility_task_queue.py](exercises/todo_visibility_task_queue.py) | [tests/test_visibility_task_queue.py](tests/test_visibility_task_queue.py)
  - What to build: SQS-style work queue supporting `enqueue`, `lease(visibility_timeout_ms)` with unique lease tokens, `ack`, `nack`, automatic redelivery on lease expiration, and dead-letter routing once `attempts_max` is reached.
  - Key concepts: At-least-once delivery semantics, fencing stale worker acknowledgments via per-lease tokens, poison-pill isolation via dead-letter queues.
  - Follow-ups: `extend_lease` heartbeats for long-running jobs, per-message delivery delay, exponential backoff between retries.

- [ ] **Append-Only Partitioned Commit Log**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Kafka-style partitioned log supporting append with monotonic offsets, read from offset with max batch size, consumer-group offset commits, and retention truncation by size or age.
  - Key concepts: Sequential append logs, decoupling log retention from consumer read progress, partition key routing.
  - Follow-ups: Disk-backed segmented log files with sparse offset indexes, consumer group partition rebalancing.

- [ ] **Micro-Batcher / Write Coalescer**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Thread-safe batcher collecting individual requests and flushing them together via a batch callback whenever either `batch_size_max` items accumulate or `linger_ms` elapses, returning per-item futures.
  - Key concepts: Amortizing per-RPC or per-fsync overhead, dual trigger (count or timer), mapping batch responses back to individual callers.
  - Follow-ups: Byte-size flush threshold, bounded pending queue backpressure, graceful flush on shutdown.

## 6. Storage Engines and Indexing

- [ ] **Transactional In-Memory KV Store**
  - Tier: Core
  - Starter: [exercises/todo_transactional_kv_store.py](exercises/todo_transactional_kv_store.py) | [tests/test_transactional_kv_store.py](tests/test_transactional_kv_store.py)
  - What to build: Key-value store supporting `get`, `set`, `delete`, and arbitrarily nested `begin`, `commit`, and `rollback` transactions with deletion tombstones.
  - Key concepts: Layered overlay state, distinguishing absent keys from deleted tombstones inside a transaction, clean commit-to-parent merging.
  - Follow-ups: Named savepoints (`savepoint` / `rollback_to`), prefix or range scans across layered transactions, optimistic concurrency control across concurrent clients.

- [ ] **Crash-Recoverable KV Store with Write-Ahead Log**
  - Tier: Core
  - Starter: [exercises/todo_wal_kv_store.py](exercises/todo_wal_kv_store.py) | [tests/test_wal_kv_store.py](tests/test_wal_kv_store.py)
  - What to build: File-backed key-value store that durably appends `set` and `delete` operations to a WAL, recovers state on reopen while tolerating a truncated trailing record, and supports atomic `compact()`.
  - Key concepts: Append-only durability, safe record framing for arbitrary UTF-8 payloads, torn-write recovery, atomic file replacement for log compaction.
  - Follow-ups: CRC32 checksums per record to detect mid-file corruption, group commit batching, periodic checkpoint files plus WAL truncation.

- [ ] **In-Memory Inverted Index and Search Engine**
  - Tier: Core
  - Starter: [exercises/todo_inverted_index.py](exercises/todo_inverted_index.py) | [tests/test_inverted_index.py](tests/test_inverted_index.py)
  - What to build: Full-text search index supporting document add/update/delete, boolean `search_all` (AND) and `search_any` (OR), exact consecutive `search_phrase`, and TF-IDF `search_ranked`.
  - Key concepts: Positional postings lists, clean incremental re-indexing on document update/delete, phrase intersection, TF-IDF scoring.
  - Follow-ups: BM25 ranking, prefix/fuzzy query support, stop-word filtering and stemming, pagination cursors.

- [ ] **Mini LSM-Tree Storage Engine**
  - Tier: Advanced
  - Starter: Catalog only
  - What to build: Storage engine with a sorted in-memory MemTable that flushes into immutable sorted SSTable files on disk, tombstones for deletes, point lookups across levels, range scans, and merge compaction.
  - Key concepts: Write-optimized storage architecture, sorted run merging, tombstone cleanup rules during compaction, read amplification mitigation with sparse indexes and Bloom filters.
  - Follow-ups: Size-tiered vs leveled compaction, WAL pairing for MemTable durability, block cache.

- [ ] **MVCC In-Memory Store (Snapshot Isolation)**
  - Tier: Advanced
  - Starter: Catalog only
  - What to build: Multi-version key-value store where each transaction reads a consistent snapshot as of its start version, sees its own writes, and enforces first-committer-wins write-write conflict detection on commit.
  - Key concepts: Version chains per key, non-blocking snapshot reads alongside writers, conflict detection, garbage collection of unreachable old versions.
  - Follow-ups: Detecting write skew (Serializable Snapshot Isolation), range-read snapshot scans.

- [ ] **In-Memory Virtual File System (VFS)**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Hierarchical directory and file tree supporting normalized paths (`.`, `..`), `mkdir`, `ls`, `read_file`, `write_file`, `delete`, `move`, and recursive directory size tracking.
  - Key concepts: Tree inode vs directory entry separation, path resolution edge cases, atomic move/rename validation (preventing moving a directory into its own subtree).
  - Follow-ups: Hard links and symlinks (with cycle detection), per-user POSIX-style permissions, disk quota enforcement.

## 7. Concurrency and Synchronization

- [ ] **Thread-Safe Bounded Blocking Queue**
  - Tier: Core
  - Starter: [exercises/todo_bounded_blocking_queue.py](exercises/todo_bounded_blocking_queue.py) | [tests/test_bounded_blocking_queue.py](tests/test_bounded_blocking_queue.py)
  - What to build: Fixed-capacity FIFO queue with blocking `put(item, timeout_ms)` and `get(timeout_ms)` plus graceful `close()` that wakes waiters and lets consumers drain buffered items.
  - Key concepts: Condition-variable `while` predicate loops (spurious wakeup safety), deadline computation across waits, clean producer/consumer shutdown signaling.
  - Follow-ups: Separate `not_full` and `not_empty` condition variables, batch `put_many` / `get_many`, priority blocking queue.

- [ ] **Fixed Thread Pool with Futures**
  - Tier: Core
  - Starter: [exercises/todo_thread_pool.py](exercises/todo_thread_pool.py) | [tests/test_thread_pool.py](tests/test_thread_pool.py)
  - What to build: Fixed-size worker pool supporting `submit(fn, *args, **kwargs)` returning a `TaskFuture` with `is_done` and `get_result(timeout_ms)`, optional bounded queue backpressure, exception propagation, and `shutdown(wait=True)`.
  - Key concepts: Decoupling task submission from execution, future state machine and synchronization, isolating worker threads from task exceptions, graceful drain on shutdown.
  - Follow-ups: Task cancellation before start, `shutdown(cancel_pending=True)`, dynamic worker scaling between `workers_min` and `workers_max` with idle timeout.

- [ ] **Fair / Writer-Preference Read-Write Lock**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Read-write lock allowing multiple concurrent readers or one exclusive writer, blocking newly arriving readers whenever a writer is waiting so writers cannot starve, exposed via `read_lock()` and `write_lock()` context managers.
  - Key concepts: Preventing writer starvation, reader/writer state invariants under a single monitor lock, safe release on exceptions.
  - Follow-ups: Strict FIFO queue fairness across readers and writers, upgradeable read locks without deadlock, lock acquisition timeouts.

- [ ] **Reusable Barrier and Weighted Fair Semaphore**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: (a) A cyclic N-thread barrier supporting multiple generations safely without race-through; (b) a weighted semaphore granting `k` permits in FIFO waiter order so large requests cannot starve behind small ones.
  - Key concepts: Generation counters for reusable barriers, FIFO waiter queues to prevent starvation, timeout and cancellation cleanup for queued waiters.
  - Follow-ups: Broken-barrier exception propagation when one participant times out or aborts.

- [ ] **Striped Concurrent Hash Map**
  - Tier: Advanced
  - Starter: Catalog only
  - What to build: Thread-safe hash map partitioned into `N` independently locked stripes supporting `get`, `put`, `delete`, atomic `compute_if_absent(key, factory)`, and consistent `snapshot()`.
  - Key concepts: Lock striping for reduced contention, avoiding deadlocks via canonical stripe lock ordering during global operations (resize/snapshot), preventing re-entrant lock issues in user callbacks.
  - Follow-ups: Per-stripe dynamic resizing without stopping unrelated stripes, lock-free reads via immutable bucket copies.

## 8. Distributed Coordination, Observability, and Probabilistic Structures

- [ ] **Distributed Lease / Lock Manager with Fencing Tokens**
  - Tier: Core
  - Starter: [exercises/todo_lease_lock_manager.py](exercises/todo_lease_lock_manager.py) | [tests/test_lease_lock_manager.py](tests/test_lease_lock_manager.py)
  - What to build: Exclusive resource lease coordinator supporting `acquire`, `renew`, `release`, `is_valid_token`, and `get_highest_token`, issuing strictly increasing per-resource fencing tokens across acquisitions.
  - Key concepts: Time-bounded leases vs permanent locks, fencing tokens to defend storage systems against paused/stale lock holders, non-reentrant renewal semantics.
  - Follow-ups: Thread-safe coordination, watch notifications when a resource becomes free, multi-resource lock acquisition with deadlock-free ordering.

- [ ] **DAG Workflow Executor**
  - Tier: Core
  - Starter: [exercises/todo_dag_task_executor.py](exercises/todo_dag_task_executor.py) | [tests/test_dag_task_executor.py](tests/test_dag_task_executor.py)
  - What to build: Dependency-graph task runner that validates missing dependencies and cycles upfront, passes dependency outputs into each task, runs independent ready tasks concurrently up to `workers_max`, and halts downstream execution on failure.
  - Key concepts: Topological dependency tracking (in-degree readiness), upfront graph validation, parallel fan-out / fan-in execution, error propagation and cancellation.
  - Follow-ups: Per-task retries and timeouts, conditional/optional branches, caching/memoizing completed node outputs across reruns.

- [ ] **Bloom Filter (and Counting Bloom Filter)**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Space-efficient probabilistic set with factory sizing `from_error_rate(items_expected, false_positive_rate)`, `add`, `contains`, `union`, and optional counting variant supporting `remove`.
  - Key concepts: Optimal bit-array length `m` and hash count `k`, Kirsch-Mitzenmacher double hashing (`h1 + i * h2`), zero false negatives with bounded false positives.
  - Follow-ups: Scalable Bloom filter that appends larger slices as capacity grows, Cuckoo filter comparison.

- [ ] **Rolling Time-Series Metrics Aggregator**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Metrics collector supporting counters, gauges, and latency observations over a configurable rolling time window, querying totals, rates, and approximate p50/p95/p99 percentiles by metric name and label set.
  - Key concepts: Ring-buffered time buckets for O(1) window rollover, label-set indexing, reservoir sampling or histogram bucket interpolation for percentiles.
  - Follow-ups: HDR histogram for bounded relative error across wide latency ranges, periodic snapshot export.

- [ ] **Feature Flag and Percentage Rollout Engine**
  - Tier: Intermediate
  - Starter: Catalog only
  - What to build: Flag evaluator supporting kill switches, explicit user allow/deny overrides, attribute targeting rules, and deterministic sticky percentage rollouts hashed by `(flag_key, user_id)`.
  - Key concepts: Deterministic hash bucketing (avoiding correlation across independent flags via per-flag salt), rule evaluation order, safe fallback defaults on invalid context.
  - Follow-ups: Multi-variant A/B/n experiments with weighted splits, atomic config hot-reload with versioned snapshots.

- [ ] **Memory Allocator Simulation (Free-List / Buddy Allocator)**
  - Tier: Advanced
  - Starter: Catalog only
  - What to build: Byte-buffer heap manager implementing `allocate(size_bytes)` and `free(offset)` with block splitting, adjacent free-block coalescing, alignment, and fragmentation metrics.
  - Key concepts: Explicit free lists (first-fit / best-fit / segregated size classes) or power-of-two buddy splitting, boundary tags for O(1) coalescing, internal vs external fragmentation.
  - Follow-ups: `reallocate(offset, size_new)` with in-place growth when the next block is free, double-free detection.
