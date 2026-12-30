# Rolling Time-Series Metrics Aggregator - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** In-memory rolling-window metrics collector supporting three metric types (counters, gauges, and latency/distribution observations) keyed by metric name plus optional label set, governed by an injectable monotonic integer-ms clock over a configurable `window_ms` with fixed sub-window granularity, supporting queries for rolling counter total and rate per second, latest/min/max/average gauge values, and approximate p50/p95/p99 latency percentiles.
- **Out of scope:** HDR histogram bounded-relative-error bucketing across multi-order-of-magnitude latency ranges (held as a wrench), periodic background snapshot export to Prometheus/StatsD (held as a wrench), disk persistence, PromQL expression parsing, and cross-host metric aggregation.

## Opening Prompt (Given Upfront)

Design an in-memory rolling time-series metrics aggregator that collects counters, gauges, and latency observations tagged by metric name and label sets over a configurable rolling time window. Callers should be able to record events continuously and query rolling totals, per-second rates, gauge summaries, and approximate latency percentiles (such as p50, p95, and p99) without storing unbounded event history.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - A metric series is uniquely identified by `(metric_name, labels)` where `metric_name` is a non-empty string and `labels` is an optional mapping of string keys to string values (order of label keys does not matter: `{"env": "prod", "region": "us"}` equals `{"region": "us", "env": "prod"}`).
  - Supported metric types:
    - **Counter:** monotonically increasing additive counts (`increment(name, delta=1, labels=None)`).
    - **Gauge:** point-in-time numeric readings that can go up or down (`set_gauge(name, value, labels=None)`).
    - **Latency / Distribution:** non-negative numeric observations (`observe(name, value_ms, labels=None)`) queried for count, average, and percentiles (`p50`, `p95`, `p99`, or arbitrary `percentile(p)`).
  - A metric name should belong consistently to one metric type (recording a gauge under an existing counter name raises `TypeError` or `ValueError`).
- **Core Business Rules & Limits**
  - Rolling window configuration: constructor accepts `window_ms` (total rolling horizon, e.g., `60_000` ms) and `bucket_ms` (granularity, e.g., `1_000` ms, dividing `window_ms` evenly, or default bucket count if omitted).
  - Window expiry: only observations within the current rolling window contribute to counter totals, rates, gauge window summaries, and percentiles. Data older than `window_ms` rolls off automatically when time advances, with no background timer needed.
  - Rate calculation: `get_rate_per_sec(name, labels=None)` returns `rolling_total / (window_ms / 1000.0)` (or elapsed window if explicitly agreed; fixed `window_ms / 1000.0` is standard and avoids initial-spike artifacts).
  - Percentiles: approximate percentiles are explicitly acceptable (and preferred over keeping every raw sample indefinitely) as long as memory per active series is bounded O(1) with respect to request volume.
  - Optional label-subset aggregation: in the baseline, querying by exact `(name, labels)` is required; aggregating across all series matching a subset of labels (e.g., all regions for `http_latency_ms`) is a nice bonus if clean, otherwise confirm exact-match first and mention subset aggregation if time permits.
- **Exact Boundaries & Edge Cases**
  - Validation: `window_ms <= 0`, `bucket_ms <= 0`, `window_ms % bucket_ms != 0`, negative counter `delta`, negative latency observation, NaN/Inf values, or percentile `p` outside `[0.0, 100.0]` (standard `0.0 <= p <= 100.0` scale) must raise `ValueError`.
  - Window boundary: an event recorded in a time slot whose age exceeds `window_ms` is excluded once `clock()` advances past the rolling horizon (if the clock jumps forward by more than `window_ms`, all old buckets reset cleanly rather than leaving stale wraparound data!).
  - Querying an unknown series or a series whose entire window has expired returns `CounterSummary(total=0.0, rate_per_sec=0.0)` for counters and `None` for gauge/percentile summaries (never crashing with division-by-zero or empty-list errors).
  - Single-sample percentile: if only one observation `x` exists in the window, p50, p95, and p99 all return `x` (or its bucket approximation).
- **API, Return Values & Error Contracts**
  - `MetricsAggregator(window_ms: int, bucket_ms: int = 1000, clock: Callable[[], int] | None = None)`
  - `increment(name: str, delta: float = 1.0, labels: dict[str, str] | None = None) -> None`
  - `set_gauge(name: str, value: float, labels: dict[str, str] | None = None) -> None`
  - `observe(name: str, value: float, labels: dict[str, str] | None = None) -> None`
  - `get_counter(name, labels=None) -> CounterSummary` (total, rate_per_sec)
  - `get_gauge(name, labels=None) -> GaugeSummary | None` (latest, min, max, avg, count)
  - `get_percentiles(name, percentiles=(50, 95, 99), labels=None) -> dict[float, float] | None` (plus count/avg if helpful)
