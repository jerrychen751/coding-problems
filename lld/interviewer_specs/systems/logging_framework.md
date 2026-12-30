# Logging Framework - Interviewer Spec

- **Source:** lld/systems/todo_logging_framework.py
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Ordered log severity levels (`DEBUG < INFO < WARNING < ERROR < FATAL`) with extensibility for custom numeric levels.
  - Structured log records carrying timestamp, log level, logger/source name (optional), thread identifier (optional), and message content.
  - Multiple pluggable output destinations (sinks/appenders): console (stdout/stderr), file (real local file write or injectable stream), and database (mockable/in-memory DB writer interface).
  - Runtime configuration for global minimum log level, attaching/detaching destinations, per-destination minimum level overrides, and customizable message formatting.
  - Thread-safe concurrent logging from multiple threads without interleaved/garbled output lines or crashed callers when a sink fails.
- **Out of scope:**
  - Real SQL/NoSQL database drivers, network log shipping (Kafka/ELK/Datadog), and distributed tracing propagation.
  - Log file rotation, gzip compression, and disk-space eviction in v1 (strong mid-round wrench).
  - Asynchronous non-blocking background worker threads and backpressure policies in v1 (strong mid-round wrench).
  - External config-file hot-reloading daemons and UI log viewers.

## Opening Prompt (Given Upfront)

Design a thread-safe logging framework that supports log levels (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `FATAL`) and logs messages with a timestamp, log level, and message content. It must support multiple output destinations (such as console, file, and database), provide a configuration mechanism for log levels and destinations, handle concurrent logging safely across threads, and remain extensible for new log levels and output destinations.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Log level:** Ordered severity values (`DEBUG=10`, `INFO=20`, `WARNING=30`, `ERROR=40`, `FATAL=50`) so custom intermediate levels (e.g., `AUDIT=25` or `TRACE=5`) can be registered or represented without rewriting filtering logic.
  - **Log record:** Immutable event object containing timestamp, severity level, message string, optional logger name, and optional structured context fields.
  - **Output destination (sink/appender):** Common interface accepting a formatted or structured log record and writing it to a target (console, file, in-memory/stubbed database, or future custom destination), plus an optional per-destination minimum level threshold and formatter.
  - **Logger / Configuration:** Supports configuring a root/default logger (and optionally named loggers sharing or overriding config) with a minimum threshold level and zero or more attached destinations.
- **Core Business Rules & Limits**
  - **Level filtering:** A log entry is emitted if its level is `>= logger_min_level`, and each attached destination additionally filters by `level >= destination_min_level` (if configured). For example, if global level is `INFO`, `DEBUG` is dropped everywhere; if a database destination sets its own threshold to `ERROR`, only `ERROR` and `FATAL` go to the database while `INFO`+ still go to console.
  - **Dynamic reconfiguration:** Callers can change the log level, add a destination, or remove a destination at runtime while other threads are actively logging, without throwing concurrent-modification errors.
  - **Formatting:** Default format is human-readable single-line text such as `[2026-05-01T12:00:00Z] [INFO] message`, and callers can customize formatting (e.g., JSON format vs. plain text) per destination or globally.
  - **Fault isolation:** Logging must never crash the host application. If one destination fails (e.g., disk full or database sink throws an exception), the framework must still deliver the record to all other healthy destinations and handle the sink error gracefully (e.g., optional error callback or fallback stderr notice).
  - **No destinations configured:** Logging when zero destinations are attached is a safe no-op (never raises).
  - **Resource cleanup:** Destinations holding open resources (such as file handles or DB connections) support `flush()` and `close()`; writing to an already-closed destination is safely ignored without raising into host application code.
- **Exact Boundaries & Edge Cases**
  - **Exact threshold boundary:** If `min_level == WARNING`, `WARNING` is logged (`>=`), while `INFO` is filtered out.
  - **Concurrent line integrity:** When 10 threads log simultaneously to the same file or console destination, each complete log line must be written atomically (never interleaved mid-line like `[INFO] hel[ERROR] boomlo`).
  - **Empty or multiline messages:** Empty string messages are allowed (still emit timestamp and level); null/invalid levels are rejected cleanly.
  - **Duplicate destination registration:** Adding the exact same destination instance twice is idempotent (ignored as a no-op) so records are never unintentionally duplicated.
  - **Ordering under concurrency:** Records written to a destination should maintain a consistent non-interleaved write order (timestamp ordering is best-effort under OS thread scheduling, or assigned inside the serialization point if strict monotonic timestamps per sink are desired).
  - **Global state vs. testability:** Even if a convenient default logger exists, callers/tests must be able to construct isolated logger instances cleanly without tests polluting each other.
