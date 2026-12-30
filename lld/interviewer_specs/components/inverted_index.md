# In-Memory Inverted Index and Search Engine - Interviewer Spec

- **Source:** lld/components/todo_inverted_index.py
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - In-memory full-text search index supporting incremental document adds, replacements, and deletions.
  - Boolean `AND` (`search_all`), boolean `OR` (`search_any`), exact consecutive phrase search (`search_phrase`), and TF-IDF ranked search (`search_ranked`).
  - Deterministic lowercase alphanumeric tokenization and exact TF-IDF scoring with deterministic tie-breaking.
- **Out of scope:**
  - Okapi BM25 ranking, proximity search within K tokens, prefix wildcards, stop-word filtering, and snippet highlighting (save for follow-up wrenches).
  - Stemming/lemmatization, disk persistence, or concurrent read/write locking.

## Opening Prompt (Given Upfront)

Design and implement an in-memory full-text search index over text documents. Callers should be able to add, update, and delete documents by ID, run boolean AND/OR queries, run exact consecutive phrase queries, and retrieve top-K ranked results using TF-IDF scoring. Clarify tokenization, ranking math, update behavior, and edge cases before designing your API and index structures.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - Documents are identified by non-empty string IDs (`doc_id: str`) and hold raw text (`text: str`).
  - Tokenization normalizes text to lowercase and extracts alphanumeric runs matching regex `[a-z0-9]+` (for example, `"Hello, World! C++ 2026"` -> `["hello", "world", "c", "2026"]`). No stemming or stop-word removal.
  - Ranked search returns a list of frozen dataclasses `SearchHit(doc_id: str, score: float)`.
- **Core Business Rules & Limits**
  - `add_document(doc_id, text)`: indexes `text` under `doc_id`. If `doc_id` already exists, cleanly replaces its previous content so tokens and phrases from the old text no longer match, and `__len__()` stays unchanged.
  - `delete_document(doc_id)`: removes `doc_id` and all of its indexed occurrences so deleted documents never appear in future queries or inflate document frequency counts. Returns `True` if `doc_id` existed, `False` otherwise.
  - `search_all(query)`: returns sorted `doc_id`s containing ALL tokenized terms in `query`.
  - `search_any(query)`: returns sorted `doc_id`s containing AT LEAST ONE tokenized term in `query`.
  - `search_phrase(phrase)`: returns sorted `doc_id`s where the tokenized sequence of `phrase` appears consecutively in exact order (preserving duplicate terms in the phrase, e.g., `"to be or not to be"`).
  - `search_ranked(query, limit=10)`: scores documents containing at least one query token using exact TF-IDF:
    - Let `N` be the total number of indexed documents (`len(index)`).
    - For each unique query token `t` present in document `d` (where `total_tokens(d) > 0`):
      - `tf(t, d) = count(t in d) / total_tokens(d)`
      - `idf(t) = math.log((1 + N) / (1 + df(t))) + 1.0`, where `df(t)` is the number of indexed documents containing `t` (natural logarithm `math.log`).
    - `score(d) = sum(tf(t, d) * idf(t) for unique token t in query)`.
    - Returns up to `limit` `SearchHit` entries ordered by `(-score, doc_id)` (descending score, ties broken by ascending `doc_id`).
  - `__len__()`: returns the number of currently indexed documents.
- **Exact Boundaries & Edge Cases**
  - Empty `doc_id` (`""`) in `add_document` raises `ValueError`.
  - `limit <= 0` in `search_ranked` raises `ValueError`.
  - Queries or phrases that produce zero tokens after tokenization (e.g., `""`, `"   "`, `"!!!"`, `"---"`) return `[]` for `search_all`, `search_any`, `search_phrase`, and `search_ranked`.
  - Documents with zero alphanumeric tokens (e.g., `"..."`) may still be added (`len(index)` includes them in `N`), must never cause division-by-zero in TF-IDF, and will not match token queries.
  - Updating a document or deleting a document must clean up stale term counts so `df(t)` and `N` remain exact for subsequent TF-IDF scores and phrase queries.
  - Deleting an absent `doc_id` or deleting twice returns `False` without raising.
  - Phrase matching is directional and consecutive: `"hashing distributed"` does NOT match `"distributed hashing"`, and `"a b"` does NOT match `"a x b"`.
