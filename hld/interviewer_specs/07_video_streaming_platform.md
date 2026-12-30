# 07 - Video Streaming Platform - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/07 - Video Streaming Platform.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Resumable multi-gigabyte video uploads directly from creator clients, asynchronous distributed transcoding into multiple resolutions/bitrates plus thumbnail generation, global adaptive bitrate streaming with fast seek, and serving video metadata (title, description, processing status, basic view count) on watch pages.
- **Out of scope:** Ultra-low-latency live streaming (WebRTC/RTMP ingest), ML recommendation/ranking engines, rich comment threads and social interactions, copyright fingerprinting (Content ID), ad-insertion auctions, and creator monetization/analytics suites.

## Opening Prompt (Given Upfront)

Design a video sharing and streaming platform like YouTube where creators upload large video files and viewers worldwide stream smoothly across varying network conditions.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **VOD vs. live streaming:** Focus exclusively on Video-on-Demand (VOD) upload, transcoding, and playback. Ultra-low-latency live streaming is out of scope.
  - **Max file size, duration, and resumable uploads:** Support uploads up to 5-10 GB per video (up to ~2 hours duration; average upload ~10 minutes / ~500 MB). Uploads must be resumable across dropped connections and browser refreshes; incomplete abandoned uploads should be garbage-collected after a 7-day grace window.
  - **Resolutions, codecs, and adaptive streaming protocols:** Videos must play smoothly across desktop and mobile devices from 360p up to 1080p (4K optional) with adaptive bitrate switching and fast scrubbing/seek. Once baseline renditions (e.g., 360p/720p) finish encoding, the video may become playable while higher renditions (1080p/4K) complete asynchronously. Leave exact codec ladders (H.264/VP9/AV1) and manifest protocol choice (HLS vs. MPEG-DASH) to the candidate.
  - **Comments, view counts, and recommendations:** Basic video metadata (title, description, status, thumbnails) and approximate total view counts are in scope; comments, subscriptions, and personalized recommendation feeds are out of scope.
  - **DRM, access control, and copyright scanning:** Basic public vs. unlisted/private visibility flags are good to note in metadata (assume auth tokens exist); full DRM license servers and automated copyright/content-ID scanning are out of scope (mentioning a hook in the processing pipeline is enough).
- **Scale, Traffic & Payload Numbers**
  - **Users and views:** 200M DAU, 2B video views/day (~23K playback starts/s avg, ~100K starts/s peak).
  - **Upload volume and raw storage:** 500K uploads/day, ~10 min average duration, ~500 MB average raw upload -> ~250 TB/day raw video ingested (~90 PB/year raw).
  - **Encoded storage and egress bandwidth:** Multiple encoded renditions (e.g., 360p, 480p, 720p, 1080p) add ~2-3x raw storage -> ~500-750 TB/day encoded segments. At ~5 min average watched per view and ~2-3 Mbps average bitrate (~100 MB/view), daily egress is ~200 PB/day (~18-20 Tbps avg, ~50+ Tbps peak).
  - **Retention:** Retain uploaded videos and playable renditions indefinitely unless deleted by the creator; raw source files can move to cold archival storage after transcoding succeeds.
- **Non-Functional SLOs & Consistency**
  - **Playback latency:** <1s time-to-first-frame for popular videos; low rebuffering ratio across fluctuating networks.
  - **Transcoding latency:** Standard ~10-minute videos should finish transcoding and become playable within minutes (e.g., 5-15 min), and 1-hour videos should not take hours.
  - **Durability & availability:** 99.999999999% (11 nines) durability for uploaded media; 99.99% playback availability globally.
  - **Consistency:** Eventual consistency is acceptable for view counts and newly published metadata; video processing status transitions (`uploading` -> `processing` -> `ready`/`failed`) must be consistent so broken streams are never published.
  - **Cost efficiency:** Minimize origin egress bandwidth and avoid replicating cold long-tail renditions to every edge POP.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global creators and viewers across North America, Europe, APAC, and emerging markets with varying last-mile bandwidth.
  - **Clients:** Web browsers, iOS/Android apps, and smart TVs consuming adaptive manifests and video segments over HTTPS.
  - **Out of scope:** Live streaming ingest, recommendation ML, comments/likes/subscriptions, DRM key servers, and full copyright detection engines.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Upload transfer path:** Direct-to-object-store via pre-signed multipart URLs vs. proxying bytes through upload servers -> Ask how each handles 250 TB/day raw ingest, resumability, chunk retries, and app-server bandwidth cost.
