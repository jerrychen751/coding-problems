# 24 - Video Conferencing and WebRTC Signaling - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/HLD System Design Practice Bank.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Multi-party real-time audio and video calling, meeting room join/leave signaling and session negotiation, NAT traversal for real-world home/corporate networks, adaptive media quality under varying client bandwidth, screen sharing, and scaling a room to 100+ participants via active-speaker optimization.
- **Out of scope:** Building video codecs (VP8/VP9/AV1/H.264) from scratch, cloud meeting recording and post-call transcription, calendar scheduling integrations, virtual backgrounds/ML noise suppression, and enterprise billing/admin consoles.

## Opening Prompt (Given Upfront)

Design a multi-party video conferencing platform where users can create or join meeting rooms with live audio, video, and screen sharing.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Call types:** Support both 1:1 calls and multi-party rooms (from small team meetings of 3-10 people up to large meetings of 100+ participants).
  - **Media types:** Live bidirectional audio and video, plus one participant screen-sharing at a time (high-resolution, lower frame rate compared to camera feeds).
  - **Adaptive quality:** Participants on poor mobile or Wi-Fi networks must still stay in the call (degrading video resolution/frame rate or dropping to audio-only) without dragging down video quality for participants on fast networks.
  - **Room controls:** Basic join/leave, mute/unmute state broadcast to participants, and detecting/highlighting the active speaker(s).
  - **Recording / chat:** Out of scope for the core design unless time remains; focus on live real-time media and signaling.

- **Scale, Traffic & Payload Numbers**
  - **Global concurrency:** 10M concurrent call participants globally at peak across ~2M active rooms (~5 participants/room average), and ~3M concurrent participants average across the day.
  - **Room size:** Most rooms have 2 to 10 participants; large meetings reach 100 to 300 participants (at most 10 to 25 video tiles displayed simultaneously on screen, prioritizing active speakers).
  - **Per-stream bitrates:** Audio ~48 kbps (32-64 kbps); camera video ~150 kbps (low/180p), ~500 kbps (mid/360p), and ~1.5-2.5 Mbps (high/720p-1080p); screen share ~1-3 Mbps (high resolution, 5-15 fps).
  - **Join bursts:** Heavy top-of-the-hour join spikes of 500K participants joining within 60 seconds (~8,300 joins/s sustained over the minute, with short bursts up to ~20K joins/s).
  - **Persistence:** Calls are ephemeral (zero media persisted); only lightweight room metadata (~2 KB/room) and per-participant quality telemetry (~1 KB/min) are retained for 30 days.

- **Non-Functional SLOs & Consistency**
  - **Latency:** Under 150ms glass-to-glass latency (capture -> encode -> network -> decode -> render) for participants within the same region (<300ms cross-continent), with low jitter (<30ms) so conversations feel natural.
  - **Loss tolerance:** Prioritize low latency over reliable delivery for live media frames (occasional dropped frames are preferable to multi-second stalls); signaling and room state require reliable ordered delivery.
  - **Availability & failure behavior:** 99.99% availability; if a serving node fails mid-call, clients must reconnect automatically within <5s without killing the room. Clients behind restrictive corporate firewalls that block UDP must transparently fall back to encrypted TCP/TLS relay.
  - **Security:** All media and signaling must be encrypted in transit.

- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Global participants, including cross-continent calls (e.g., San Francisco, London, and Singapore in the same room).
  - **Clients:** Web browsers, desktop apps, and mobile apps behind home NATs, cellular carrier-grade NATs, and restrictive corporate firewalls that may block UDP.
  - **Out of scope:** Custom codec compression math, persistent cloud recording pipelines, AI meeting summaries, calendar invites, and billing.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Media routing topology (P2P mesh vs. SFU vs. MCU):** If the candidate asks whether calls should be peer-to-peer or go through servers, bounce it back: ask how upload bandwidth, server CPU cost, and latency scale at 2, 10, and 100 participants.
