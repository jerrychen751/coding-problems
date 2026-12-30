# 25 - Photo Sharing and Image Pipeline - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** End-to-end photo upload flow, durable storage of originals and derived image variants, multi-size WebP/AVIF transformation across mobile viewports, EXIF privacy stripping, automated content moderation gating, and low-latency global image serving.
- **Out of scope:** Social graph, home feed ranking, comments/likes/messaging, video transcoding, full photo editing filters/stickers on the client, and ML model training for moderation classifiers.

## Opening Prompt (Given Upfront)

Design a photo sharing and image delivery pipeline that lets users upload photos and serves optimized images across different mobile and web viewports at global scale.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Core flows:** Users upload a photo with basic metadata (owner ID, caption, timestamp, visibility), and viewers fetch the photo at the exact size and format suited to their device (thumbnail, feed card, full-screen).
  - **Input and output formats:** Users upload JPEG, PNG, or HEIC originals (typically 2 to 10 MB, max 25 MB). Clients expect responsive multi-size WebP or AVIF variants (plus JPEG fallback for legacy clients) across roughly 4 to 6 viewport sizes.
  - **Privacy / EXIF handling:** Sensitive EXIF metadata (such as GPS coordinates, camera serial numbers, and device identifiers) must be stripped before any photo is publicly served; EXIF orientation must be baked into pixel rotation so photos render right-side-up.
  - **Content moderation:** Uploaded photos must pass an automated safety/moderation check (e.g., CSAM hash match, NSFW classifier) before becoming publicly visible or discoverable; borderline items route to human review, and rejected items are never served publicly.
  - **Deletes:** Users can delete their photos, after which public serving must stop within <60s and underlying bytes must be purged from durable storage asynchronously within 24h-30d.

- **Scale, Traffic & Payload Numbers**
  - **Upload volume:** 100M photo uploads/day (~1,157 uploads/s average, ~4,000 to 5,000 uploads/s peak).
  - **Read volume:** 10B image reads/day (~115,741 reads/s average, ~350K to 500K reads/s peak) -> 100:1 read-to-write ratio.
  - **Sizes and storage:** Average raw upload is 3 MB (~300 TB/day raw -> ~547.5 PB raw over 5 years); served variants average 150 KB (thumbnail ~20 KB, feed ~150 KB, full-screen ~400 KB; 3 primary derived variants total ~600 KB/photo = ~60 TB/day). Metadata is ~1 KB/photo (~100 GB/day).
  - **Read skew:** Strongly skewed toward recent uploads (70%+ of reads hit photos uploaded in the last 30 days) and viral/celebrity posts.

- **Non-Functional SLOs & Consistency**
  - **Upload UX latency:** Under 2-3s upload confirmation for a typical 3 MB photo over mobile; the uploader immediately sees their own photo (read-your-own-writes), while public visibility follows within <10s p95 after processing/moderation.
  - **Image serve latency:** Under 100ms p99 for fetching popular images globally.
  - **Durability:** 99.999999999% (11 nines) durability across availability zones; zero lost photos once upload is acknowledged.
  - **Availability & failure behavior:** 99.99% availability for image reads; moderation checks must fail closed for public surfaces (if moderation lags or errors, photos stay hidden from public feeds rather than leaking unmoderated content).

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global user base uploading and viewing photos from all major regions.
  - **Clients:** iOS, Android (diverse screen densities and network speeds), and web browsers.
  - **Out of scope:** News feed generation/ranking, user authentication, follower graphs, video processing, and building the moderation ML models themselves.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Upload routing (through application servers vs. direct-to-object-storage uploads):** If the candidate asks whether photos should stream through the API tier, bounce it back: ask how proxying 4,000 uploads/s of multi-megabyte payloads affects app server memory, bandwidth cost, and retry handling.