- **API, Return Values & Error Contracts**
  - `SearchHit(doc_id: str, score: float)` (frozen dataclass).
  - `InvertedIndex()`: empty index.
  - `add_document(doc_id: str, text: str) -> None`: raises `ValueError` if `doc_id == ""`.
  - `delete_document(doc_id: str) -> bool`: returns `True` if existed, else `False`.
  - `search_all(query: str) -> list[str]`: sorted matching `doc_id`s.
  - `search_any(query: str) -> list[str]`: sorted matching `doc_id`s.
  - `search_phrase(phrase: str) -> list[str]`: sorted matching `doc_id`s.
  - `search_ranked(query: str, limit: int = 10) -> list[SearchHit]`: raises `ValueError` if `limit <= 0`.
  - `__len__() -> int`: count of indexed documents.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; no disk persistence or clock.
  - Single-threaded baseline; concurrency is out of scope.
- **Scale & Non-Functional Targets**
  - Lookups should query indexed term mappings directly rather than scanning every document's raw text on every search.
  - Updating or deleting a document should only touch tokens belonging to that document, not scan the entire vocabulary.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Positional index vs. separate forward/reverse storage:** Ask how they will support fast exact phrase queries AND clean O(doc tokens) updates/deletions (for example, pairing a positional term -> doc -> positions index with per-document token metadata so deletion does not scan the entire vocabulary).
- **Phrase verification algorithm:** Once candidate documents containing all phrase terms are intersected, ask how they check consecutive positions (shifting position sets by offset `i` and intersecting vs. two-pointer/binary search walk) and how each handles repeated tokens in a phrase like `"to be or not to be"`.
- **Pruning empty vocabulary keys on delete:** Ask whether deleting the last document containing a token should remove that token from the term map so `df(t)` stays clean and memory does not leak over many document replacements.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Okapi BM25 ranking):** "Long documents are getting penalized too hard by raw TF normalization, and repeating a keyword 50 times dominates results unfairly. How would you swap TF-IDF for Okapi BM25 (with tunable `k1`, `b`, and average document length `avgdl`) while keeping incremental adds/deletes O(doc tokens)?"
- **Wrench 2 (Proximity search & prefix wildcards):** "Users want proximity queries (`'distributed hashing'~3`, meaning within 3 tokens) and prefix queries (`'hash*'`). What extra index structure or query logic do you need, and how does it affect update and delete cost?"

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** "Trace updating `d1` from `'alpha beta gamma'` to `'delta epsilon'`. If you only append new postings without tracking which tokens `d1` previously held, what goes wrong in `search_any('alpha')`, `search_phrase('alpha beta')`, and `df('beta')`?"
- **Level 2 (Constraint/Property):** "Boolean queries only need which documents contain each token, TF-IDF also needs token frequency and document length, and exact phrase queries need token positions within each document."
- **Level 3 (Conceptual Pivot):** "Store a positional inverted index mapping `token -> {doc_id: [positions]}` alongside a forward map `doc_id -> (unique_tokens, total_token_count)` so deletion removes only that document's entries in O(unique tokens in doc) and phrase search checks whether any starting position `p` satisfies `p + i in positions[token_i]` for all `i`."
- **Level 4 (Direct Rescue):** "Tokenize with `re.findall(r'[a-z0-9]+', text.lower())`. Keep `_postings: dict[str, dict[str, list[int]]]` and `_doc_meta: dict[str, tuple[set[str], int]]`. In `add_document`, call `delete_document(doc_id)` first if present, then record token positions. For `search_all`, intersect `set(_postings[t])` across query tokens; for `search_phrase`, intersect all phrase tokens first, then verify `any(all((p + i) in pos_sets[i] for i in range(1, len(tokens))) for p in pos_sets[0])`; for `search_ranked`, sum `(len(postings[t][d]) / total_len) * (math.log((1 + N) / (1 + df)) + 1.0)` over unique query tokens and sort by `(-score, doc_id)`."

