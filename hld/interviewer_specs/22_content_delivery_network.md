# 22 - Content Delivery Network (CDN) - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Global edge caching and request routing to nearby Points of Presence (POPs), multi-tier cache fill and origin protection, intra-POP object distribution, dynamic API acceleration basics, and fast global cache invalidation (purge).
- **Out of scope:** Building custom BGP router hardware, full DDoS/WAF security rule engines, edge serverless compute runtimes, customer billing/metering pipelines, and video transcoding.

## Opening Prompt (Given Upfront)

Design a global content delivery network that serves web assets and API traffic with low latency from edge locations worldwide, and supports rapid cache invalidation when origin content changes.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Content types:** Primarily static assets (images, JS/CSS bundles, fonts, video segments) plus dynamic API acceleration (TLS termination and optimized backhaul to origin for uncacheable or short-TTL responses).
  - **Cache population:** Pull-based caching on cache miss is the default; origin owners do not need to pre-push every object to every edge before it is requested.
  - **Cache control:** Respect standard HTTP caching headers (`Cache-Control`, `ETag`, `Vary`) along with customer-configured TTL rules.
  - **Invalidation / purge:** Customers can trigger on-demand invalidation by exact URL or surrogate key / prefix tag when content changes before TTL expiry.
  - **Object sizes:** Range from a few KB (HTML, JS, API JSON) to tens of MB (video chunks, software binaries), with an average served response size of ~100 KB and max cacheable object size of 5 GB (served via byte-range requests).

- **Scale, Traffic & Payload Numbers**
  - **Global egress & request rate:** 30 Tbps sustained average egress (~37.5M req/s at 100 KB average) and 50 Tbps peak egress (~62.5M req/s peak) across the network.
  - **Edge footprint:** ~250 global POPs worldwide, ranging from small regional POPs (~5-10 edge nodes) to large metro POPs (~30-50 edge nodes), totaling ~5,000 edge nodes globally.
  - **Cache hit ratio target:** 90% to 98% edge hit ratio for static workloads (plan around 95% typical -> 5% miss rate) so origins are shielded from internet-scale traffic.
  - **Object catalog:** 10B distinct cached objects across 10,000+ customer origins; hot working set follows a strong power-law (Zipf) distribution where the top 5% of objects drive ~80-90% of requests.
  - **Purge rate:** ~2,000 invalidation commands/s average globally, with bursts up to 10,000 purges/s during major customer deployments.

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 30ms time-to-first-byte (TTFB) p99 for cache hits served from a nearby POP.
  - **Purge propagation:** Under 5s global purge propagation from customer API acceptance to enforcement across all 250 POPs.
  - **Consistency:** Eventual consistency across POPs; stale content may be served briefly during the <5s purge window or until TTL expiry.
  - **Availability & failure behavior:** 99.99% global serving availability; an individual POP outage must drain or reroute users to the next-closest healthy POP within seconds. If a customer origin times out or returns 5xx, serve stale cached content only when permitted by customer `stale-if-error` rules; otherwise return 502/504 without poisoning cache entries.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global user base across North America, Europe, Asia-Pacific, Latin America, and emerging regions; customer origins live in arbitrary clouds or private datacenters.
  - **Clients:** Web browsers, mobile apps, and streaming players over HTTPS (HTTP/2 and HTTP/3).
  - **Out of scope:** Full WAF/bot management, programmable edge workers, real-time customer billing analytics, and managing customer origin infrastructure.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **User-to-POP routing (Anycast vs. GeoDNS):** If the candidate asks how users find the nearest POP, bounce it back: ask what tradeoffs they see in failover speed, traffic steering granularity, and TCP/QUIC connection stability.
