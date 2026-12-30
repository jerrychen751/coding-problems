# 09 - Web Crawler - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/09 - Web Crawler.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Discovering, fetching, parsing, and persisting public HTML web pages starting from seed URLs; enforcing `robots.txt` directives and per-host politeness limits; prioritizing high-value or frequently changing URLs over low-value links; deduplicating both URLs and near-duplicate page content; surviving malformed HTML, slow servers, and crawler traps; and supporting pluggable post-fetch processors (HTML parser, link extractor, language/spam filter).
- **Out of scope:** Building the downstream search inverted index, PageRank computation engine, or LLM training pipeline; full headless-browser JavaScript rendering for SPA web apps (mention as an optional specialized worker pool only); crawling behind login walls/CAPTCHAs; and indexing binary media files (images, video, PDFs).

## Opening Prompt (Given Upfront)

Design a distributed web crawler that continuously discovers, fetches, parses, and stores web pages at scale for a downstream search engine or data corpus while respecting host politeness rules.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Crawl scope and content types:** General-purpose public web crawl focused on HTML/text web pages (`text/html`) across the open internet (skip or ignore images, video, and large binary assets).
  - **Periodic re-crawling / freshness:** Yes. The crawler runs continuously and must re-crawl pages periodically to keep content fresh: frequently changing pages (news homepages) more often than static pages (old blog posts).
  - **Politeness, robots.txt, and crawl budgets:** Strictly required. Must parse and honor every host's `robots.txt` (`Disallow` rules and `Crawl-delay`), never hammer a single host with concurrent parallel bursts (default >= 1 second gap between requests to the same host if no `Crawl-delay` is set), and enforce per-host crawl budgets.
  - **JavaScript SPA rendering vs. static HTML:** Focus on static HTTP/HTTPS HTML fetching for the core 45-min design. Headless browser rendering for JS-heavy SPAs is out of scope for the baseline (candidates may note routing flagged JS domains to a separate low-throughput headless pool).
  - **Duplicate content and crawler traps:** Both are in scope. Must avoid re-fetching already-seen canonical URLs, detect duplicate or near-duplicate page content (e.g., mirrors or boilerplate clones), and defend against infinite crawler traps (dynamic calendars, session-ID URL loops, ultra-deep paths, massive HTML pages).
  - **Extensibility:** Post-fetch processing should support pluggable pipeline stages (HTML parser, link extractor, language/spam filter, custom content sinks).
- **Scale, Traffic & Payload Numbers**
  - **Crawl throughput:** 1B web pages/month (~400 pages/s avg, ~2,000 pages/s peak).
  - **Page size and bandwidth:** Average page size 500 KB (enforce a hard max page size cap of ~5-10 MB to avoid memory exhaustion) -> ~500 TB/month raw HTML (~6 PB/year if retained); ~200 MB/s (~1.6 Gbps) avg download bandwidth, ~1 GB/s (~8 Gbps) peak.
  - **URL universe:** Tens of billions of discovered URLs (~10B+ unique canonical URLs across ~100M+ distinct hostnames).
  - **Timeouts, HTTP errors, and retention:** Per-fetch connection/read timeout of ~10-15s (cap HTTP 3xx redirect chains at ~5 hops; treat 429/503 with exponential per-host backoff; cap 5xx retries at 3 attempts; mark 404/410 dead or long-backoff). Store raw HTML and parsed metadata in durable object/blob storage for downstream consumers (keep latest snapshot plus optional 12-month history).
- **Non-Functional SLOs & Consistency**
  - **Politeness guarantee:** Never issue concurrent requests to the same host/IP or violate its `robots.txt` delay; politeness is a hard invariant, even during peak crawl bursts.
  - **Robustness & availability:** Crawler pipeline must survive worker crashes, malformed HTML, hanging TCP sockets, DNS failures, and spider traps without stalling overall throughput.
  - **Consistency:** Eventual consistency is fine for URL-seen dedup (occasional tiny duplicate fetches on crash recovery are acceptable, though we want minimal wasted bandwidth); host politeness locks/queues must remain strict per assigned host partition.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Distributed fetch clusters deployed across a few cloud regions (e.g., US, EU, APAC) to reduce network RTT to global hosts, while partitioning domains cleanly so two regions never hit the same host simultaneously.
  - **Consumers:** Internal downstream search indexing and corpus ingestion pipelines reading persisted snapshots/events.
  - **Out of scope:** Search query serving, ranking algorithms, headless JS rendering farm internals, authentication/CAPTCHA bypassing, and binary media storage.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **URL Frontier architecture:** Single priority queue vs. two-tier Front Queues (priority) + Back Queues (per-host politeness) with host-to-queue routing -> Ask how a single priority queue fails politeness when 10,000 high-priority URLs all belong to `wikipedia.org`.