- **Adaptive streaming protocol & codec strategy:** HLS vs. MPEG-DASH, and eager encoding of all resolutions/codecs vs. on-demand/lazy encoding for rare formats (e.g., 4K/AV1) -> Ask how each balances storage cost, compute cost, and client compatibility.
- **CDN caching and origin-shielding topology:** Pull-through multi-tier CDN (edge POP -> regional mid-tier/origin shield -> origin) vs. proactive push to edge POPs for viral videos -> Ask how each handles hot/viral videos vs. cold long-tail content.
- **View-count ingestion pipeline:** Synchronous DB update vs. client-heartbeat event stream + batch aggregation + fraud/bot dedup -> Ask how to scale 2B views/day without hot row locks on viral videos.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Resumable chunked upload and abandoned-upload cleanup:** Trace how a creator uploads a 5 GB video over flaky Wi-Fi without pushing raw bytes through application servers, how retried chunks stay idempotent, and how abandoned partial uploads are garbage-collected.
- **Wrench 1 - 1-hour 4K video transcoding and mid-job worker crash:** A creator uploads a 1-hour video; encoding serially on one machine takes 2+ hours, and a transcoding worker crashes halfway through. Probe how they split the video at GOP/keyframe boundaries into a parallel DAG (`split -> encode chunks -> package/manifest -> verify`), handle idempotent retries, and prioritize publishing 360p/720p fast before 4K.
- **Wrench 2 - Viral premiere spike vs. long-tail CDN cache misses:** One music video gets 50M views in 2 hours (viral hot traffic), while 80% of the catalog gets <10 views/month (long tail). Probe how multi-tier CDN caching, origin shielding, and lazy encoding prevent blowing up edge storage or origin egress bills.
- **Adaptive bitrate switching and 2B/day view counting:** Probe how master/media manifests and fixed-length aligned segments (e.g., 2-6s) enable seamless mid-playback bitrate switching and fast seeking, plus how view counts avoid double-counting rapid refreshes or locking a single DB row.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Calculate how much bandwidth 500K x 500 MB/day of uploads and 2B views/day consume, and check what happens if all upload bytes pass through your API servers or if one worker transcodes a 1-hour file sequentially.
- **Level 2 (Constraint/Property):** Video streaming is dominated by bulk static-segment bandwidth (~20 Tbps egress), and raw video files can be split at keyframe boundaries into independent parallel segments.
- **Level 3 (Conceptual Pivot):** Separate the lightweight metadata control plane from the heavy media data plane: upload chunks directly to object storage, run a chunk-level parallel transcoding DAG asynchronously, and serve immutable segments through a tiered CDN.
- **Level 4 (Direct Rescue):** Issue pre-signed multipart upload URLs directly to object storage with a tracked upload session; trigger an async DAG (`validate -> split at GOPs -> parallel encode per resolution -> package HLS/DASH manifests + thumbnails -> mark ready`); serve immutable segments via edge CDN + regional origin shield (pushing viral videos, pulling long-tail); and log playback view events asynchronously to a stream/aggregator.

## Optimal Clarifying Questions (Candidate Checklist)

1. **VOD vs. live streaming scope:** "Are we designing Video-on-Demand (upload, transcode, playback) only, or ultra-low-latency live streaming as well?" (Default to propose: VOD only; live streaming uses a different ingest/edge protocol.)
2. **Upload size limits, resumability, and resolutions:** "What is the max file size/duration, must uploads resume after network drops, and what resolution ladder should we support?" (Default to propose: up to 5-10 GB / 2h max, 500 MB / 10 min avg, resumable chunked uploads, 360p-1080p with optional 4K.)
3. **Traffic and bandwidth scale:** "How many daily uploads, daily views, and DAU should we size storage and egress bandwidth for?" (Default to propose: 200M DAU, 2B views/day, 500K uploads/day -> ~250 TB/day raw upload, ~200 PB/day / ~18-20 Tbps streaming egress.)
4. **Playback and processing SLOs:** "What time-to-first-frame latency and transcoding turnaround time do creators and viewers expect?" (Default to propose: <1s time-to-first-frame for popular videos, 5-15 min transcoding for typical 10-min videos, progressive availability as baseline renditions finish.)
5. **Metadata, view counts, and out-of-scope features:** "Are comments, recommendations, DRM, and Content ID out of scope so we focus on media upload, transcoding, adaptive playback, and basic view counts?" (Default to propose: yes - focus on upload/transcode/CDN playback + metadata/view counts.)

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Playback QPS:** 2B views/day / 86,400 s = ~23,148 (~23K playback starts/s avg); ~100K starts/s peak (~4.3x).
- **Upload QPS:** 500K uploads/day / 86,400 s = ~5.8 uploads/s avg (~25-30 uploads/s peak).
- **Storage:**
  - Raw uploads: 500K/day x 500 MB avg = 250 TB/day -> ~91 PB/year raw (transitioned to cold archival tier after transcoding succeeds).
  - Encoded renditions (360p/480p/720p/1080p across 1-2 codecs -> ~2-3x raw): 500-750 TB/day -> ~183-274 PB/year.
  - Video metadata DB: 500K/day x ~2 KB = ~1 GB/day -> ~365 GB/year (trivial compared to media blobs).