- **Intra-POP caching strategy (every edge server caches everything vs. partitioned/consistent hashing):** Ask how each option affects cache hit rate, memory/SSD utilization, and hot-object overload inside a 30-node POP.
- **Origin fill topology (direct edge-to-origin vs. tiered origin shielding):** Ask what happens to customer origins when 200 POPs experience a cold miss on the same asset at once, and what latency tradeoff intermediate tiers introduce.
- **Invalidation delivery (push fan-out vs. edge polling vs. versioned/epoch checks):** Ask how they balance the <5s global purge SLO, offline POP recovery, and wildcard/tag purges.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Global cache stampede after a purge or viral launch:** A major customer purges their homepage JS bundle right before a live event, and 200+ POPs receive millions of simultaneous requests for that URL. Walk through what happens inside a POP and between POPs and the origin, and how you prevent melting the customer origin.
- **Hot-key overload inside a partitioned POP:** Suppose you use consistent hashing across 30 servers inside a metro POP so objects are not duplicated 30x. Suddenly one 2 MB viral image receives 500 Gbps of traffic, saturating the single server that owns its hash slot. How do you handle it without losing memory efficiency for long-tail objects?
- **POP brownout and stuck purge delivery:** A regional POP loses connectivity to the control plane for 3 minutes while thousands of purges occur, then reconnects. Meanwhile another POP experiences high packet loss to one customer origin. How does routing shift traffic away from a degraded POP, and how do you avoid serving stale purged objects after reconnection?
- **Dynamic API acceleration:** A customer routes uncacheable checkout API calls through your CDN. Why would routing uncacheable traffic through edge POPs still reduce latency compared to direct-to-origin connections, and what extra infrastructure does that require?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** If every one of your 200+ POPs fetches a newly published file directly from the customer's origin on a cache miss, what happens to the origin during a traffic spike or right after a global purge?
- **Level 2 (Constraint/Property):** Think about two separate problems: avoiding redundant fetches within one POP (dozens of nodes) and avoiding redundant fetches across 200+ POPs worldwide. How can you collapse concurrent identical misses at both layers?
- **Level 3 (Conceptual Pivot):** Introduce a two-tier caching hierarchy (edge POPs -> regional origin-shield POPs -> origin) paired with request coalescing on in-flight misses and consistent hashing within each POP (with local hot-key replication).
- **Level 4 (Direct Rescue):** Route users to edge POPs via Anycast/GeoDNS, partition storage inside each POP with consistent hashing + bounded hot-object local caching, coalesce concurrent misses per key, place regional origin-shield tiers in front of origins, and push invalidations via a hierarchical pub-sub/control plane with versioned purge logs for reconnecting POPs.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before designing routing, cache tiers, or invalidation:

1. **Pull vs. push and content mix:** "Is caching primarily pull-on-miss for static assets (images, JS/CSS, video segments), and do we also need dynamic API acceleration for uncacheable traffic?"
   - *Optimal default to propose:* Pull-based static caching honoring HTTP `Cache-Control`/`ETag`/`Vary`, plus TLS termination and optimized backhaul for dynamic APIs.
2. **Egress scale, POP count, and object sizes:** "What global egress bandwidth, POP footprint, object catalog size, and target cache hit ratio should we design for?"
   - *Optimal default to propose:* 30 Tbps average / 50 Tbps peak across ~250 POPs, ~100 KB average object (range KB to 5 GB via range requests), 10B distinct objects, 95% edge hit ratio.
3. **Invalidation types and SLO:** "Do customers purge by exact URL only, or also by surrogate key / prefix tag, and how fast must purges take effect globally?"
   - *Optimal default to propose:* Exact URL and surrogate-key/tag purges, enforced across all POPs within <5s (eventual consistency).
4. **Latency and origin protection:** "What is the p99 TTFB target for cache hits, and how heavily must we shield customer origins during cold misses or post-purge traffic spikes?"
   - *Optimal default to propose:* <30ms p99 TTFB for cache hits; origins cannot survive 250 POPs simultaneously fetching the same cold object.
5. **Failure and stale-serving policy:** "When a POP degrades or a customer origin goes down, how fast should traffic fail over and may we serve stale content?"
   - *Optimal default to propose:* Automatic reroute away from unhealthy POPs within seconds; respect `stale-if-error`/`stale-while-revalidate` when configured.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Traffic & Request Rate:**
  - Sustained egress: `30 Tbps = 3.75 TB/s`. At `100 KB` average response -> `3.75 x 10^12 / 10^5 = 37.5M req/s` average.
  - Peak egress: `50 Tbps = 6.25 TB/s` -> `62.5M req/s` peak.
  - Average per POP (across `250` POPs): `120 Gbps` average, `200 Gbps` peak (large metro POPs handle 500 Gbps-2 Tbps; small POPs handle 10-50 Gbps).
  - Average per edge node (across `5,000` nodes): `6 Gbps` average, `10 Gbps` peak (comfortably inside 25-100 Gbps NICs).