- **URL-seen deduplication store:** In-memory Bloom filter vs. sharded disk-backed key-value store (e.g., RocksDB) vs. hybrid Bloom filter + disk KV -> Ask about RAM sizing for 10B+ URLs, false positives skipping valid pages, and crash recovery.
- **Near-duplicate content detection:** Exact cryptographic hash (SHA-256) vs. locality-sensitive fingerprinting (SimHash / MinHash) -> Ask why exact hashing fails when two scraped mirrors differ only by an ad timestamp or footer.
- **Fetcher concurrency model:** Thread-per-request blocking I/O vs. asynchronous event-driven non-blocking I/O -> Ask how fetch workers stay saturated when 20% of remote websites take 10 seconds to respond.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **URL Frontier priority + politeness mechanics:** Probe how the frontier schedules high-priority URLs first while guaranteeing no two fetch workers hit the same host concurrently, and how it enforces each host's next-allowed fetch timestamp.
- **Wrench 1 - DNS bottleneck and hanging servers at 2K pages/s:** Standard OS DNS lookups block threads and take 50-200ms per host, while a set of malicious servers accept TCP connections and trickle 1 byte/second forever (slowloris/tarpit). Probe how they architect local caching DNS resolvers, per-host connection pooling, strict connect/read/total timeouts, and max response byte limits.
- **Wrench 2 - Infinite crawler trap and URL aliasing:** A site generates infinite URLs like `/calendar/2099/12/31/...` or appends random `?session_id=...` parameters to identical pages, flooding the frontier with millions of useless URLs. Probe URL canonicalization (sorting query params, stripping fragments/tracking params), max URL length/path depth limits, per-host URL caps, and near-duplicate content detection.
- **Adaptive recrawling and worker crash recovery:** Probe how the crawler decides when to recrawl a page based on past change frequency (ETag / `Last-Modified` / content-hash diff) and how frontier state checkpoints recover cleanly when a fetch or frontier node crashes.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace what happens if 50 fetch workers pull the top 50 URLs from a single global priority queue and all 50 point to the same news domain, or calculate RAM needed to store 10B raw URLs (~100 bytes each) in a plain hash set.
- **Level 2 (Constraint/Property):** Politeness requires serializing requests per hostname with a time gap, whereas throughput (2,000 pages/s) requires fetching thousands of different hosts in parallel without blocking on slow DNS or slow remote servers.
- **Level 3 (Conceptual Pivot):** Split the URL Frontier into Priority Front Queues (choosing *what* is important) and Per-Host Politeness Back Queues with a min-heap of next-fetch timestamps (enforcing *when* each host can be hit), backed by cached DNS/`robots.txt` and disk-backed URL/content dedup.
- **Level 4 (Direct Rescue):** Route canonicalized, deduped URLs through a Front-Queue (priority) -> Back-Queue (one host per queue, partitioned by host hash across frontier shards) scheduler; have async non-blocking fetch workers check local DNS and `robots.txt` caches with strict timeouts/size caps; emit fetched pages to pluggable parser/extractor/SimHash dedup stages; persist HTML to object storage and feed new/recrawl URLs back into the frontier.

## Optimal Clarifying Questions (Candidate Checklist)

