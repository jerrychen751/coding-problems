# 20 - LLM Serving and RAG Platform - Interviewer Spec

- **Source:** Work Vault/CS Notes/System Design/Practice/20 - LLM Serving and RAG Platform.excalidraw.md
- **Round Type & Target Bar:** 45-60 min High-Level System Design (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Offline/async incremental document ingestion pipeline (parsing, chunking, embedding, and updating hybrid search indexes with metadata and ACL tags).
  - Online ACL-safe hybrid retrieval (dense vector + lexical keyword search) and reranking with zero cross-tenant or unauthorized leakage.
  - Streaming LLM inference serving (SSE/WebSocket) with inline source citations, GPU batching/scheduling for low TTFT, and prompt/output guardrails.
  - Per-tenant token/TPM rate limiting, cost/usage tracking, optional ACL-safe semantic caching, and evaluation/trace observability.
- **Out of scope:**
  - Pre-training or fine-tuning foundation models (LoRA/RLHF training pipelines) and custom CUDA kernel authoring.
  - Building enterprise identity providers (Okta/Active Directory) or document connector UIs for 100 SaaS apps (assume webhooks/CDC connectors emit document & ACL change events).
  - Multi-turn agentic tool-use sandboxes, image/video multimodal generation, and billing invoice portals.

## Opening Prompt (Given Upfront)

Design a multi-tenant enterprise LLM inference and Retrieval-Augmented Generation (RAG) platform that indexes internal company documents with strict access controls and streams grounded, cited answers to users.

## Predetermined Clarifications (Release Only If Asked)

- **Functional Scope & Product Behavior**
  - **Self-hosted GPUs vs. external APIs:** Primary serving path hosts open-weight LLMs on our own GPU cluster for cost, latency, and enterprise data privacy, with optional fallback routing to an external model API on capacity overload or specialized tiers.
  - **Per-user document permissions (ACLs):** Strictly required: retrieval MUST enforce tenant isolation and per-user document ACLs before any chunk ever enters the LLM prompt, and any cache must also prevent cross-tenant or unauthorized leakage.
  - **Latency SLOs & context lengths:** Both Time-To-First-Token (TTFT <400ms) and streaming decode throughput (>40 tokens/sec) matter. Typical prompts (system instructions + retrieved chunks + user query) are 2K-8K tokens (max 32K), and generated answers average 200-800 tokens.
  - **Index & permission freshness:** Document content edits/deletes should be reflected in the search index within 1-5 minutes via incremental async ingestion. Permission revocations must take effect immediately (or within seconds) at query time so a revoked user cannot retrieve or read stale cached chunks.
  - **Guardrails, citations, semantic caching & quotas:** Inline source citations (mapping claims to retrieved chunk/doc IDs), prompt/output safety guardrails (prompt injection, PII/policy filters), per-tenant token/TPM rate limits + cost tracking, and evaluation/trace logging are in scope. Semantic caching is an optional optimization (must be strictly tenant- and ACL-safe; bounce whether and how to use it back to the candidate).
  - **Retrieval quality:** Queries include both natural-language questions and exact IDs, error codes, or acronyms, so retrieval must deliver high precision across both semantic meaning and exact keyword matches.
- **Scale, Traffic & Payload Numbers**
  - **Query throughput:** 20K queries/sec average, 50K queries/sec peak across 10K enterprise tenants. Average prompt is ~4,000 tokens (2K-8K typical, 32K max) and average answer is ~500 output tokens (200-800 typical) streamed at ~50 tokens/sec (~10s average stream duration, 5-15s range -> ~200K concurrent streams avg, ~500K concurrent streams peak; ~10M output tokens/sec avg, ~25M output tokens/sec peak).
  - **Indexed corpus:** ~100M indexed document chunks across 10K tenants (~10K chunks average per tenant, with skewed enterprise tenants holding 1M-10M chunks each).
  - **Vector & metadata storage:** 100M chunks * 1,536-dim float16 embeddings (~3 KB/vector) = ~307 GB raw vectors (~600 GB-1 TB with vector index overhead) + ~200 GB raw chunk text (~2 KB/chunk) and ~200-300 GB inverted lexical index.
  - **Document churn:** ~500K-1M document updates/creates/deletes per hour (~150-300 docs/sec avg, ~1,500-3,000 chunks/sec at ~10 chunks/doc; 10x bursty during initial tenant onboarding or bulk permission syncs).
- **Non-Functional SLOs & Consistency**
  - **Retrieval latency:** <150ms p95 for permission-filtered hybrid retrieval and ranking.
  - **Generation latency:** <400ms p95 Time-To-First-Token (TTFT); >40 tokens/sec per-stream decode speed.
  - **Security (strict invariant):** ZERO cross-tenant or unauthorized-document leakage in retrieval, ranking, or any response/context caching.
  - **GPU efficiency & fairness:** Maximize GPU utilization across variable prompt/output lengths without long-generation requests starving short requests, and prevent one tenant from exhausting shared GPU capacity.
- **Geography, Clients & Out-of-Scope Components**
  - **Geography:** Multi-AZ regional clusters (with optional regional data-residency pinning per enterprise tenant: US vs. EU).
  - **Clients:** Enterprise web chat apps, IDE plugins, and internal API clients consuming streamed token responses.
  - **Out of scope:** Model weight training, SSO/IdP implementation, client UI rendering, and enterprise billing invoicing.

## Bounce-Back Architecture Choices (Do Not Choose for Candidate)

- **Tenant & index partitioning (shared multi-tenant index with metadata pre-filtering vs. per-tenant namespaces/collections vs. hybrid large-tenant dedicated shards):** Ask how each handles 10K tenants where 100 huge tenants hold 50% of chunks and how ACL pre-filtering vs. post-filtering impacts recall and latency.
- **Vector + lexical search engine choice (unified hybrid search engine vs. separate vector DB + BM25 engine fused via RRF):** Ask how each keeps document updates consistent across both indexes and meets <150ms p95.
- **GPU scheduling & serving topology (continuous batching + PagedAttention vs. static batching, and prefill/decode disaggregation vs. colocated workers):** Ask how each improves TTFT (<400ms) vs. decode throughput (>40 tok/s) under mixed prompt lengths.
- **Semantic caching placement & scoping (exact/semantic cache keyed by tenant + ACL hash vs. no semantic cache, relying on KV prefix caching instead):** Ask what security leak risks semantic caching introduces when two users in the same tenant have different document permissions.

## Deep-Dive Probes & Mid-Round Wrenches (Pick 2-3)

- **Probe 1 - ACL-Safe Hybrid Retrieval (Wrench: Restrictive Permissions + Empty Top-K):** "An intern in a 50,000-person enterprise only has read access to 0.5% of their company's 5M indexed chunks. If you retrieve the top-50 vector matches first and post-filter by ACLs afterward, you return 0 results even though 20 relevant permitted chunks exist. How do you enforce per-user ACLs cleanly in hybrid (dense + BM25) search without returning empty results, and how do you handle immediate ACL revocation when a user leaves a group?"
- **Probe 2 - GPU Inference Scheduling (Wrench: 30K-Token Summarization Spike):** "A tenant sends a burst of 30K-token prompts alongside normal 2K-token Q&A queries. Explain why TTFT is prefill/compute-bound while streaming tokens/sec is decode/memory-bandwidth-bound, and trace how continuous batching, PagedAttention (KV-cache management), prefix-aware routing, or prefill/decode disaggregation keeps normal queries under <400ms TTFT without starving short requests."
- **Probe 3 - Incremental Indexing & Freshness (Wrench: Edited Doc + Bulk ACL Change):** "A 40-page HR policy PDF is edited on page 12, and separately an admin removes a 500-person group from a sensitive folder. Trace how your async ingestion pipeline re-chunks, re-embeds, and atomically swaps old chunks for new chunks across BOTH the vector and BM25 indexes without leaving orphaned stale chunks - and why bulk folder ACL changes must not force re-embedding millions of chunks."
- **Probe 4 - Guardrails, Caching & Token Cost Control (Wrench: Streaming PII Leak + Long-Prompt Quota Bypass):** "You enforce per-tenant Tokens-Per-Minute (TPM) limits, yet you don't know the output token count before generation starts, and a model starts emitting sensitive PII mid-stream. Walk through (a) two-phase token quota reservation/reconciliation, (b) where input and streaming output guardrails sit without blowing the <400ms TTFT budget, and (c) why naive semantic caching breaks ACL isolation."

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace what happens if you run ANN vector search for top-20 results and filter out unauthorized chunks afterward for a user who can only read 1% of the corpus, or trace static GPU batching when one request generates 2,000 tokens while others finish in 50."
- **Level 2 (Constraint/Property):** "Offline document ingestion and online streaming inference have completely different latency profiles; similarly, prefill (TTFT) is compute-bound while token decode is memory-bandwidth-bound, and ACLs change much more frequently than document text."
- **Level 3 (Conceptual Pivot):** "Decouple an async incremental ingestion pipeline (chunking -> embedding -> dual vector/BM25 upsert with separate/referenced ACL metadata) from an online path using tenant-partitioned pre-filtered hybrid search + rerank, continuous-batching GPU workers with prefix/KV-cache awareness, and token-aware reservation quotas."
- **Level 4 (Direct Rescue):** "Build an async event-driven ingestion pipeline (content-hash diffing -> chunk -> embed -> upsert into tenant-partitioned vector + BM25 indexes with indexed ACL group tokens plus fast query-time ACL verification); on the online path, reserve estimated tokens via a tenant TPM limiter, run pre-filtered hybrid search + RRF + cross-encoder rerank (<150ms), stream via SSE from continuous-batching GPU servers (PagedAttention + prefix-aware routing, optional prefill/decode split) with input/output guardrails, inline chunk citations, and async trace/eval logging."

## Optimal Clarifying Questions (Candidate Checklist)

- **Self-hosted GPUs vs. external APIs:** Are we serving open-weight LLMs on our own GPU cluster, routing to external APIs, or hybrid? Default assumption: primary self-hosted GPU cluster for privacy/cost/latency, with optional external API fallback on overflow.
- **Tenant isolation and per-user ACL strictness:** Must retrieval enforce per-user document ACLs before chunks reach the LLM, and how fast must permission revocations take effect? Default assumption: strict zero cross-tenant/ACL leakage at retrieval and caching; immediate (seconds) revocation enforcement, 1-5 min document-edit freshness.
- **Latency SLOs and token distributions:** What are the TTFT, streaming decode speed, retrieval latency, and typical prompt/output token lengths? Default assumption: <150ms p95 retrieval, <400ms p95 TTFT, >40 tok/s decode; ~4K avg prompt (32K max), ~500 avg output tokens.
- **Scale, corpus size, and skew:** What is avg/peak QPS, total indexed chunks across how many tenants, and document churn rate? Default assumption: 20K QPS avg / 50K peak across 10K tenants, 100M chunks (skewed up to 10M chunks for huge tenants), 150-300 doc updates/s.
- **Citations, guardrails, and quotas:** Are inline source citations, prompt/output safety guardrails, per-tenant TPM rate limits, and trace logging in scope (while model training/fine-tuning is out of scope)? Default assumption: yes.

## Ground Truth Architecture & Reference Solution (45-Min Reasonable)

### Back-of-the-Envelope Reference Math

- **Read / Write QPS & Token Throughput:**
  - Online RAG queries: 20K QPS avg, 50K QPS peak across 10K tenants.
  - Concurrent open SSE streams (500 avg output tokens / 50 tok/s = ~10s duration): ~200K concurrent streams avg, ~500K concurrent streams peak.
  - Cluster token throughput:
    - Avg (20K QPS): 20K * 4,000 = 80M input (prefill) tok/s; 20K * 500 = 10M output (decode) tok/s.
    - Peak (50K QPS): 50K * 4,000 = 200M input tok/s; 50K * 500 = 25M output tok/s.
  - Async document ingestion writes: 150-300 docs/s avg * ~10 chunks/doc = ~1,500-3,000 chunk upserts/s avg (bursting 10x to ~30K chunks/s during onboarding).
- **Search Index & Corpus Storage:**
  - Raw vectors (100M chunks * 1,536 dims * 2 B float16): ~307 GB raw; with HNSW graph/index overhead (~2x-3x) = ~600 GB - 1 TB.
  - Chunk text + metadata (100M * ~2 KB) = ~200 GB; BM25 inverted index + ACL postings = ~200-300 GB.
  - Total active search footprint: ~1.2-1.5 TB logical (~3.5-4.5 TB at 3x replication) -> fits in RAM/NVMe across ~30-40 search nodes (128-256 GB RAM each).
- **Bandwidth:**
  - Streaming token egress: 10M output tok/s avg * ~4 B/tok = ~40 MB/s avg (~100 MB/s peak) - negligible network bandwidth; the real bottleneck is **GPU compute (prefill) and HBM memory bandwidth / KV-cache RAM (decode)**.
- **Hot GPU / KV-Cache Memory Estimate:**
  - For a 70B-class GQA model in FP16 (~320 KB KV cache per token: 80 layers * 8 KV heads * 128 head_dim * 2 * 2 B), one 4,500-token active sequence needs ~1.44 GB KV cache (~0.72 GB with FP8 KV cache).
  - One 8xH100 node (640 GB HBM, ~140 GB weights -> ~500 GB free KV cache with PagedAttention) serves ~350 concurrent active sequences (~15K-20K output tok/s) -> 25M peak output tok/s sizes to ~1,200-1,600 8-GPU nodes (or proportionally fewer for 8B-32B / MoE model tiers).

### Core API & Data Model (Entities, Keys & Sharding)

- **Core APIs:**
  - `POST /v1/chat/completions` (`tenant_id, user_id, model, query, filters`, returns `text/event-stream` SSE of token deltas + final `citations[]` + `usage{prompt_tokens, completion_tokens}`)
  - `POST /v1/ingest/events` (internal CDC/webhook: `tenant_id, doc_id, event_type: upsert | delete | acl_update, content_uri, acl_principals[]`)
  - `GET /v1/tenants/{tenant_id}/usage` (TPM quota & token cost ledger)
- **Storage Choices & Rationale:**
  - **Hybrid Search Cluster (e.g., Elasticsearch/OpenSearch or Qdrant/Milvus + BM25) partitioned by `tenant_id`:** Dedicated shards for the top ~100 mega-tenants (1M-10M chunks each) and shared multi-tenant shards (routed by `tenant_id`) for the long tail of ~9,900 smaller tenants.
  - **Fast Relational/Graph ACL Store + Redis Cache (Zanzibar/ReBAC-style or group-membership cache):** Resolves a user's current `principal_ids` (user + groups) in <5ms at query time so permission revocations take effect immediately without re-embedding documents.
  - **PostgreSQL / S3 for Raw Documents & Chunk Versions + ClickHouse/OLAP for Trace/Eval Logs:** Separates durable document state and observability from the low-latency serving path.
- **Data Model & Keys:**
  - Search chunk record (partitioned by `tenant_id`): PK `(tenant_id, doc_id, chunk_index, doc_version)`, fields `(text, embedding_fp16[1536], acl_group_ids[], updated_at, is_active)`.
  - ACL store: `user_groups(tenant_id, user_id) -> Set<group_id>` and `doc_acls(tenant_id, doc_id) -> Set<group_id>` (authoritative query-time check).

### End-to-End Architecture Flow (ASCII Diagram + Write/Read Paths)

```text
  [OFFLINE / ASYNC INGESTION]
  SaaS Webhooks/CDC -> Kafka -> Parser & Content-Hash Differ -> Chunker
       -> Embedding GPU Batch -> Atomic Dual Upsert (Vector + BM25 Indexes)
                                 (ACL-only changes update metadata/ACL DB,
                                  NEVER re-embedding chunks!)

  [ONLINE STREAMING RAG PATH]
  Client (Web / IDE)
        | (HTTPS + SSE Stream)
        v
  +-----------------------------+
  | API Gateway + Auth +        | <-- Redis Two-Phase TPM Quota Limiter
  | Input Guardrail (Fast PII / |     (Reserve Est -> Reconcile Actual)
  | Prompt-Injection Check)     |
  +-----------------------------+
        |
        v
  +-----------------------------+     1. Resolve user groups (<5ms)
  | RAG Orchestrator            | ---> [ACL Service / Redis Group Cache]
  | (Query Embed -> Hybrid      |     2. Pre-filtered Vector + BM25 (<80ms)
  |  RRF -> Rerank -> Prompt)   | ---> [Tenant-Sharded Hybrid Search]
  +-----------------------------+     3. Cross-Encoder Rerank (<50ms)
        | (grounded prompt + chunk IDs)
        v
  +-----------------------------+
  | Prefix-Aware LLM Router     | (routes shared tenant/system prefixes)
  +-----------------------------+
        |
        v
  +-----------------------------+     async trace/eval/usage logs
  | GPU Inference Fleet (vLLM / | ---> [Kafka -> ClickHouse / Billing]
  | Continuous Batching +       |
  | PagedAttention / P-D Split) |
  +-----------------------------+
        | token stream -> Streaming Output Guardrail -> SSE to Client
```

- **Async Ingestion Path (1-5 Min Freshness):**
  1. Document edit arrives via CDC/webhook -> Kafka. Parser extracts text, splits into semantic chunks (~400-500 tokens with overlap), and computes per-chunk content hashes.
  2. **Content-hash diffing** re-embeds only changed chunks (editing page 12 of a 40-page PDF re-embeds ~2 chunks, not 80).
  3. Indexer writes new chunks with `doc_version = v+1` to both Vector and BM25 indexes, atomically flips the document's active version pointer (or deletes stale `doc_version <= v` chunks), preventing orphaned stale chunks.
  4. **Bulk ACL change** (removing a 500-person group from a folder) updates only the ACL Service / lightweight ACL metadata (never re-embedding text).
- **Online RAG & Streaming Path (<150ms Retrieval, <400ms TTFT):**
  1. Gateway authenticates `(tenant_id, user_id)`, reserves estimated tokens (`prompt_est + max_output_tokens`) in the Redis TPM rate limiter, and runs a lightweight input guardrail (regex/fast classifier, <15ms).
  2. Orchestrator resolves the user's live `principal_ids` from the ACL Service (<5ms) and runs **pre-filtered hybrid search** within the tenant's shard: dense ANN vector search (with HNSW/IVF inline bitmap pre-filtering on `acl_group_ids`) AND BM25 lexical search in parallel.
  3. Combine dense + lexical top-50 candidates via Reciprocal Rank Fusion (RRF), run a fast **live ACL double-check** against the authoritative ACL cache (catching sub-second revocations), and pass top-20 through a GPU cross-encoder reranker to pick the final top-5 chunks (<150ms total).
  4. Orchestrator builds a prompt instructing inline `[chunk_id]` citations and routes via a **prefix-aware router** (maximizing KV-cache prefix reuse scoped strictly within the same tenant) to the GPU Inference Fleet.
  5. GPU engine (vLLM/TRT-LLM style) uses **continuous (iteration-level) batching** + **PagedAttention** (virtualized KV-cache blocks eliminating fragmentation) and optional **prefill/decode disaggregation** so 30K-token summarization prefills never stall short Q&A decodes.
  6. Tokens stream through a buffered sliding-window output guardrail (catching PII/policy violations before flushing sensitive spans) over SSE to the client; on stream finish, actual tokens reconcile against the TPM reservation and traces log asynchronously.

### Deep-Dive Ground Truth & 45-Min Scope Boundary

- **Core Bottleneck 1 - ACL-Safe Retrieval Without Empty Top-K:** Post-filtering top-50 ANN results fails catastrophically when an intern can only read 0.5% of chunks (all 50 get dropped -> 0 results). Solve via **pre-filtered ANN** (filtered HNSW graph traversal or IVF-PQ with inline ACL bitmap filter) paired with tenant sharding, PLUS a fast final **query-time ACL check** against the live ACL store so revoked permissions block access within seconds even if index ACL tags lag slightly. Never share semantic caches across users with different ACL sets (key any response cache by `(tenant_id, acl_fingerprint_hash)` or skip semantic caching in favor of strictly tenant-scoped KV prefix caching).
- **Core Bottleneck 2 - GPU Scheduling for <400ms TTFT + >40 tok/s Decode:** Prefill (processing the 4K-30K prompt) is **compute-bound**, while decode (generating 1 token at a time) is **HBM memory-bandwidth-bound**. Static batching wastes GPUs waiting for the longest sequence. Use **continuous batching** (slot new requests in on every decode step), **PagedAttention** (eliminates 60%+ KV-cache memory waste), **chunked prefill** (slices a 30K prompt into 512-token chunks interleaved with decodes so short requests never stall), and **prefill/decode disaggregation** at scale (dedicated prefill GPUs hand off KV cache over RDMA/NVLink to decode GPUs).
- **Core Bottleneck 3 - Token Quotas & Streaming Guardrails:** Since output length is unknown upfront, use **two-phase TPM reservation** (reserve `input_tokens + max_tokens` before inference; refund `max_tokens - actual_output_tokens` on completion). Run fast parallel input checks (<15ms) during retrieval, and run streaming output PII/policy checks over a tiny ~5-10 token lookahead buffer (adding <100ms while preserving SSE feel and masking leaks before bytes reach the browser).
- **45-Min Scope Boundary (What Is Over-Engineering):** Do NOT design LoRA/RLHF model training pipelines, custom FlashAttention CUDA kernels, enterprise IdP/Okta implementations, 100 individual SaaS connector adapters, or multi-turn agentic code-execution sandboxes.

### Grading Bar (Hire vs. No Hire Signals)

- **Hire Signals:**
  - Enforces strict tenant + per-user ACLs via **pre-filtered hybrid search** (dense + BM25 + RRF + rerank) plus live query-time revocation verification, explicitly diagnosing why post-filtering returns empty results and why naive semantic caching leaks private data.
  - Separates prefill (compute-bound, TTFT) from decode (memory-bandwidth-bound, tok/s) and applies continuous batching, PagedAttention, and chunked prefill or prefill/decode disaggregation to handle 30K-token bursts cleanly.
  - Decouples incremental ingestion (content-hash diffing, atomic dual-index updates, ACL updates without re-embedding) and solves unknown output lengths with two-phase TPM reservation/reconciliation.
- **Lean No Hire Signals:**
  - Post-filters top-K vector results by ACL (returning 0 results for restricted users) or shares a global semantic cache across tenants/users.
  - Uses static GPU batching or treats LLM inference as a black-box synchronous REST call without addressing TTFT vs. decode throughput or KV-cache memory limits.
  - Re-embeds entire documents or millions of chunks on small edits or folder ACL changes, or blocks streaming responses until the entire 800-token answer finishes generating.