## Optimal Clarifying Questions (Candidate Checklist)

- **Tokenization rule:** "How should text be tokenized and normalized (case sensitivity, punctuation, numbers, stemming, stop words)?" (Default: lowercase regex `[a-z0-9]+`, no stemming or stop-word removal.)
- **Update and delete semantics:** "If `add_document` is called with an existing `doc_id`, should it replace the document cleanly so stale terms and document frequencies disappear?" (Default: yes; updates and deletes must keep `df(t)` and `len(index)` exact.)
- **Phrase matching rules:** "Must `search_phrase` match tokens consecutively in exact order, including repeated words like `'to be or not to be'`?" (Default: yes, exact consecutive positions.)
- **Exact TF-IDF formula and tie-breaking:** "What exact TF and IDF smoothing formulas apply, and how should tied scores break?" (Default: `tf = count / total_tokens`, `idf = math.log((1 + N) / (1 + df)) + 1.0`, sum over unique query tokens, sort by `(-score, doc_id)`.)
- **Empty/punctuation queries and zero-token docs:** "Should empty or punctuation-only queries return `[]`, and should empty `doc_id` or `limit <= 0` raise `ValueError`?" (Default: yes; zero-token documents still count in `N` without dividing by zero.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
SearchHit (frozen dataclass)
  - doc_id: str
  - score: float

InvertedIndex
  - _postings: dict[str, dict[str, list[int]]]   (token -> doc_id -> sorted positions)
  - _doc_meta: dict[str, tuple[set[str], int]]   (doc_id -> (unique_tokens, total_tokens))
  --------------------------------
  + add_document(doc_id, text) -> None
  + delete_document(doc_id) -> bool
  + search_all(query) -> list[str]
  + search_any(query) -> list[str]
  + search_phrase(phrase) -> list[str]
  + search_ranked(query, limit=10) -> list[SearchHit]
  + __len__() -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- One positional inverted index (`token -> doc_id -> list[int]`) paired with a compact forward index (`_doc_meta`) serves boolean AND/OR, exact phrase search, TF-IDF scoring, and O(doc tokens) deletes/updates in ~65 lines.
- Deleting empty token buckets from `_postings` keeps `df(t) == len(_postings[t])` exact without tombstones or periodic compaction.
- Skip pluggable `Tokenizer`/`Scorer` strategy hierarchies, Lucene-style skip lists, and compressed posting encoders for the 45-minute baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** `_postings: dict[str, dict[str, list[int]]]` stores ascending token offsets per `(token, doc_id)`; `_doc_meta: dict[str, tuple[set[str], int]]` enables O(unique doc tokens) deletion and O(1) document length lookup for TF.
- **Invariants:** Every key in `_postings` maps to a non-empty `dict`; `len(_doc_meta)` is always exact `N`; `add_document` deletes any prior version of `doc_id` first so stale postings never linger; queries yielding zero tokens return `[]`.
- **Thread safety:** Single-threaded baseline; read-heavy concurrent use would add a read-write lock around `_postings` and `_doc_meta`.
- **Complexity:** `add_document` / `delete_document` are O(doc tokens); `search_all` / `search_any` are O(sum of posting list sizes for query terms + M log M sort); `search_phrase` is O(candidate docs * matching positions); `search_ranked` is O(sum of postings + M log M); space is O(total token occurrences).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from dataclasses import dataclass
import math
import re

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class SearchHit:
    doc_id: str
    score: float


class InvertedIndex:
    def __init__(self) -> None:
        self._postings: dict[str, dict[str, list[int]]] = {}
        self._doc_meta: dict[str, tuple[set[str], int]] = {}

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return _TOKEN_RE.findall(text.lower())

    def add_document(self, doc_id: str, text: str) -> None:
        if not doc_id:
            raise ValueError("doc_id must be non-empty")
        if doc_id in self._doc_meta:
            self.delete_document(doc_id)
        tokens = self._tokenize(text)
        unique_tokens: set[str] = set()
        for pos, token in enumerate(tokens):
            unique_tokens.add(token)
            self._postings.setdefault(token, {}).setdefault(doc_id, []).append(pos)
        self._doc_meta[doc_id] = (unique_tokens, len(tokens))

    def delete_document(self, doc_id: str) -> bool:
        meta = self._doc_meta.pop(doc_id, None)
        if meta is None:
            return False
        for token in meta[0]:
            doc_map = self._postings.get(token)
            if doc_map is not None:
                doc_map.pop(doc_id, None)
                if not doc_map:
                    del self._postings[token]
        return True

    def search_all(self, query: str) -> list[str]:
        tokens = set(self._tokenize(query))
        if not tokens:
            return []
        sets = [set(self._postings.get(t, ())) for t in tokens]
        sets.sort(key=len)
        return sorted(set.intersection(*sets))

    def search_any(self, query: str) -> list[str]:
        tokens = set(self._tokenize(query))
        if not tokens:
            return []
        matched: set[str] = set()
        for t in tokens:
            matched.update(self._postings.get(t, ()))
        return sorted(matched)

    def search_phrase(self, phrase: str) -> list[str]:
        tokens = self._tokenize(phrase)
        if not tokens:
            return []
        candidates = self.search_all(phrase)
        matched: list[str] = []
        for doc_id in candidates:
            pos_sets = [set(self._postings[t][doc_id]) for t in tokens]
            if any(
                all((p + offset) in pos_sets[offset] for offset in range(1, len(tokens)))
                for p in pos_sets[0]
            ):
                matched.append(doc_id)
        return matched

    def search_ranked(self, query: str, limit: int = 10) -> list[SearchHit]:
        if limit <= 0:
            raise ValueError("limit must be positive")
        tokens = set(self._tokenize(query))
        if not tokens:
            return []
        n_docs = len(self._doc_meta)
        scores: dict[str, float] = {}
        for token in tokens:
            doc_map = self._postings.get(token)
            if not doc_map:
                continue
            idf = math.log((1 + n_docs) / (1 + len(doc_map))) + 1.0
            for doc_id, positions in doc_map.items():
                total_len = self._doc_meta[doc_id][1]
                if total_len > 0:
                    scores[doc_id] = scores.get(doc_id, 0.0) + (len(positions) / total_len) * idf
        hits = [SearchHit(doc_id=d, score=s) for d, s in scores.items()]
        hits.sort(key=lambda h: (-h.score, h.doc_id))
        return hits[:limit]

    def __len__(self) -> int:
        return len(self._doc_meta)
```

### Must-Pass Verification & Edge-Case Tests

- Run the full suite with `python3 -m lld.components.test_inverted_index`.
- **Validation and punctuation-only queries:** Empty `doc_id` and `limit <= 0` raise `ValueError`; `"!!!"`, `"   "`, `"---"`, and `"..."` return `[]` across all search methods.
- **Boolean AND/OR and exact phrase matching:** `"consistent hashing"` matches consecutive order only (not `"hashing distributed"`), and repeated phrases like `"to be or not to be"` match accurately.
- **Incremental update and delete:** Overwriting `d1` removes old tokens and phrases completely without changing `len(idx)`; deleting `d1` returns `True` once then `False` and decrements `len(idx)`.
- **Exact TF-IDF math and tie-breaking:** Scores match `(count/total) * (log((1+N)/(1+df)) + 1.0)` summed over unique query tokens; identical scores break ties by ascending `doc_id`.