- **Bandwidth:**
  - Upload ingress: 250 TB/day / 86,400 s = ~2.89 GB/s (~23 Gbps) avg; at 5x peak ~14.5 GB/s (~116 Gbps).
  - Streaming egress: 2B views/day x ~5 min watched (300 s) x ~2.5 Mbps avg = ~94 MB (~100 MB/view) -> 200 PB/day -> `(200 x 10^15 B x 8 bits) / 86,400 s` = ~18.5 Tbps avg (~18-20 Tbps avg, ~50-60 Tbps peak).
- **Hot CDN working set:** Top ~1-5% of recent/viral videos drive ~80-90% of views (~500K hot videos x ~1 GB encoded = ~500 TB across global edge PoP caches; long-tail lives in object storage behind regional origin shields).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core HTTP APIs:**
  - `POST /v1/videos/uploads/init` (`{title, description, visibility, file_size, sha256?}`) -> `201 Created` `{video_id, upload_id, chunk_size_bytes, presigned_part_urls[]}` (client uploads chunks directly to object storage via multipart pre-signed URLs).
  - `POST /v1/videos/{video_id}/uploads/{upload_id}/complete` (`{parts: [{part_num, etag}]}`) -> `202 Accepted` `{status: "PROCESSING"}` (verifies object assembly and triggers transcode DAG).
  - `GET /v1/videos/{video_id}` -> `200 OK` `{video_id, title, creator_id, status, duration_sec, thumbnail_url, manifest_url, view_count}`.
  - `POST /v1/videos/{video_id}/telemetry` (`{session_id, watch_sec, rebuffer_ms}`) -> async view-count & QoE ingestion.
- **Storage choices & rationale:**
  - **Raw & Encoded Media:** Distributed Object Storage (S3/GCS) with 11-nines durability, multipart uploads, lifecycle policies (raw -> cold archive after 7d, abort incomplete uploads after 7d), fronted by a multi-tier global CDN (Edge PoP -> Regional Origin Shield -> Object Storage).
  - **Video Metadata & Upload Sessions:** Sharded relational DB (Postgres/MySQL) for strict state-machine transitions (`UPLOADING -> PROCESSING -> PARTIAL_READY -> READY | FAILED`) and visibility ACLs, fronted by Redis cache for hot watch pages.
  - **View Counts:** Separate counter table / KV store updated via async Kafka + Flink/batch aggregation (never lock rows in the metadata DB per view).
- **Key schema & sharding:**
  - `videos` table: Partition Key = `video_id` (UUID/Snowflake); columns = `creator_id`, `title`, `visibility`, `status`, `manifest_url`, `duration_sec`, `created_at`. Secondary index on `(creator_id, created_at DESC)` for creator studio listings.
  - `transcode_jobs` table: Partition Key = `video_id`, Clustering Key = `chunk_id, rendition_profile`, columns = `status`, `attempt_count`, `output_uri` (enables idempotent chunk-level retries on worker crash).
  - **Immutable CDN object keys:** `/videos/{video_id}/v{ver}/master.m3u8`, `/videos/{video_id}/v{ver}/{rendition}/seg_{00001}.m4s` (immutable URLs allow aggressive long-TTL CDN caching with zero stale-cache bugs).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Creator Client]                                    [Viewer Player]
     |  (1) Init/Complete (metadata only)                |        |
     |  (2) Direct chunk PUT (pre-signed URLs)           | (A)    | (B) Manifest &
     v                           v                       v        |     Segments
  [Upload / Metadata API]   [Raw Object Store]     [Metadata API] |     (HLS/DASH)
     |          |                 |                 + Redis Cache v
     v          v                 |                        [Global Edge CDN]
  [Metadata  [DAG Queue /         | (3) Split at GOPs             | (miss)
   DB (SQL)]  Orchestrator] ------+                               v
                  |                                      [Regional Origin Shield]
                  v                                               | (miss)
         [Parallel Transcode Workers]                             v
          (chunk x rendition + thumbs) -----------------> [Encoded Object Store]
                  | (4) Manifest + mark READY
                  +--> [Metadata DB]