- **Time, Persistence & Concurrency Scope**
  - Injectable monotonic integer-ms clock (`clock: Callable[[], int] | None = None`, defaulting to monotonic ms) drives all bucket rollover deterministically with zero sleeps.
  - Purely in-memory; single-threaded baseline is fine, with per-series locking probed after baseline works.
- **Scale & Non-Functional Targets**
  - Recording (`increment`, `set_gauge`, `observe`) must be O(1) time and O(1) bounded memory per series regardless of how many millions of events arrive inside the window.
  - Querying a series runs in O(B) time where B is the fixed number of time buckets (`window_ms // bucket_ms`), completely independent of raw event count.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Time-window expiration design: fixed-size circular time buckets indexed by `(now // bucket_ms) % num_buckets` with slot-epoch validation (O(1) write, bounded memory) vs. storing raw timestamped samples (exact, but O(N) memory at high QPS).
- Latency percentile approximation strategy inside each time bucket: fixed configurable histogram bucket edges with linear interpolation vs. per-bucket bounded reservoir sampling merged on query, and the accuracy vs. memory tradeoffs of each.
- Handling large clock jumps (`now` advances by `>= window_ms` between writes): resetting buckets lazily using each bucket's stored `bucket_id = now // bucket_ms` vs. looping across all elapsed steps.
- Label-set cardinality & indexing: canonicalizing `tuple(sorted(labels.items()))` as a hashable key vs. also building an inverted label index for wildcard/subset queries (and guarding against unbounded high-cardinality labels like `user_id`).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Wide Latency Range with Bounded Relative Error):** Latencies span from 0.2 ms cache hits to 15,000 ms cold timeouts, so uniform histogram buckets either waste memory or lose precision at low latencies. Ask how to design logarithmic/HDR-style bucketing (significant digits / exponential sub-buckets) that guarantees bounded relative error (for example, within 1%) across the entire range.
- **Wrench 2 (Periodic Snapshot Export & Cardinality Cap):** Add a `export_snapshot()` method that captures a consistent read-only summary across all active series for an observability agent, plus a configurable `max_series` cap to protect the service from OOM when a caller accidentally passes a high-cardinality label like `request_id`.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose your collector receives 50,000 latency observations per second over a 60-second window, and then traffic pauses for 120 seconds before a query arrives. What does your code do with memory during the burst and with stale buckets after the 120-second gap?
- **Level 2 (Constraint/Property):** Tagging each reusable time slot with its monotonic time-slot ID (`now // bucket_ms`) lets both writers and readers detect and ignore or reset stale wraparound data in O(1) per slot without looping over skipped idle seconds.
- **Level 3 (Conceptual Pivot):** Canonicalize `(name, tuple(sorted(labels.items())))` to a per-series object holding a fixed-length ring of `num_buckets = window_ms // bucket_ms` slots; each slot stores its `slot_id` plus bounded aggregates (sum/count/min/max, or fixed histogram counts / bounded reservoir), and queries merge only slots where `current_slot - slot.slot_id < num_buckets`.
- **Level 4 (Direct Rescue):** Define `slot_id = clock() // bucket_ms` and `idx = slot_id % num_buckets`. In each series, keep `buckets = [Bucket(slot_id=-1, ...) for _ in range(num_buckets)]`. On write, fetch `b = buckets[idx]`; if `b.slot_id != slot_id`, reset `b` and set `b.slot_id = slot_id`; then update `b`'s counter/gauge/histogram-or-reservoir. On query at `now_slot = clock() // bucket_ms`, iterate `b in buckets`, skip any `b` with `b.slot_id < 0` or `now_slot - b.slot_id >= num_buckets`, combine active buckets, and compute totals/rates/percentiles (returning `None` if active count is 0).

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Bounded memory vs. exact percentiles:** "Is approximate percentile estimation (bounded per-bucket reservoir or fixed histogram) preferred over storing every raw event so memory stays O(1) per series?" (Default assumption: yes, bounded per-bucket reservoir or histogram.)
- **2. Window rollover and large clock jumps:** "If the clock jumps forward by more than `window_ms` with zero writes in between, must queries immediately exclude all stale wraparound buckets without background sweeps?" (Default assumption: yes, tag every ring slot with `slot_id = now // bucket_ms`.)
- **3. Rate denominator convention:** "Should `rate_per_sec` divide the rolling counter total by fixed `window_ms / 1000.0`?" (Default assumption: yes, avoids noisy initial spikes.)
- **4. Label normalization and metric type conflict:** "Do label dicts with identical key-value pairs in different insertion orders map to the same series, and should reusing a counter name as a gauge raise `TypeError`/`ValueError`?" (Default assumption: yes, canonicalize `tuple(sorted(labels.items()))` and enforce one type per metric name.)
- **5. Empty/expired query responses:** "What should queries return when a series is unknown or fully expired?" (Default assumption: `CounterSummary(0.0, 0.0)` for counters; `None` for gauges and percentiles.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
CounterSummary / GaugeSummary (frozen dataclasses)
MetricType (Enum: COUNTER, GAUGE, LATENCY)

_Slot (per time bucket inside a series ring)
  +-- slot_id: int              (-1 when unused)
  +-- count / total / min_val / max_val / latest: float
  +-- samples: list[float]      (Algorithm R bounded reservoir for latency)

MetricsAggregator
  +-- _window_ms / _bucket_ms / _num_buckets: int
  +-- _clock: Callable[[], int]
  +-- _types: dict[str, MetricType]
  +-- _series: dict[tuple[str, tuple[tuple[str, str], ...]], list[_Slot]]
  +-- increment(name, delta=1.0, labels=None) -> None
  +-- set_gauge(name, value, labels=None) -> None
  +-- observe(name, value, labels=None) -> None
  +-- get_counter / get_gauge / get_percentiles(...)
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses one unified ring of `num_buckets` `_Slot` objects per series with slot-epoch tagging (`slot_id = now // bucket_ms`), handling arbitrarily large idle gaps in O(1) without background ticker threads.
- Uses a bounded per-bucket reservoir (`reservoir_size`, e.g. 64 samples via Algorithm R) merged at query time for approximate percentiles instead of hand-coding HDR histogram sub-bucket bit math in 45 minutes (HDR is Wrench 1).
- Enforces exact label-set matching via canonical sorted tuples rather than building a full inverted label index and PromQL query parser.

### Data Structures, Invariants & Complexity

- **Backing structures:** `dict[SeriesKey, list[_Slot]]` where each ring has fixed length `B = window_ms // bucket_ms`; `dict[str, MetricType]` enforcing metric-type consistency.
- **Key invariants:**
  - Slot index is `slot_id % B` where `slot_id = clock() // bucket_ms`.
  - A slot is live at `now_slot = clock() // bucket_ms` iff `slot.slot_id >= 0 and now_slot - slot.slot_id < B`.
  - Writing to a slot whose `slot.slot_id != slot_id` resets all aggregates in O(1) before recording, eliminating wraparound corruption.
  - Every `observe` caps `len(slot.samples) <= reservoir_size`, keeping memory strictly O(B * reservoir_size) per series regardless of event volume.
- **Complexity:** O(1) time for `increment`, `set_gauge`, `observe`; O(B) for `get_counter` and `get_gauge`; O(B * R log(B * R)) bounded constant time for `get_percentiles` (with fixed B and reservoir size R).

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CounterSummary:
    total: float
    rate_per_sec: float


@dataclass(frozen=True)
class GaugeSummary:
    latest: float
    min_val: float
    max_val: float
    avg: float
    count: int


@dataclass
class _Slot:
    slot_id: int = -1
    count: int = 0
    total: float = 0.0
    min_val: float = math.inf
    max_val: float = -math.inf
    latest: float = 0.0
    latest_ts: int = -1
    samples: list[float] = field(default_factory=list)


class MetricsAggregator:
    def __init__(self, window_ms: int, bucket_ms: int = 1000, clock: Callable[[], int] | None = None, reservoir_size: int = 64, rng: random.Random | None = None) -> None:
        if window_ms <= 0 or bucket_ms <= 0 or window_ms % bucket_ms != 0 or reservoir_size <= 0:
            raise ValueError("invalid window or bucket configuration")
        self._window_ms, self._bucket_ms = window_ms, bucket_ms
        self._num_buckets, self._res_size = window_ms // bucket_ms, reservoir_size
        self._clock = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self._rng = rng or random.Random(0)
        self._types: dict[str, str] = {}
        self._series: dict[tuple[str, tuple[tuple[str, str], ...]], list[_Slot]] = {}

    def _key(self, name: str, mtype: str, labels: dict[str, str] | None) -> tuple[str, tuple[tuple[str, str], ...]]:
        if not name:
            raise ValueError("metric name must be non-empty")
        existing = self._types.get(name)
        if existing is not None and existing != mtype:
            raise TypeError(f"metric {name} already registered as {existing}")
        self._types[name] = mtype
        return name, tuple(sorted((labels or {}).items()))

    def _slot_for_write(self, key: tuple[str, tuple[tuple[str, str], ...]], now: int) -> _Slot:
        ring = self._series.setdefault(key, [_Slot() for _ in range(self._num_buckets)])
        sid = now // self._bucket_ms
        slot = ring[sid % self._num_buckets]
        if slot.slot_id != sid:
            slot.__dict__.update(_Slot(slot_id=sid).__dict__)
        return slot

    def _active_slots(self, name: str, labels: dict[str, str] | None) -> list[_Slot]:
        ring = self._series.get((name, tuple(sorted((labels or {}).items()))))
        if not ring:
            return []
        now_sid = self._clock() // self._bucket_ms
        return [s for s in ring if s.slot_id >= 0 and 0 <= now_sid - s.slot_id < self._num_buckets]

    def increment(self, name: str, delta: float = 1.0, labels: dict[str, str] | None = None) -> None:
        if not math.isfinite(delta) or delta < 0:
            raise ValueError("delta must be finite and non-negative")
        slot = self._slot_for_write(self._key(name, "counter", labels), self._clock())
        slot.total += delta
        slot.count += 1

    def set_gauge(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        if not math.isfinite(value):
            raise ValueError("value must be finite")
        now = self._clock()
        slot = self._slot_for_write(self._key(name, "gauge", labels), now)
        slot.total += value
        slot.count += 1
        slot.min_val = min(slot.min_val, value)
        slot.max_val = max(slot.max_val, value)
        slot.latest, slot.latest_ts = value, now

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        if not math.isfinite(value) or value < 0:
            raise ValueError("latency must be finite and non-negative")
        slot = self._slot_for_write(self._key(name, "latency", labels), self._clock())
        slot.count += 1
        if len(slot.samples) < self._res_size:
            slot.samples.append(value)
        else:
            j = self._rng.randrange(slot.count)
            if j < self._res_size:
                slot.samples[j] = value

    def get_counter(self, name: str, labels: dict[str, str] | None = None) -> CounterSummary:
        total = sum(s.total for s in self._active_slots(name, labels))
        return CounterSummary(total=total, rate_per_sec=total / (self._window_ms / 1000.0))

    def get_gauge(self, name: str, labels: dict[str, str] | None = None) -> GaugeSummary | None:
        slots = [s for s in self._active_slots(name, labels) if s.count > 0]
        if not slots:
            return None
        cnt = sum(s.count for s in slots)
        newest = max(slots, key=lambda s: (s.latest_ts, s.slot_id))
        return GaugeSummary(newest.latest, min(s.min_val for s in slots), max(s.max_val for s in slots), sum(s.total for s in slots) / cnt, cnt)

    def get_percentiles(self, name: str, percentiles: tuple[float, ...] = (50, 95, 99), labels: dict[str, str] | None = None) -> dict[float, float] | None:
        if any(not math.isfinite(p) or p < 0.0 or p > 100.0 for p in percentiles):
            raise ValueError("percentiles must be in [0, 100]")
        vals = sorted(v for s in self._active_slots(name, labels) for v in s.samples)
        if not vals:
            return None
        return {p: vals[min(len(vals) - 1, math.ceil((p / 100.0) * len(vals)) - 1)] if p > 0 else vals[0] for p in percentiles}
```

### Must-Pass Verification & Edge-Case Tests

- **1. Rolling window eviction and large clock-jump safety:** With `window_ms=10_000`, `bucket_ms=1_000`, increment `"reqs"` by 5 at `t=0` and 3 at `t=5_000`; at `t=9_500` total is 8 (`rate=0.8/s`); at `t=10_000` total drops to 3; jump to `t=500_000` and assert total is `0.0` (zero wraparound stale data).
- **2. Label order canonicalization and isolation:** Increment with `{"a": "1", "b": "2"}` and `{"b": "2", "a": "1"}` and assert they aggregate into one series, separate from `{"a": "1"}`.
- **3. Metric type conflict enforcement:** Call `increment("cpu")` then `set_gauge("cpu", 0.5)`; assert `TypeError` is raised.
- **4. Single-sample and empty percentile/gauge boundaries:** Query unknown series -> `CounterSummary(0.0, 0.0)` and `None` for gauge/percentiles; observe one latency `42.0` -> `p50 == p95 == p99 == 42.0`.
- **5. Bounded memory under high volume:** Record 10,000 latency observations into one bucket and assert the stored sample count stays capped at `reservoir_size` while `p50`/`p95` stay within reasonable error of the true distribution.