- **Adaptive bitrate strategy (single stream vs. simulcast vs. SVC):** Ask how the server can send 720p to fiber users and 180p to 3G users at the same time without transcoding every stream on the server.
- **NAT traversal and transport fallback (direct UDP vs. STUN vs. TURN over UDP/TCP/TLS):** Ask how clients behind symmetric NATs or corporate firewalls connect, and what the bandwidth cost tradeoff is.
- **Multi-region room placement (single regional media server vs. cascaded cross-region media servers):** Ask how they handle a 100-person call split between US East, Europe, and Asia to keep latency low and cross-continent bandwidth bounded.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Scaling a single room to 100 participants:** A meeting grows from 4 people to 100 people, and everyone has their camera on. Explain what happens to client uplink/downlink bandwidth and media server egress if every stream is forwarded to everyone, and design active-speaker routing plus selective subscription (pagination/last-N speakers).
- **One bad network in a multi-party call:** One participant in a 20-person call switches from office Wi-Fi to a congested elevator cellular link with 300 kbps downlink and 5% packet loss. Walk through how bandwidth estimation, layer switching, and audio prioritization keep that user connected without degrading the other 19 participants.
- **Media server crash mid-meeting & top-of-the-hour join storm:** At 10:00 AM sharp, 500K users join rooms in 30 seconds, and a media server handling 200 active rooms crashes. How do you separate control-plane signaling from the media plane, prevent cascading overload during the join storm, and recover active calls quickly?
- **Restrictive corporate firewalls and cross-continent media routing:** Half of a company's attendees are behind a corporate firewall blocking all outbound UDP, and the other half are in Europe while the room started in US West. How do clients establish media paths, and how do you avoid sending 50 duplicate trans-Atlantic streams?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** In a 20-person room, how many outbound video streams must each laptop encode and upload if every participant connects directly to every other participant?
- **Level 2 (Constraint/Property):** Notice the asymmetry between decoding/encoding CPU and raw packet forwarding, and remember that a user's screen only shows a small grid of participants at different resolutions. How can a central media node avoid transcoding while still serving heterogeneous client bandwidths?
- **Level 3 (Conceptual Pivot):** Split the architecture into a control/signaling plane (room state, SDP/ICE exchange, NAT discovery) and a media plane using Selective Forwarding Units (SFUs), where publishers send layered streams (simulcast or SVC) and the SFU forwards only the active speakers at the resolution each subscriber can handle.
- **Level 4 (Direct Rescue):** Use WebSocket signaling servers for room coordination and WebRTC SDP/ICE negotiation, STUN/TURN servers for NAT/firewall traversal, regional SFU clusters for UDP media forwarding, simulcast/SVC for per-subscriber bitrate adaptation, audio-level-based active-speaker selection to forward only top-N video streams, and cascaded SFUs across regions for global rooms.

## Optimal Clarifying Questions (Candidate Checklist)

Ask these 5 high-leverage questions in minutes 0-5 before picking P2P vs. SFU/MCU or drawing media paths:

1. **Room size distribution and screen grid:** "Are we designing primarily for 1:1 calls, small team meetings (3-10), or large rooms (100+ participants), and how many video tiles are shown at once?"
   - *Optimal default to propose:* Both 1:1 and multi-party up to 100+ participants, displaying at most 10-25 tiles simultaneously with active-speaker prioritization.
2. **Global concurrency and join spikes:** "What peak concurrent participants and top-of-the-hour join bursts should we size for?"
   - *Optimal default to propose:* 10M peak concurrent participants across ~2M rooms, with 500K joins in 60 seconds at the top of the hour.
3. **Adaptive quality and heterogeneous networks:** "If one user drops to a poor cellular link, must the other participants keep receiving HD video?"
   - *Optimal default to propose:* Yes - per-receiver bitrate adaptation (including audio-only fallback) without degrading other participants.
4. **Latency, transport, and restrictive firewalls:** "What glass-to-glass latency is required, and must we support corporate firewalls that block UDP?"
   - *Optimal default to propose:* <150ms same-region glass-to-glass latency over UDP by default, with encrypted TCP/TLS relay fallback when UDP is blocked.
5. **Scope exclusions (recording/chat/codecs):** "Are cloud recording, transcription, and custom codec design out of scope so we can focus on live signaling and media routing?"
   - *Optimal default to propose:* Yes - ephemeral live audio/video/screen-share only; persist lightweight room metadata and telemetry.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Why P2P Mesh Fails at 100 Participants:**
  - In a 100-person mesh, each laptop uploads `99` independent streams (`99 x 1.5 Mbps = 148.5 Mbps` uplink per user; `9,900` total streams in one room), crashing home uplinks and laptop CPUs.
- **SFU Bandwidth per Participant (Simulcast + Active-Speaker Cap):**
  - Typical publisher uplink (simulcast 720p `1.4 Mbps` + 360p `450 kbps` + 180p `150 kbps` + audio `48 kbps`): `~2 Mbps` uplink.
  - Typical subscriber downlink in a 100-person room (top-9 active speakers: 1 speaker at 720p `1.5 Mbps` + 8 thumbnails at 180p `1.2 Mbps` + top-3 audio `~150 kbps`): `~2.85 Mbps` (~3 Mbps average downlink).