1. **Crawl scope and JS rendering:** "Are we crawling static public HTML pages across the open web, or do we need full headless-browser JavaScript rendering and binary media indexing?" (Default to propose: public `text/html` pages via HTTP/HTTPS; headless JS rendering as an optional specialized pool, binary media and login walls out of scope.)
2. **Throughput, page size, and URL universe:** "How many pages/month should we fetch, what is the average/max page size, and how many unique URLs exist in the frontier?" (Default to propose: 1B pages/month -> ~400 pages/s avg / 2K peak, 500 KB avg / 5-10 MB hard cap, ~10B unique canonical URLs across ~100M hosts.)
3. **Politeness and `robots.txt` invariants:** "Are per-host politeness limits and `robots.txt` delays hard constraints even during peak bursts?" (Default to propose: hard invariant - never hit the same host concurrently, honor `Crawl-delay` or default >=1s gap.)
4. **Freshness and continuous recrawling:** "Is this a one-time snapshot crawl or a continuous crawler that re-fetches fast-changing pages more frequently?" (Default to propose: continuous adaptive recrawling based on historical change frequency / ETag / content hash.)
5. **Deduplication and crawler traps:** "Do we need near-duplicate page detection and defenses against infinite URL traps?" (Default to propose: yes - canonical URL dedup, SimHash near-duplicate detection, path-depth/URL-length caps, and per-host crawl budgets.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Crawl QPS:** 1B pages/month / 2,592,000 s/month = ~386 (~400 pages/s avg); at 5x peak = ~2,000 pages/s peak.
- **Download bandwidth:**
  - Average: 400 pages/s x 500 KB = ~200 MB/s (~1.6 Gbps).
  - Peak: 2,000 pages/s x 500 KB = ~1 GB/s (~8 Gbps).
- **Storage (HTML corpus):**
  - Monthly raw HTML: 1B pages x 500 KB = 500 TB/month -> 6 PB/year raw if 12-month history is retained (~1.5-2 PB/year after ~3-4x gzip/zstd HTML compression).
  - URL universe metadata: ~10B unique canonical URLs x ~100 B = ~1 TB raw strings (16-byte 128-bit URL hashes = ~160 GB).
- **Hot working-set RAM:**
  - URL-seen Bloom filter (10B URLs at 0.1% FPR = ~14.4 bits/key) -> ~18 GB RAM (~12 GB at 1% FPR), paired with sharded disk KV (RocksDB, ~160 GB hashes) to avoid false-positive drops.
  - Local `robots.txt` + DNS cache (~10M active hosts x ~2 KB) -> ~20 GB RAM distributed across frontier/fetch nodes.
- **Async fetcher concurrency:** At 2,000 pages/s peak and ~1-2s avg remote RTT (with tail up to 10-15s) -> ~4,000-8,000 concurrent in-flight connections -> handled cleanly by ~10-20 async non-blocking fetch workers (~500-1,000 concurrent sockets each).

### Core API & Data Model (Entities, Keys & Sharding)

- **Internal Pipeline Interfaces (Queue / RPC contracts):**
  - `Frontier.Enqueue(canonical_url, priority_score, next_fetch_ts)` (routed to the shard owning `hash(hostname)`).
  - `Frontier.LeaseNextUrl(worker_id) -> {url, host, etag?, last_modified?}` (returns only a URL whose host's `next_allowed_ts <= now` and marks host in-flight).
  - `Frontier.AckFetch(url, host, http_status, content_hash, new_crawl_delay_ms)` (releases host lock, sets `next_allowed_ts = now + delay`, schedules recrawl interval).
- **Storage choices & rationale:**
  - **URL Frontier (Front + Back Queues):** Sharded by `hash(hostname)` across dedicated Frontier nodes backed by durable disk queues (RocksDB/WAL) so 10B queued URLs do not exhaust RAM and survive node restarts cleanly.
  - **URL-Seen & Crawl Metadata Store:** Sharded RocksDB (with in-memory Bloom filter per shard) keyed on `url_hash` (128-bit), storing `{last_fetched_ts, etag, content_simhash, change_rate, next_recrawl_ts}`.
  - **Page Content Store:** Distributed Object Storage (S3/GCS) storing compressed HTML WARC-style batches (`{date}/{shard}/{batch_id}.warc.zst`) for cheap sequential reads by downstream search indexers, plus a SimHash near-duplicate index.
  - **DNS & `robots.txt` Cache:** Local in-process LRU + regional Redis cache (TTL 1-24h for `robots.txt`, honoring DNS record TTLs).
- **Sharding invariant (critical for politeness):** Partition **strictly by `hostname` (or resolved IP / eTLD+1)** across regional fetch clusters and frontier shards so exactly ONE frontier shard owns a host's politeness timer - making cross-node distributed locks unnecessary.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Seed URLs / Discovered Links]
               |
               v
  [URL Canonicalizer + Trap Filter + URL-Seen (Bloom + RocksDB)]
               |
               v
  +----------------------------------------------------------+
  | URL Frontier Shard (Partitioned by hash(hostname))       |
  |  [Front Queues (P0..Pk)] -> [Back-Queue Router (by host)]|
  |  [Back Queues (1 per host)] <-> [Min-Heap: next_fetch_ts]|
  +----------------------------------------------------------+
               | (Lease ready URL when now >= next_fetch_ts)
               v
  [Async Event-Driven Fetch Workers] <---> [Local DNS + robots.txt Cache]
               | (Streaming HTTP GET, <=10-15s timeout, <=10 MB cap)
               v
  [Fetched Page Queue (Kafka)]
               |
               v
  [Pluggable Processor Pipeline]
    +-> [HTML Parser & Link Extractor] --(new URLs)--> [Canonicalizer]
    +-> [SimHash Near-Dup Detector] --(if unique)--> [Compressed HTML Object Store]
    +-> [Adaptive Recrawl Scheduler] --(recrawl ts)--> [URL Frontier]
```

- **Crawl & scheduling path (Mercator-style Frontier):**
  1. **Front Queues (Priority):** Incoming canonicalized URLs enter one of `K` priority queues (e.g., news/high-PageRank in P0, deep blog pages in Pk). A biased selector pulls more frequently from higher-priority front queues.
  2. **Back Queues (Politeness):** Each back queue holds URLs for **one single hostname** (`host_to_queue` map). A **min-heap** tracks `(next_allowed_ts, back_queue_id)`. A fetch worker pops the heap's root only when `next_allowed_ts <= now`, guaranteeing zero concurrent hits to the same host.
  3. **Async Fetch:** Worker checks cached `robots.txt` (`Disallow` + `Crawl-delay`, fetching `/robots.txt` on miss) and local caching DNS resolver, then issues a non-blocking HTTP GET with `If-None-Match` (`ETag`) / `If-Modified-Since`, strict connect/read/total timeouts (10-15s), max redirect cap (5), and streaming byte cap (10 MB).
  4. **Ack & Re-schedule:** On completion (or 429/503 backoff), worker calls `AckFetch`, updating the host's `next_allowed_ts = now + max(1s, crawl_delay, 10x response_time)` and re-inserting the back queue into the min-heap.
  5. **Pluggable Post-Fetch Pipeline:** Raw HTML emits to Kafka; stateless parser workers extract text/links, compute 64-bit **SimHash** (checking Hamming distance <= 3 against recent fingerprints to drop near-duplicate mirrors), persist unique compressed snapshots to Object Storage, and feed canonicalized out-links back into URL-Seen -> Frontier.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - DNS stalls and slowloris/tarpit servers at 2K pages/s:** Blocking OS `getaddrinfo()` calls take 50-200ms and freeze worker threads, while hostile servers trickle 1 byte/second forever. Solve with (a) **asynchronous non-blocking I/O** (epoll/asyncio) + dedicated local caching DNS resolvers (UDP async DNS with positive/negative caching); (b) **three separate timeouts** (connect timeout ~3s, per-read idle timeout ~5s, total wall-clock timeout ~15s) plus a hard streaming byte cap (10 MB) that aborts mid-stream without buffering into RAM.
- **Core Bottleneck 2 - Infinite crawler traps and URL aliasing:** Dynamic calendars (`/cal/2099/12/31`), session IDs (`?jsessionid=...`), and sorted/unsorted query params generate infinite URLs. Defend in layers: (a) **URL canonicalization** (lowercase host, strip `#fragment`, drop known tracking/session params, sort remaining query params); (b) **structural caps** (max URL length ~2,048 chars, max path depth ~15 segments, detect repeating path tokens `/a/b/a/b/`); (c) **per-host crawl budget** (cap queued/fetched URLs per host per day); and (d) **SimHash content dedup** (detects when different URLs on the same host return identical boilerplate pages and throttles that pattern).
- **Core Bottleneck 3 - Adaptive recrawling and shard crash recovery:** Track each URL's `change_ratio` (did `content_hash` or `ETag` change on the last fetch?): halve the recrawl interval on changes (down to e.g. 15 min for news homepages) and double it on `304 Not Modified` / unchanged hash (up to 30 days for static pages). Checkpoint frontier RocksDB state + Kafka offsets periodically; on worker crash, in-flight host leases expire after a short lease TTL (e.g., 30s) so hosts never stay permanently locked.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not design the downstream inverted search index, PageRank MapReduce job, CAPTCHA solving/login crawling, or a full Chromium/Playwright headless rendering farm (mention routing flagged SPA domains to a separate low-QPS pool only).

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Designs the two-tier Mercator URL Frontier (Front Queues for priority + Back Queues per host with a min-heap for politeness) and partitions by hostname so no distributed per-host locks are needed.
  - Quantifies bandwidth (~1.6-8 Gbps), storage (~500 TB/mo raw), and URL-seen memory (Bloom filter + sharded disk KV for 10B URLs), and uses async non-blocking I/O + local caching DNS.
  - Concrete defenses for crawler traps (canonicalization, depth/host caps), slowloris tarpits (connect/read/total timeouts + streaming byte cap), near-duplicate HTML (SimHash), and adaptive recrawling.
- **Lean No Hire signals:**
  - Uses a single global FIFO/priority queue for all URLs (immediately hammers a single host with hundreds of concurrent requests and breaks politeness).
  - Stores 10B raw URL strings in an in-memory Python/Java HashSet (1 TB+ RAM blowup) or relies on exact SHA-256 hashing alone for near-duplicate pages.
  - Misses DNS bottlenecks, `robots.txt` caching, or crawler traps/tarpits when probed.