- **API, Return Values & Error Contracts**
  - **Logging API:** Convenience methods `debug(msg)`, `info(msg)`, `warning(msg)`, `error(msg)`, `fatal(msg)` plus generic `log(level, msg, ...)` so custom levels work seamlessly.
  - **Configuration API:** Methods to set level, add/remove destinations, set formatter, flush, and close.
  - **Return values:** Logging calls return `None` (fire-and-forget); configuration errors (e.g., invalid level or invalid file path at sink setup) fail fast at configuration time.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** Console output, local file writing (injectable stream or temp file in tests), and a mockable in-memory database sink interface.
  - **Time handling:** Inject a clock/timestamp provider so timestamps are deterministic in unit tests.
  - **Concurrency:** Single-process multithreaded; concurrent calls to `log()`, `set_level()`, `add_destination()`, and `remove_destination()` must be completely thread-safe and deadlock-free.
- **Scale & Non-Functional Targets**
  - **Target scale:** Dozens of concurrent application threads logging thousands of messages per second across 1-5 destinations.
  - **Latency expectations:** Filtered-out messages (e.g., `DEBUG` when threshold is `INFO`) should exit immediately with near-zero work (avoid formatting strings or acquiring destination I/O locks for dropped messages).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Singleton vs. injectable Logger instances:** If asked whether `Logger` should be a global singleton or instantiated/managed by a registry, reflect back: "What tradeoffs do you see for ergonomics vs. unit-test isolation and multi-module configuration?"
- **Locking scope (logger-level vs. per-destination locks):** If asked whether to lock once in the logger or give each destination its own lock, ask what happens when a slow database sink blocks while another thread only wants to log to console, and how reconfiguration interacts with logging.
- **Synchronous vs. asynchronous dispatch:** If asked whether `log()` should write synchronously or offload to a background worker thread, ask what tradeoffs they see in latency, crash durability (losing the final `FATAL` log), and complexity within 45 minutes.
- **Extensible log levels:** If asked whether to model levels as a fixed enum or integer-backed level objects, ask how cleanly a user can introduce a custom level like `AUDIT` without editing framework code.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Asynchronous logging with bounded buffer and backpressure):** A slow database destination now takes 50 ms per write and is stalling critical request threads. Convert destination dispatch to non-blocking async delivery with a bounded buffer: what happens when the buffer fills up (drop oldest, drop newest, or block), and how do you guarantee `FATAL` logs and `shutdown()` flush cleanly without losing buffered records?
- **Wrench 2 (Size-based file rotation + log filtering):** The file destination must now rotate to `app.log.1`, `app.log.2`, ... whenever the active file exceeds `max_bytes`, keeping at most `backup_count` archived files, while multiple threads are logging concurrently. How do you rotate atomically without losing or splitting lines?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if Thread 1 calls `log(INFO, ...)` while Thread 2 calls `remove_destination(db_sink)` at the same moment, or if the database sink raises an exception before the file sink gets called?
- **Level 2 (Constraint or property reminder):** Fast-path filtering should drop below-threshold messages before doing formatting or I/O, reconfiguration must not race with destination iteration, and each destination needs isolated error handling and line-level write atomicity.
- **Level 3 (Conceptual pivot):** Separate log record creation, level filtering, formatting, and destination writing into clean interfaces; snapshot the active destinations under a lightweight config lock, then write to each destination under its own sink lock wrapped in per-sink error handling.
- **Level 4 (Direct rescue):** Represent levels with integer severities (`DEBUG=10..FATAL=50`), create an immutable `LogRecord` only after passing `level >= min_level`, snapshot the destination collection under the logger's config lock, and for each destination whose threshold passes, acquire that destination's own write lock, format and emit inside `try/except`, and provide `flush()`/`close()` on every destination.

## Optimal Clarifying Questions (Candidate Checklist)