- **Global Peak Media Bandwidth & SFU Fleet Sizing (10M Concurrent Participants):**
  - Aggregate SFU ingress: `10M x 2 Mbps = 20 Tbps` (even lower because muted/off-camera listeners upload ~0-50 kbps).
  - Aggregate SFU egress: `10M x 3 Mbps = 30 Tbps`.
  - Per SFU node (25 Gbps NIC -> ~16 Gbps usable egress, or 10 Gbps NIC -> ~8 Gbps usable): at `8 Gbps` usable (`~2,600` participants/SFU) -> `30 Tbps / 8 Gbps = 3,750 SFUs` (~4,500-5,000 SFUs globally with headroom; or ~2,000 SFUs on 25 Gbps NICs).
- **Signaling Join-Storm Load:**
  - `500K joins / 60s = ~8,333 joins/s` sustained over top-of-hour minute (`~20K joins/s` short burst).
  - Each join does ~5-10 small signaling messages (~1 KB each) -> `~80-200K` small WebSocket frames/s globally (~100-200 MB/s), easily served by ~50-100 stateless regional signaling servers.
- **30-Day Telemetry & Metadata Storage:**
  - Room metadata (`~2M` peak rooms -> ~20M rooms/day x `2 KB`) = `40 GB/day` (`1.2 TB` over 30 days).
  - Quality telemetry (`3M` daily avg participants x `1 KB/min` x `1,440 min/day` x `30 days`) = `~129.6 TB` raw (`~30-40 TB` compressed in time-series/columnar store).

### Core API & Data Model (Entities, Keys & Sharding)

- **Control / Signaling Plane (HTTPS REST + Persistent WebSockets):**
  - `POST /v1/rooms` -> creates room, returns `{ room_id, join_token }`.
  - `WSS /v1/signal?room_id={id}&token={jwt}` -> carries JSON control frames:
    - `JOIN`, `SDP_OFFER / SDP_ANSWER` (codec/simulcast negotiation), `ICE_CANDIDATE` (NAT addresses).
    - `MUTE_STATE`, `ACTIVE_SPEAKER_CHANGE`, `SUBSCRIBE_LAYERS` (client tells SFU which tiles/resolutions are visible on screen).
- **Media Plane (WebRTC over UDP):**
  - **ICE / STUN / TURN:** discovers public IP:port mappings (STUN) or relays packets over UDP/TCP/TLS 443 when symmetric NAT or corporate firewall blocks direct UDP (TURN).
  - **SRTP / SRTCP over DTLS:** end-to-end hop encryption between client and SFU, with RTCP feedback (`REMB` / `Transport-CC` bandwidth estimation, `NACK` selective retransmit for audio/keyframe packets, `PLI` keyframe request on layer switch).
- **Room & Routing State (Regional Redis / etcd + SQL Metadata):**
  - Rationale: Active room membership and SFU assignments are ephemeral, latency-sensitive state that must survive individual signaling-node crashes; historical meeting records and telemetry live in durable stores.
  - Active Room State (Redis, sharded by `room_id`, TTL = 24h):
    - `room:{room_id}:meta` -> `{ primary_region, sfu_nodes: { region -> sfu_id }, created_at }`
    - `room:{room_id}:participants` -> hash `{ user_id -> { region, sfu_id, audio_muted, video_on, screen_sharing } }`
  - SFU Capacity Registry (Regional Redis / Consul): `sfu:{region}:{sfu_id} -> { ip, active_streams, egress_mbps, cpu_pct, heartbeat_ts }` (queried by Room Router when placing new rooms or expanding to a new region).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [Client A (US-West)]                                   [Client B (Europe)]
     |  1. WSS Signaling (SDP/ICE/Room State)                 |
     v                                                        v
  [Signaling Cluster (US)] <---> [Room State (Redis)] <---> [Signaling Cluster (EU)]
                                        |
                              (Assigns regional SFU)
                                        |
     +---- 2. SRTP/UDP (Simulcast: 720p/360p/180p) ----+      |
     |        (via STUN, or TURN/TLS if firewall)      |      |
     v                                                 v      v
  [SFU Node (US-West)] === 3. Cascaded SFU Mesh ===> [SFU Node (EU)]
   - Active-speaker mix       (1 stream/speaker        - Per-receiver
   - Layer forwarding          across backbone)          layer select