- **Image variant generation (eager pre-generation on upload vs. lazy on-the-fly CDN/edge resizing):** Ask what tradeoffs they see in storage cost, CPU cost, long-tail waste (photos nobody views in all 6 sizes), and first-viewer tail latency.
- **Synchronous vs. asynchronous moderation and EXIF stripping:** Ask how each option impacts upload latency, privacy leaks if an unstripped original is ever exposed, and handling moderation spikes.
- **Metadata storage choice (relational vs. NoSQL) and storage tiering:** Ask what access patterns metadata queries need and how they manage petabyte-scale cold original storage costs over 5 years.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Eager vs. on-the-fly resizing cost math:** Suppose you support 6 viewport widths and 3 formats (AVIF, WebP, JPEG) = 18 possible variants per photo, and 60% of uploaded photos are viewed fewer than 5 times. Compare the storage and compute costs of pre-generating all 18 variants versus generating on demand, and propose a hybrid strategy.
- **EXIF leak and moderation bypass vulnerability:** An uploader receives a URL right after upload so they can preview their post. What stops someone from guessing or sharing the raw-bucket URL before EXIF stripping or moderation completes? Walk through bucket isolation, signed URLs, and state transitions (`UPLOADING -> PROCESSING -> READY / REJECTED`).
- **Moderation backlog or outage during a holiday spike:** On New Year's Eve, photo uploads spike 5x (20K uploads/s) and the ML moderation cluster falls 15 minutes behind. How do you protect ingestion from cascading failure, isolate priority traffic, and ensure unmoderated photos do not leak publicly?
- **Decompression bombs and malformed images:** A malicious user uploads a 500 KB PNG that decompresses to a 2 GB bitmap in memory, crashing your image-processing workers. How do you harden the transformation pipeline against memory exhaustion, slowloris uploads, and poisoned retries?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Trace the bytes of a 5 MB photo upload from a phone to durable storage. If 4,000 users upload simultaneously through your stateless API servers, which resource bottlenecks first?
- **Level 2 (Constraint/Property):** Notice that 100M uploads/day across 18 size/format variants creates billions of derived files, yet reads are heavily skewed to a few common sizes and recent posts. Also notice that raw uploads are untrusted until stripped and moderated.
- **Level 3 (Conceptual Pivot):** Decouple the data plane from the control plane using direct client uploads to a private staging bucket, trigger an asynchronous processing pipeline for EXIF stripping and moderation before promoting to a public serving bucket, and combine eager generation for the 1-2 hottest sizes with cached on-the-fly resizing for long-tail viewports.
- **Level 4 (Direct Rescue):** Have the metadata service issue time-limited pre-signed upload URLs to a private quarantine object store; on upload completion, enqueue jobs to sandboxed workers that validate dimensions, strip EXIF, run moderation checks, generate the primary thumbnail/feed variants eagerly, and promote clean objects to the serving bucket behind a CDN with on-the-fly resizing + edge caching for remaining sizes/formats.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before designing the upload and transformation pipeline:

1. **Upload/read scale and image sizes:** "How many daily photo uploads and reads should we plan for, what are the raw vs. served image sizes, and how many viewport sizes/formats do clients need?"
   - *Optimal default to propose:* 100M uploads/day (avg 3 MB, max 25 MB), 10B reads/day (100:1 R:W, avg 150 KB served), 4-6 viewport sizes across WebP/AVIF/JPEG.
2. **Privacy and safety gating:** "Must EXIF metadata (GPS) be stripped and automated moderation finish before a photo becomes publicly visible?"
   - *Optimal default to propose:* Yes - fail closed on moderation and strip EXIF (preserving orientation) before public serving; uploader gets immediate private read-your-own-writes preview.
3. **Upload vs. serve latency SLOs:** "How fast should upload confirmation feel to the uploader, and what is the p99 latency target for viewing images globally?"
   - *Optimal default to propose:* <2-3s upload confirmation, <10s p95 until public visibility, and <100ms p99 global read latency for popular photos.
4. **Retention and delete semantics:** "How long do we keep original photos, and how quickly must user-deleted photos stop serving?"
   - *Optimal default to propose:* Multi-year retention (5+ years) with cold tiering for old originals; deleted photos stop serving within <60s.
5. **Social features boundary:** "Are follower graphs, feed ranking, and comments out of scope so we focus on upload, transformation, moderation, and image delivery?"
   - *Optimal default to propose:* Yes - treat photo metadata and image delivery as the core boundary.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Request Rates:**
  - Uploads: `100M / 86,400 = ~1,157 uploads/s` average; `~4,000-5,000 uploads/s` peak (~4x).
  - Reads: `10B / 86,400 = ~115,741 reads/s` average; `~350K-500K reads/s` peak (100:1 R:W).
- **Bandwidth:**
  - Upload ingress (raw 3 MB avg): `1,157/s x 3 MB = 3.47 GB/s (~27.8 Gbps)` average; `5,000/s x 3 MB = 15 GB/s (~120 Gbps)` peak.
  - Read egress (150 KB avg served): `115,741/s x 150 KB = 17.36 GB/s (~138.9 Gbps)` average; `500,000/s x 150 KB = 75 GB/s (~600 Gbps)` peak (90-95%+ absorbed by CDN -> origin image-tier egress is only ~30-60 Gbps peak).