- **Extensible log levels:** "Should log levels be integer-backed severities (`DEBUG=10..FATAL=50`) so callers can add custom intermediate levels like `AUDIT=25` without editing framework code?" -> Default: yes, integer severity values with `>=` threshold checks.
- **Per-destination filtering and formatting:** "Can each destination override the minimum log level (e.g., `ERROR+` to DB while `INFO+` to console) and supply its own formatter?" -> Default: yes, global logger level acts as a fast-path floor, and each destination applies its own optional `min_level` and `formatter`.
- **Synchronous vs. asynchronous delivery in v1:** "Should v1 write synchronously with per-destination locks for atomic lines and crash durability, leaving async queues as a follow-up?" -> Default: synchronous per-sink writes in v1; async bounded queue is a follow-up wrench.
- **Fault isolation & dynamic reconfiguration:** "If one destination throws an I/O error or another thread adds/removes sinks mid-log, must healthy destinations still receive the message and never crash the caller?" -> Default: yes, snapshot sinks under a brief config lock and isolate each sink write in `try/except`.
- **Testability vs. global singleton:** "Should callers be able to construct isolated `Logger` instances (plus an injectable clock and stream/in-memory sinks) rather than being forced through one global singleton?" -> Default: yes, injectable `Logger` instances with an optional default root logger.

## Ground Truth Design & Reference Solution (45-Min Reasonable)

- **Core Entities & Relationships (Text Class Diagram):**
  - `LogLevel(IntEnum)`: `DEBUG = 10`, `INFO = 20`, `WARNING = 30`, `ERROR = 40`, `FATAL = 50` (accepts any `int` severity for custom levels, plus a level-name registry).
  - `LogRecord` (frozen dataclass): `timestamp: datetime`, `level: int`, `level_name: str`, `message: str`, `logger_name: str`, `thread_name: str`.
  - `LogFormatter(Protocol)`: `format(record: LogRecord) -> str`; `TextFormatter` default (`[ISO-TS] [LEVEL] [logger] message`) and optional `JsonFormatter`.
  - `LogDestination(ABC)`: holds `min_level: int`, `formatter: LogFormatter`, `_lock: Lock`, `_closed: bool`; template `emit(record)` filters level, acquires `_lock`, ignores if closed, formats and calls `_write(formatted, record)`; `flush()`, `close()`.
  - Concrete sinks: `ConsoleDestination(stream)`, `FileDestination(path)`, `InMemoryDbDestination(store)` (each `1 -> 1` with `LogFormatter`).
  - `Logger`: `name: str`, `min_level: int`, `destinations: list[LogDestination]` (`1 -> *`), `clock: Callable[[], datetime]`, `error_handler: Callable[[Exception], None] | None`, `_config_lock: Lock`; methods `set_level`, `add_destination`, `remove_destination`, `log`, `debug`, `info`, `warning`, `error`, `fatal`, `flush`, `close`.
- **Reasonableness & Simplifications vs. Bloated Reference Solutions:**
  - The AlgoMaster reference (`lld/solutions/python/loggingframework/`) forces a global `Singleton` `LogManager` (causing cross-test pollution), hardwires a background `AsyncLogProcessor` thread even in the baseline (making tests flaky and dropping logs on abrupt crash), and omits per-destination minimum levels and fault isolation.
  - For a 45-minute Python interview, drop the Singleton and background thread from v1, keep `Logger` directly instantiable with an injectable clock, enforce fast-path filtering before creating records or taking I/O locks, and lock per destination so a slow DB sink never blocks console logging.
- **Data Structures, Invariants & Complexity:**
  - Backing structures: `Logger._destinations: list[LogDestination]` (deduplicated by identity on `add_destination`), `LEVEL_NAMES: dict[int, str]` for built-in and custom levels.
  - Key invariants: messages with `level < logger.min_level` do zero formatting and touch zero sink locks; every write to a destination holds that destination's lock so multi-thread log lines never interleave; one failing destination never prevents subsequent destinations from receiving the record or raises into the caller; `close()` is idempotent.
  - Concurrency boundary: `_config_lock` is held only to read/update `min_level` and snapshot `tuple(self._destinations)`, then released before iterating sinks; each sink acquires its own `_lock` during `_write`, `flush`, and `close`. Zero nested locks -> deadlock-free.
  - Complexity: filtered-out `log()` O(1); emitted `log()` O(D) across attached destinations (`D` typically 1-5).
- **Core Public API & Reference Skeleton (Python):**