- **Origin-Fill & Shield Traffic:**
  - At `95%` edge hit ratio (`5%` miss rate): edge misses equal `1.5 Tbps` (`1.875M req/s`) average and `2.5 Tbps` (`3.125M req/s`) peak.
  - Regional origin-shield tiers collapse cross-POP duplicate misses (typically 60-80% shield hit rate), cutting aggregate traffic reaching customer origins to `~0.3-0.6 Tbps` (`~375K-750K req/s` spread across 10,000+ origins).
- **Storage & Hot Cache Footprint:**
  - Full unique object catalog: `10B objects x 100 KB = 1 PB` total across all customers.
  - Hot working set (top 5% of objects serving 80-90% of traffic): `50 TB` logical.
  - Per metro POP (e.g., 40 edge nodes x 4 TB NVMe SSD + 128 GB RAM): `160 TB` NVMe cache + `5.12 TB` RAM cache per POP -> holds the entire 50 TB hot working set plus regional long-tail objects without duplicating objects across all 40 nodes.
- **Control-Plane Purge Bandwidth:**
  - `2,000 purges/s` average (`10,000/s` peak) x `~200 B` purge command = `0.4 MB/s` avg (`2 MB/s` peak) per POP -> `500 MB/s` (`4 Gbps`) peak fan-out across 250 POPs, easily handled by a hierarchical pub-sub tree.

### Core API & Data Model (Entities, Keys & Sharding)

- **Data Plane (Client & Origin HTTP/2 + HTTP/3 over QUIC):**
  - `GET /<path>` with `Host`, `Range`, `If-None-Match`, `Accept-Encoding` -> returns cached payload + `X-Cache: HIT|MISS`, `Age`, `ETag`.
  - Origin pull: persistent multiplexed HTTP/2 or HTTP/3 connection pools from shield POPs to customer origins.
- **Control Plane API (Customer Management & Purge):**
  - `POST /v1/zones/{zone_id}/purge` body `{ mode: "url" | "surrogate_key" | "prefix", targets: [...], soft_purge: bool }` -> returns `{ purge_id, accepted_at }`.
  - `PUT /v1/zones/{zone_id}/config` -> updates origin backends, TLS certs, default TTLs, and `Vary` normalization rules.
- **Cache Key & Storage Engine Layout (Per Edge Node):**
  - Canonical cache key: `hash(zone_id, normalized_host, path, sorted_query_params, vary_headers, chunk_index)` (large files split into fixed `1-4 MB` chunks so byte-range requests and partial caching work cleanly).
  - Two-tier local node storage: in-memory slab/LRU cache (RAM) for ultra-hot objects + append-only log-structured NVMe SSD cache (avoids filesystem inode overhead and write amplification) with an in-RAM compact hash index (`key_hash -> ssd_offset, size, expires_at, generation_epoch`).
  - Surrogate-key mapping: per-node compact inverted index or generation table (`surrogate_key -> invalidation_timestamp`). On read, an object is valid only if `object.cached_at > max(purge_ts[url], purge_ts[surrogate_key], purge_ts[prefix])` (O(1) soft invalidation without scanning billions of SSD keys!).
- **Control Plane Metadata DB:**
  - Regionally replicated SQL/distributed KV store for customer zone configs (`PK: zone_id`) and an append-only monotonic Purge Log (`PK: log_seq`, indexed by `zone_id` and `created_at`) so disconnected POPs can catch up on missed purges.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [End User] --Anycast BGP / GeoDNS--> [L4 Load Balancer (POP Edge)]
                                              |
                     +------------------------+------------------------+
                     | L7 Edge Proxy / Cache Nodes (Consistent Hash)   |
                     |  [Node 1: RAM+NVMe] <-> [Node 2] <-> [Node K]   |
                     +------------------------+------------------------+
                                              | Cache Miss (Coalesced)
                                              v
                                    [Regional Origin Shield POP]
                                      (2nd-tier cache + coalescer)
                                              | Shield Miss
                                              v
                                       [Customer Origin]

  [Customer Purge API] -> [Global Control Plane + Append-Only Purge Log]
                               | Hierarchical Pub-Sub Fan-Out (<5s)
                               v
                      [Regional Relay Brokers] -> [All 250 POPs]
