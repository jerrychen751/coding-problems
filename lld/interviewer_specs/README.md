# LLD Interviewer Specs

This folder holds private mock-interviewer specs for Low-Level Design (LLD) rounds, kept separate from starter code and tests under `../systems/`, `../projects/`, and `../components/` so prompts stay spoiler-free.

Every spec file combines two private sections:

- **Turn-1 opening prompt and predetermined clarifications:** passive answers released strictly when the candidate asks the corresponding question, plus mid-round wrenches and a 4-rung hint ladder.
- **45-to-60-minute ground-truth design/solution and optimal clarifying checklist:** realistic interview-scope reference designs, core workflows, tradeoffs, and high-signal clarifying questions (replacing the removed `lld/solutions/` and `lld/class_diagrams/` folders).

## How Interviewers Use This Folder

- Before Turn 1 of any LLD mock interview (see [MOCK_INTERVIEWER.md](../../MOCK_INTERVIEWER.md)), load the matching spec silently as your private reference.
- Never show, open, quote, cite, or reveal either section of a spec file to the candidate during the round.
- Deliver only the upfront opening prompt on Turn 1. Release predetermined clarifications strictly when asked, bounce design choices back to the candidate, and use the ground-truth section only for active probing and post-interview grading.

## Subfolder Mapping

- `systems/` (34 specs) -> single-file LLD starters and solutions under `../systems/` (`<slug>.py` or `todo_<slug>.py`).
- `projects/` (1 spec) -> multi-file LLD projects under `../projects/` (such as `../projects/procurement_form/`).
- `components/` (40 specs) -> 20 map to coded exercises under `../components/` (`todo_<slug>.py` or `<slug>.py`, with co-located `test_<slug>.py` suites run via `python3 -m lld.components.test_<slug>` or `python3 lld/components/run_tests.py <slug>`) and 20 map to catalog-only entries in `../components/README.md`.

## Index (75 Specs)

### Single-File Systems (`systems/`, 34)

- [Airline Management System](systems/airline_management.md)
- [ATM System](systems/atm.md)
- [Online Auction System](systems/auction.md)
- [Car Rental System](systems/car_rental.md)
- [Chess Game](systems/chess.md)
- [Coffee Vending Machine](systems/coffee_vending_machine.md)
- [Concert Ticket Booking System](systems/concert_booking.md)
- [University Course Registration System](systems/course_registration.md)
- [Cricket Information System (CricInfo)](systems/cricket_info.md)
- [Digital Wallet Service](systems/digital_wallet.md)
- [Online Shopping System (E-Commerce Store)](systems/ecommerce_store.md)
- [Elevator System](systems/elevator_system.md)
- [Expense Sharing System (Splitwise)](systems/expense_sharing.md)
- [Online Food Delivery Service (Swiggy / DoorDash)](systems/food_delivery.md)
- [Hotel Management System](systems/hotel_management.md)
- [Library Management System](systems/library_management.md)
- [Logging Framework](systems/logging_framework.md)
- [Movie Ticket Booking System (BookMyShow)](systems/movie_booking.md)
- [Online Music Streaming Service (Spotify)](systems/music_streaming.md)
- [Parking Lot](systems/parking_lot.md)
- [Professional Network (LinkedIn)](systems/professional_network.md)
- [Restaurant Management System](systems/restaurant_management.md)
- [Ride-Sharing Service (Uber)](systems/ride_sharing.md)
- [Session Load Balancer](systems/session_load_balancer.md)
- [Snake and Ladder Game](systems/snake_and_ladder.md)
- [Social Network (Facebook)](systems/social_network.md)
- [Splitwise (Expense Sharing)](systems/splitwise.md)
- [Stack Overflow](systems/stack_overflow.md)
- [Online Stock Brokerage System](systems/stock_brokerage.md)
- [Task Management System](systems/task_manager.md)
- [Tic-Tac-Toe Game](systems/tic_tac_toe.md)
- [Ticket Reservation Component](systems/ticket_reservation.md)
- [Traffic Signal Control System](systems/traffic_signal.md)
- [Vending Machine](systems/vending_machine.md)

### Multi-File Projects (`projects/`, 1)

- [Procurement Form System](projects/procurement_form.md)

### Systems Components (`components/`, 40)

- [Reusable Barrier and Weighted Fair Semaphore](components/barrier_weighted_semaphore.md)
- [Bloom Filter (and Counting Bloom Filter)](components/bloom_filter.md)
- [Thread-Safe Bounded Blocking Queue](components/bounded_blocking_queue.md)
- [Hierarchical Cancellation and Deadline Context](components/cancellation_context.md)
- [Circuit Breaker](components/circuit_breaker.md)
- [Concurrency Limiter / Bulkhead](components/concurrency_limiter_bulkhead.md)
- [Thread-Safe Connection Pool](components/connection_pool.md)
- [Consistent Hash Ring](components/consistent_hash_ring.md)
- [DAG Workflow Executor](components/dag_task_executor.md)
- [Delayed and Priority Task Scheduler](components/delayed_task_scheduler.md)
- [Fair / Writer-Preference Read-Write Lock](components/fair_rw_lock.md)
- [Feature Flag and Percentage Rollout Engine](components/feature_flag_engine.md)
- [HTTP / URL Path Router](components/http_router.md)
- [API Idempotency Key Store](components/idempotency_store.md)
- [In-Memory Inverted Index and Search Engine](components/inverted_index.md)
- [Leaky Bucket Request Shaper](components/leaky_bucket_shaper.md)
- [Distributed Lease / Lock Manager with Fencing Tokens](components/lease_lock_manager.md)
- [LFU Cache](components/lfu_cache.md)
- [Load Balancer](components/load_balancer.md)
- [LRU Cache](components/lru_cache.md)
- [Memory Allocator Simulation (Free-List / Buddy Allocator)](components/memory_allocator.md)
- [Micro-Batcher / Write Coalescer](components/micro_batcher.md)
- [Mini LSM-Tree Storage Engine](components/mini_lsm_tree.md)
- [MVCC In-Memory Store (Snapshot Isolation)](components/mvcc_store.md)
- [Append-Only Partitioned Commit Log](components/partitioned_commit_log.md)
- [In-Memory Pub/Sub Message Broker](components/pub_sub_broker.md)
- [Retry Policy with Exponential Backoff, Jitter, and Retry Budget](components/retry_policy_budget.md)
- [Rolling Time-Series Metrics Aggregator](components/rolling_metrics_aggregator.md)
- [Service Registry and Heartbeat Monitor](components/service_registry.md)
- [Singleflight / Request Coalescing Loader](components/singleflight_loader.md)
- [Sliding Window Rate Limiter](components/sliding_window_rate_limiter.md)
- [Striped Concurrent Hash Map](components/striped_concurrent_hashmap.md)
- [Fixed Thread Pool with Futures](components/thread_pool.md)
- [Token Bucket Rate Limiter](components/token_bucket_rate_limiter.md)
- [Transactional In-Memory Key-Value Store](components/transactional_kv_store.md)
- [TTL Expiring Cache](components/ttl_cache.md)
- [Two-Tier Write-Through / Write-Back Cache](components/two_tier_cache.md)
- [In-Memory Virtual File System (VFS)](components/virtual_file_system.md)
- [Visibility Timeout Task Queue with Dead-Letter Queue](components/visibility_task_queue.md)
- [Crash-Recoverable Key-Value Store with Write-Ahead Log (WAL)](components/wal_kv_store.md)