- **Storage Over 5-Year Retention:**
  - Raw originals: `100M/day x 3 MB = 300 TB/day` -> `109.5 PB/year` -> `547.5 PB` over 5 years (must transition originals older than 30-90 days to cold/infrequent-access object storage!).
  - Eager primary derived variants (2 universal sizes: `160w` thumb ~20 KB + `640w` WebP feed ~150 KB = `~170 KB/photo` -> `17 TB/day`, `31 PB` over 5 years; adding `1080w` full-screen ~400 KB brings the 3 primary variants to `~600 KB/photo` -> `60 TB/day`, `109.5 PB` over 5 years, vs. pre-generating all 18 size/format variants = `~360 TB/day` = `657 PB` wasted on rarely viewed combinations).
  - Photo metadata (`1 KB/photo`): `100M/day x 1 KB = 100 GB/day` -> `36.5 TB/year` -> `182.5 TB` over 5 years.
- **Hot Cache / CDN Working Set:**
  - Last 30 days of primary variants (`30 x 60 TB = 1.8 PB`); top 20% hot working set = `~360 TB` cached across global CDN POPs.
  - Hot metadata cache (last 30 days = `3 TB`; top 10% hot = `~300 GB` in Redis Cluster).

### Core API & Data Model (Entities, Keys & Sharding)

- **Control Plane API (HTTPS REST):**
  - `POST /v1/photos/init` body `{ content_type, byte_size, sha256, visibility, caption }` -> validates size `<=25 MB`, creates `UPLOADING` record, returns `{ photo_id, presigned_upload_url, expires_in: 300 }`.
  - Direct client upload: `PUT <presigned_upload_url>` directly to private Quarantine Object Storage (keeps 120 Gbps of multi-MB uploads off API servers).
  - `POST /v1/photos/{photo_id}/complete` (or object-store upload event webhook) -> transitions `UPLOADING -> PROCESSING`, returns `202 Accepted` + short-lived private preview URL for uploader only.
  - `DELETE /v1/photos/{photo_id}` -> marks `DELETED`, triggers CDN purge + async object-store deletion.
- **Serving Plane API (CDN-Fronted Deterministic Image URLs):**
  - `GET https://img.example.com/v1/{photo_id}?w=640&fmt=webp&sig=<hmac>` -> signed transform params prevent cache-busting DoS (`w=641`, `w=642`, ...); restricts widths to an allowlist (`160, 320, 640, 1080, 1920`).
- **Storage Choices & Data Model:**
  - **Object Storage (S3/GCS with two isolated buckets):**
    - `quarantine-uploads-private` (never public; 24h lifecycle auto-delete after processing) stores raw untrusted uploads.
    - `media-serving-clean` stores EXIF-stripped canonical masters (tiered to cold storage after 90 days) + eager hot variants (`w=160` thumb, `w=640` feed WebP).
  - **Metadata DB (Sharded PostgreSQL / MySQL or DynamoDB, sharded by `photo_id`):**
    - Rationale: Simple key lookups by `photo_id` and owner timeline queries, strict state machine transitions (`UPLOADING -> PROCESSING -> READY | REJECTED | DELETED`).
    - Table `photos`: `PK: photo_id` (Snowflake/ULID), columns: `owner_id, status, visibility, canonical_object_key, width, height, aspect_ratio, mime_type, caption, created_at, deleted_at`.
    - Secondary index: `(owner_id, created_at DESC)` for profile grids / uploader read-your-own-writes.

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Mobile/Web Client]
     |  1. POST /photos/init (metadata)
     v
  [Photo Metadata API] ---> [Sharded Metadata DB] + [Redis Metadata Cache]
     |  returns pre-signed PUT URL
     v
  [Client PUTs 3MB raw] ---> [Private Quarantine Bucket]
                                       |  2. Object-Created Event (Kafka)
                                       v
                            [Sandboxed Image & Safety Workers]
                             - Validate magic bytes / pixel limits
                             - Rotate by EXIF & strip all EXIF metadata
                             - CSAM hash + NSFW ML moderation check
                             - Generate eager variants (160w, 640w WebP)
                                       |
                      +----------------+----------------+
                      | PASS                            | FAIL / BORDERLINE
                      v                                 v
          [Clean Serving Bucket]               [Mark REJECTED / Human Queue]
          (status -> READY in DB)               (never promoted to public)
                      |
                      v (CDN Cache Miss -> On-the-Fly Resizer for rare sizes/AVIF)
               [Global CDN] ---> [Viewers (10B reads/day, <100ms p99)]