```python
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import IntEnum
from threading import Lock, current_thread
from typing import Callable, Protocol, TextIO
import sys

class LogLevel(IntEnum):
    DEBUG = 10
    INFO = 20
    WARNING = 30
    ERROR = 40
    FATAL = 50

@dataclass(frozen=True)
class LogRecord:
    timestamp: datetime
    level: int
    level_name: str
    message: str
    logger_name: str
    thread_name: str

class LogFormatter(Protocol):
    def format(self, record: LogRecord) -> str: ...

class TextFormatter:
    def format(self, record: LogRecord) -> str:
        ts = record.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ")
        return f"[{ts}] [{record.level_name}] [{record.logger_name}] {record.message}"

class LogDestination(ABC):
    def __init__(self, min_level: int = LogLevel.DEBUG, formatter: LogFormatter | None = None) -> None:
        self.min_level = min_level
        self.formatter: LogFormatter = formatter or TextFormatter()
        self._lock = Lock()
        self._closed = False

    def emit(self, record: LogRecord) -> None:
        if record.level < self.min_level:
            return
        with self._lock:
            if self._closed:
                return
            self._write(self.formatter.format(record), record)

    @abstractmethod
    def _write(self, formatted: str, record: LogRecord) -> None: ...
    def flush(self) -> None: ...
    def close(self) -> None:
        with self._lock:
            self._closed = True

class StreamDestination(LogDestination):
    def __init__(self, stream: TextIO = sys.stdout, min_level: int = LogLevel.DEBUG, formatter: LogFormatter | None = None) -> None:
        super().__init__(min_level, formatter)
        self._stream = stream

    def _write(self, formatted: str, record: LogRecord) -> None:
        self._stream.write(formatted + "\n")
        self._stream.flush()

class Logger:
    def __init__(self, name: str = "root", min_level: int = LogLevel.INFO, clock: Callable[[], datetime] | None = None) -> None:
        self._name = name
        self._min_level = int(min_level)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._destinations: list[LogDestination] = []
        self._level_names: dict[int, str] = {int(lv): lv.name for lv in LogLevel}
        self._config_lock = Lock()

    def register_level(self, level: int, name: str) -> None:
        self._level_names[level] = name

    def add_destination(self, dest: LogDestination) -> None:
        with self._config_lock:
            if dest not in self._destinations:
                self._destinations.append(dest)

    def remove_destination(self, dest: LogDestination) -> None:
        with self._config_lock:
            self._destinations = [d for d in self._destinations if d is not dest]

    def set_level(self, level: int) -> None:
        with self._config_lock:
            self._min_level = int(level)

    def log(self, level: int, message: str) -> None:
        lvl = int(level)
        with self._config_lock:
            if lvl < self._min_level:
                return
            sinks = tuple(self._destinations)
        if not sinks:
            return
        rec = LogRecord(self._clock(), lvl, self._level_names.get(lvl, str(lvl)), message, self._name, current_thread().name)
        for sink in sinks:
            try:
                sink.emit(rec)
            except Exception:
                pass

    def info(self, msg: str) -> None: self.log(LogLevel.INFO, msg)
    def error(self, msg: str) -> None: self.log(LogLevel.ERROR, msg)
```

- **Must-Pass Verification & Edge-Case Tests:**
  - **Global + per-destination level thresholds & custom level:** Set logger `min_level = INFO`, console `min_level = INFO`, DB sink `min_level = ERROR`; register `AUDIT = 25`; log `DEBUG` (dropped everywhere), `AUDIT` (console only), `ERROR` (both).
  - **Concurrent line integrity:** Spawn 10 threads each logging 100 messages to one `FileDestination`/`StringIO`; assert exactly 1,000 complete lines matching `[ts] [INFO] ...` with zero mid-line interleaving.
  - **Dynamic reconfiguration under load:** While 4 threads call `info()` in a loop, another thread repeatedly calls `add_destination`, `remove_destination`, and `set_level`; assert zero exceptions or deadlocks.
  - **Sink failure isolation:** Attach a throwing sink before a healthy `StreamDestination`; assert the caller does not crash and the healthy sink still receives every record.
  - **Fast-path filtering & post-close safety:** Log `DEBUG` when `min_level = WARNING` with a spy formatter; assert `formatter.format` is called 0 times; calling `log()` after `sink.close()` is a safe no-op.