```

- **Upload & parallel transcoding path:**
  1. Creator calls `/uploads/init`; Upload Service creates a `UPLOADING` row and returns pre-signed multipart URLs for 8-32 MB chunks directly to Raw Object Storage (zero raw video bytes flow through app servers).
  2. Client uploads chunks in parallel, tracking completed `(part_num, etag)` locally so dropped connections resume from the last missing part. On completion, `/complete` commits the multipart object, flips status to `PROCESSING`, and enqueues a DAG job.
  3. **DAG Orchestrator** validates container/codec integrity, splits the raw video at **GOP (keyframe) boundaries** into short ~4-6s independent chunks, and fans out `(chunk_id, rendition)` tasks across stateless Transcode Workers (priority queue: encode 360p/720p H.264 first so playback unlocks fast; encode 1080p/4K/AV1 lazily or at lower priority).
  4. Packager assembles aligned HLS/DASH media segments + `master.m3u8` / `manifest.mpd` + thumbnails in Encoded Object Storage, verifies output checksums, and atomically flips `videos.status = READY` (updating `manifest_url`). Raw source moves to cold archive.
- **Adaptive playback & view-counting path:**
  1. Viewer fetches `GET /v1/videos/{id}` (cached in Redis) to get metadata and the immutable `master.m3u8` CDN URL.
  2. Video player fetches the master manifest (<50ms from edge CDN), picks an initial bitrate based on estimated bandwidth (often starting 1 step lower for <1s time-to-first-frame), and streams fixed-length aligned 2-6s `.m4s`/`.ts` segments over HTTPS.
  3. If bandwidth drops mid-playback, the player seamlessly switches to a lower-bitrate rendition at the next segment boundary (aligned keyframes guarantee glitch-free switching and O(1) seek via manifest byte/segment offsets).
  4. Player emits periodic playback heartbeats to Telemetry Ingestion -> Kafka -> Stream Aggregator (deduped by `(video_id, viewer_session_id)` over a sliding window to block rapid-refresh spam) -> batched DB counter increments.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Fast transcoding of a 1-hour video & mid-job worker crashes:** Sequential single-machine encoding takes 2+ hours and fails catastrophically on spot-instance preemption. Splitting at GOP/keyframe boundaries turns a 1-hour video into ~600-900 independent 4-6s segments encoded concurrently across dozens of workers in minutes. Storing per-`(chunk_id, rendition)` completion state in `transcode_jobs` makes worker crashes cheap: only the interrupted 4s chunk retries idempotently into deterministic output paths.
- **Core Bottleneck 2 - 20-60 Tbps egress: viral premieres vs. long-tail catalog:** Serving 200 PB/day directly from origin is financially and physically impossible. Use a **two-tier CDN**: (a) **Pull-through Edge PoPs + Regional Origin Shields** coalesce misses so a viral video hitting 100 edge PoPs pulls from origin only once per region; (b) **Proactive push** to Tier-1 edge PoPs for scheduled major premieres / trending top-1% videos; and (c) **On-demand / lazy transcoding** for expensive codecs (4K/AV1) only after a video crosses a view threshold, avoiding 3x storage waste on the 80% of videos with <10 views/month.
- **Core Bottleneck 3 - Abandoned uploads & view-count hot rows:** Object-store multipart lifecycle rules automatically abort and purge uncommitted parts after 7 days (avoiding silent PB leaks). View counts are buffered per-video in streaming micro-batches (flushing `view_count += delta` every 30-60s) so a 50M-view premiere never triggers DB row-lock contention.
- **45-Min Scope Boundary (Over-engineering to skip):** Do not build RTMP/WebRTC live-streaming ingest, Widevine/FairPlay DRM license servers, audio/video Content-ID fingerprinting pipelines, or personalized ML video recommendation models.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire signals:**
  - Computes 250 TB/day upload ingest and ~20 Tbps egress accurately, immediately separating the lightweight metadata control plane from the heavy direct-to-object-store + CDN media data plane.
  - Designs resumable pre-signed multipart uploads, GOP-split parallel DAG transcoding with idempotent chunk retries and progressive rendition publishing, and HLS/DASH adaptive bitrate manifests.
  - Addresses real cost/scale bottlenecks: multi-tier CDN with origin shielding, lazy encoding of rare 4K/AV1 formats for long-tail videos, and async deduped view-count aggregation.
- **Lean No Hire signals:**
  - Proxies 5 GB video uploads through application servers or stores video blobs inside a SQL/NoSQL database.
  - Transcodes an entire 1-hour video sequentially on one worker without chunk-level parallelism or crash recovery, or streams a single monolithic MP4 file instead of segmented adaptive bitrate manifests.
  - Ignores CDN origin shielding for viral spikes or increments `view_count` synchronously in the metadata DB on every watch-page load.