```

- **Join & Session Setup Path (Signaling Plane):**
  1. Client connects over WebSocket to the nearest Signaling Server and sends `JOIN(room_id)`.
  2. Signaling checks `room:{room_id}:meta` in Redis; if no SFU exists in the client's region yet, the Room Router picks the least-loaded healthy SFU in that region (and if another region already hosts participants, sets up a server-to-server **SFU cascade pipe** over private cloud backbone).
  3. Client gathers ICE candidates (local IP, STUN reflexive IP, TURN relay fallback), exchanges `SDP_OFFER / SDP_ANSWER` with the assigned SFU via Signaling, and completes DTLS handshake.
- **Live Media Forwarding Path (Media Plane):**
  1. Publisher encodes audio + simulcast video layers (`180p`, `360p`, `720p`) and streams SRTP packets over UDP to its local regional SFU.
  2. SFU inspects RTP header extensions (audio energy level, layer ID, keyframe marker) **without decoding video pixels** (zero transcoding -> low CPU, `<10ms` SFU hop latency).
  3. SFU determines the top-N active speakers from audio levels, forwards **only** the requested tile streams at the highest layer fitting each subscriber's estimated downlink bandwidth (`Transport-CC`), and sends a single cross-region stream per active speaker across cascaded SFUs.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - Scaling Rooms to 100+ Participants (Active-Speaker + Selective Subscription):**
  - Never forward all 100 streams to all 100 participants. Use **Last-N active speaker selection** (forward audio of top 3-5 loudest talkers + video of top 9-25 visible tiles based on client pagination) and **simulcast / SVC** so the SFU forwards 720p to the pinned speaker, 180p to grid thumbnails, and drops video cleanly to audio-only when a mobile user enters an elevator (300 kbps link) without affecting anyone else.
- **Core Bottleneck 2 - Top-of-Hour Join Storm & Mid-Call SFU Crash Recovery:**
  - Decouple stateless Signaling from stateful SFUs; pre-warm autoscaling pools 5 minutes before `:00` and `:30` clock boundaries and keep TURN credentials stateless (HMAC time-limited tokens) so signaling does not hit a DB on every join.
  - Because room membership lives in Redis (not only inside the SFU), if an SFU crashes, clients detect missing ICE/RTCP keepalives within ~2-3s, send `RECONNECT` over WebSocket, get routed to a healthy regional SFU, and renegotiate ICE/DTLS automatically in `<5s`.
- **Core Bottleneck 3 - Restrictive Firewalls & Cross-Continent Cascaded SFUs:**
  - ~10-15% of corporate clients sit behind symmetric NATs or UDP-blocking firewalls; they fall back to regional **TURN over TCP/TLS port 443** (looks like standard HTTPS traffic).
  - For a 100-person call split 50/50 between US-West and Europe, placing one SFU in US-West and one in Europe and **cascading** them over private backbone sends each active speaker's stream across the Atlantic **once** instead of 50 times, slashing trans-Atlantic egress by 50x and cutting local RTT.
- **45-Min Scope Boundary (What Is Over-Engineering Here):**
  - Do NOT derive H.264/AV1 macroblock compression math, implement full ICE state-machine RFC details, design server-side MCU video compositing/transcoding farms (prohibitively CPU-expensive for normal meetings), or build cloud recording/transcription pipelines.

### Grading Bar (Hire vs. No Hire Signals)

- **Strong Hire / Hire Signals:**
  - Clearly contrasts P2P Mesh vs. MCU vs. SFU using uplink bandwidth and CPU math, choosing **SFU** (optionally P2P only for simple 1:1 calls).
  - Cleanly separates the reliable WebSocket **control/signaling plane** from the low-latency UDP **media plane** (SRTP/RTCP + STUN/TURN fallback).
  - Uses **simulcast / SVC** + receiver-side bandwidth estimation + **Last-N active-speaker forwarding** to handle both 100-person rooms and poor mobile networks without transcoding.
  - Proposes **cascaded regional SFUs** for cross-continent rooms and explains mid-call SFU failover cleanly.
- **Lean No Hire / No Hire Signals:**
  - Proposes P2P mesh for 100-person meetings or uses TCP/HTTP/WebSocket to carry raw real-time video frames (head-of-line blocking causes multi-second stalls).
  - Uses an MCU to decode, re-encode, and composite streams for every user at 10M concurrency without recognizing the catastrophic GPU/CPU cost.
  - Misses NAT/firewall traversal (STUN/TURN) entirely or routes all global participants in a meeting through one single-region server.
  - Cannot explain how one slow receiver degrades gracefully without dragging down fiber-connected attendees.