```

- **Read / Cache-Miss Path:**
  1. Client resolves customer domain (CNAME to CDN) via GeoDNS or connects directly to an Anycast IP, landing at the lowest-latency healthy POP.
  2. POP L4 LB hashes the TCP/QUIC 5-tuple to an L7 edge proxy node, which terminates TLS locally (saving 1-2 RTTs vs. hitting a distant origin).
  3. L7 proxy normalizes the cache key and checks a small local hot-object RAM cache first; on miss, it routes internally inside the POP via consistent hashing to the owning cache node for that key.
  4. On HIT (and `cached_at > latest_purge_ts` and not expired): stream immediately from RAM/NVMe (`<30ms` p99 TTFB).
  5. On MISS: the owning cache node acquires an in-flight lock for that key (request coalescing / collapsed forwarding) so 10,000 concurrent requests inside the POP trigger only ONE upstream fetch to the regional Origin Shield POP.
  6. The Origin Shield repeats coalescing across all edge POPs in that region; only ONE request hits the Customer Origin, then streams back through Shield -> Edge -> all waiting clients simultaneously.
- **Invalidation (Purge) Path:**
  1. Customer calls `POST /purge` -> Control Plane authenticates, assigns a monotonic `purge_seq` + timestamp in the Purge Log, and returns `202 Accepted`.
  2. Control Plane pushes the purge event down a 2-level regional pub-sub fan-out tree to every POP's local Purge Agent (`<1-2s` typical, `<5s` p99).
  3. Each edge node records `purge_ts` in its in-memory invalidation map (and marks exact keys evicted) so subsequent reads immediately miss or revalidate without scanning NVMe.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Post-Purge Cache Stampede & Origin Protection:**
  - Combine three layers: (a) intra-POP request coalescing on the hash-owning node, (b) regional Origin Shield POPs that collapse misses across 250 edge POPs down to ~5-10 regional shields, and (c) optional `stale-while-revalidate` + origin circuit breakers/rate limits so a single origin never melts.
- **Core Bottleneck 2 - Hot-Key Overload Inside a Partitioned POP:**
  - Pure consistent hashing maximizes SSD capacity across 40 nodes in a metro POP, but one 500 Gbps viral asset saturates its single owner node. Fix with a two-layer intra-POP lookup: every L7 entry node keeps a tiny bounded in-RAM L1 hot-object cache (populated only when an object crosses a per-second hit threshold via Count-Min Sketch / TinyLFU) or replicates hot keys to `K` hash slots, eliminating single-node hot spots while keeping 99% of the catalog single-copy.
- **Core Bottleneck 3 - POP Brownouts, Dynamic API Acceleration & Disconnected Purge Recovery:**
  - Anycast BGP health checks automatically withdraw a failing POP's route in seconds (with GeoDNS steering for capacity/congestion balance across metros).
  - Reconnecting POPs compare their last applied `purge_seq` against the Control Plane's Purge Log; if the gap is too large, they advance a global generation floor (`min_valid_cached_at = now`) rather than risking stale purged content.
  - Dynamic API acceleration helps uncacheable traffic by terminating TCP/TLS at the nearby edge (10ms RTT instead of 150ms) and forwarding over pre-warmed, persistent, optimized private-backbone HTTP/2 pools to the origin.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design BGP routing protocol internals/ECMP hardware switches, custom QUIC congestion control algorithms, full WAF/DDoS scrubbing pipelines, or edge WebAssembly serverless runtimes. Mention Anycast/GeoDNS tradeoffs and focus depth on multi-tier caching, coalescing, intra-POP hot keys, and `<5s` purge propagation.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Explicitly combines intra-POP consistent hashing + hot-object L1 caching + request coalescing + regional Origin Shield tiers to protect origins during cold misses and post-purge stampedes.
  - Explains why surrogate-key/prefix purges use timestamp/epoch checks on read (O(1)) instead of scanning billions of SSD cache entries, and handles reconnecting POPs via a monotonic purge log.
  - Correctly explains why dynamic uncacheable traffic still benefits from edge TLS termination and persistent backhaul connection pooling.
  - Quantifies egress bandwidth (`30-50 Tbps`), origin miss volume (`5%`), and POP SSD/RAM sizing cleanly from the spec.
- **Lean No Hire / No Hire Signals:**
  - Every edge node caches everything independently (wasting 40x SSD capacity) OR uses consistent hashing with no answer for a viral hot key saturating one node.
  - Lets all 250 POPs hit the customer origin directly on a miss with no coalescing or origin shield.
  - Designs global purge as synchronous RPCs from the control plane to all 5,000 edge servers or scans every disk key on prefix purge.
  - Confuses bits and bytes (`30 Tbps` vs `30 TB/s`) or omits how stale traffic reroutes when a POP fails.