```

- **Upload & Processing Write Path:**
  1. Client calls `POST /v1/photos/init`; Metadata API writes `status = UPLOADING` and returns a 5-minute pre-signed PUT URL scoped to `quarantine-uploads-private/{photo_id}` with strict `Content-Length <= 25 MB`.
  2. Client streams the 3 MB photo directly to the Quarantine Bucket (supports resumable/multipart upload on flaky mobile links). Upload completes in `<2-3s`; uploader renders their local file immediately (and can fetch a signed private preview URL if switching devices).
  3. Object-store event emits a Kafka message to **Sandboxed Processing Workers**. Each worker validates file headers/pixel dimensions (rejecting decompression bombs before full decode), bakes EXIF orientation into pixels, strips all EXIF tags, runs CSAM hash + NSFW classifiers, generates the 2 hottest variants (`160w` thumbnail + `640w` WebP feed), writes the stripped canonical master + hot variants to `media-serving-clean`, and atomically updates `status = READY` in the Metadata DB.
- **Image Delivery Read Path:**
  1. Client requests `GET /v1/{photo_id}?w=640&fmt=webp` (negotiating AVIF/WebP via `Accept` header or explicit allowlisted params).
  2. Global CDN serves 90-95%+ of requests directly from edge POPs (`<100ms` p99).
  3. On CDN miss: if the requested size is an eager variant (`160w`/`640w`), CDN fetches straight from `media-serving-clean`. For long-tail sizes/formats (e.g., `1080w AVIF` or legacy JPEG), CDN routes to a stateless **On-the-Fly Image Transform Service** that reads the stripped canonical master, resizes/transcodes once, caches the result in the serving bucket + CDN with long immutable `Cache-Control: max-age=31536000`, and serves it.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Hybrid Eager + Lazy Resizing Cost Optimization:**
  - Pre-generating all 18 size/format combinations for 100M daily uploads wastes ~500+ PB over 5 years on photos seen fewer than 5 times. Pure lazy resizing adds 50-150ms CPU latency on every first feed view. The optimal ground truth is **hybrid**: eagerly generate only the 2 universal sizes (`160w` thumb + `640w` WebP feed = `~170 KB` combined, `~17-60 TB/day`) during upload processing, and generate remaining viewports/formats on-the-fly behind CDN request coalescing with strict allowlisted dimensions + HMAC signatures to block cache-busting attacks.
- **Core Bottleneck 2 - Quarantine Isolation, EXIF Privacy & Moderation Fail-Closed:**
  - Never expose raw upload bucket URLs publicly. Quarantine and Serving buckets have separate IAM policies and domains; public CDN origin only points to `media-serving-clean`, which receives bytes ONLY after EXIF stripping and `PASS` moderation. During holiday spikes (5x uploads), Kafka absorbs the backlog, autoscaling adds workers, and unmoderated photos stay in `PROCESSING` (visible only to owner via private token) rather than leaking publicly.
- **Core Bottleneck 3 - Hardening Against Decompression Bombs & Poisoned Retries:**
  - Workers parse image headers first to enforce strict pixel caps (e.g., `max 50 megapixels`), run libvips/libjpeg inside memory-capped cgroup sandboxes with per-job CPU timeouts (e.g., 10s), and route repeated failures to a Dead Letter Queue (DLQ) with `status = FAILED` so one malformed file cannot crash the consumer fleet.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT design custom image compression codecs, ML model architectures for NSFW detection, social graph / home feed ranking, or multi-region active-active object store consensus. Assume standard cloud object storage + CDN + pre-built moderation inference endpoints.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Uses direct-to-object-storage pre-signed URLs so multi-MB uploads bypass stateless API servers.
  - Enforces strict **quarantine -> EXIF-strip + moderate -> clean serving bucket** isolation with explicit state transitions (`UPLOADING -> PROCESSING -> READY/REJECTED`) and fail-closed safety.
  - Justifies a **hybrid eager + lazy** transformation strategy with storage math (`547 PB` raw over 5 years, cold tiering for old originals) and allowlisted/signed transform URLs.
  - Calls out practical operational hazards: decompression bombs, EXIF orientation baking before stripping, and CDN purge on user delete.
- **Lean No Hire / No Hire Signals:**
  - Streams 3-25 MB uploads synchronously through application servers and runs resizing + ML moderation inline before acknowledging the upload.
  - Stores raw image blobs inside PostgreSQL/MySQL or serves raw unstripped uploads publicly while running moderation asynchronously in the background (EXIF + CSAM leak!).
  - Pre-generates all 18+ variants eagerly without noticing the petabyte storage explosion or allows arbitrary unvalidated `?w=1234` parameters (cache-busting CPU DoS).
  - Forgets CDN / cold-storage tiering despite 547 PB of 5-year raw storage and 10B daily reads.
