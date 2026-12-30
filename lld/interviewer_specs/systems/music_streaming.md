# Online Music Streaming Service (Spotify) - Interviewer Spec

- **Source:** `lld/systems/todo_music_streaming.py`
- **Round Type & Target Bar:** 45-60 min LLD / OOP (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:**
  - Music catalog: artists, albums, and songs (with title, artist, album, genre, duration in seconds, and play count), plus browsing and searching by song title, album name, artist name, or genre.
  - Lightweight user registration, session/token login, and ownership authorization checks (e.g., only a playlist's owner can edit or delete it).
  - Playlist management: create, rename, delete playlists, and add, remove, or reorder songs in a playlist.
  - Per-user playback controller: play a song or playlist, pause, resume, skip next/previous, seek to a timestamp within the current song, and record listening history.
  - Pluggable recommendation engine interface with a clean baseline rule (e.g., recommending unplayed/less-played songs from the user's top listened genres or artists).
  - Thread-safe concurrent user playback sessions, playlist edits, and catalog reads.
- **Out of scope:**
  - Actual audio file byte streaming, codec transcoding, CDN edge caching, and DRM encryption.
  - Production cryptographic auth/OAuth/JWT servers (keep a simple in-memory session/token authenticator interface).
  - ML collaborative-filtering training pipelines, podcasts/audiobooks, social activity feeds, offline encrypted downloads (good extensibility wrench), UI, and external database persistence.

## Opening Prompt (Given Upfront)

Design an online music streaming service like Spotify where users can browse and search songs, albums, and artists, create and manage playlists, authenticate and respect authorization, control playback (play, pause, skip, seek), and receive song/playlist recommendations based on preferences and listening history. The system must handle concurrent requests cleanly, scale well across many songs and users, and remain extensible for future features like social sharing and offline playback.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - **Artist, Album, Song:** An artist has unique ID and name; an album has unique ID, title, artist ID, release year, and ordered songs; a song has unique ID, title, artist ID, optional album ID, genre, and `duration_sec > 0` (positive integer seconds).
  - **User & Session:** A user has unique ID, username, preferred genres (optional), playlists, listening history (ordered log of played song IDs + timestamps), and one active playback session. Authentication issues a lightweight session token (or validates a caller user/token) via an auth service interface.
  - **Playlist:** Unique playlist ID, owner user ID, name, visibility (`PRIVATE`, `PUBLIC`), and an ordered sequence of unique songs (disallow duplicate songs in the same playlist by default).
  - **Playback session:** Tracks per-user current playback status (`STOPPED`, `PLAYING`, `PAUSED`), active song, current position in seconds (`0 <= position_sec <= song.duration_sec`), active track sequence/index (when playing a playlist or album), and optional shuffle/repeat flags if asked.
- **Core Business Rules & Limits**
  - **Authorization:** Any authenticated user can browse/search the catalog and view `PUBLIC` playlists. Only the owner of a playlist can modify (add/remove/reorder/rename) or delete it, and only the owner can view their `PRIVATE` playlists or control their own playback session.
  - **Playback controls:**
    - `play(song_id)` or `play_playlist(playlist_id)` starts at `position_sec = 0`, sets status to `PLAYING`, and records a listening-history entry.
    - `pause()` transitions `PLAYING -> PAUSED`, preserving `position_sec`; `resume()` transitions `PAUSED -> PLAYING` from the saved `position_sec`.
    - `seek(position_sec)` jumps to `position_sec` within `[0, current_song.duration_sec]` while preserving `PLAYING` or `PAUSED` status.
    - `next()` / `previous()` moves to the next/previous track in the active playlist or track sequence and resets `position_sec = 0`. Calling `next()` past the last track transitions cleanly to `STOPPED`; calling `previous()` at index `0` restarts index `0` at `position_sec = 0`.
  - **Recommendations:** Given a user ID and limit `k`, return up to `k` recommended songs based on the user's top listened genres/artists (falling back to globally popular songs if the user has no listening history yet), excluding songs currently disliked or optionally prioritizing songs not played most recently.
  - **Listening history & play counts:** Starting playback of a song appends to the user's listening history and increments the song's play count atomically.
- **Exact Boundaries & Edge Cases**
  - **Seek out of bounds:** Seeking to `position_sec < 0` or `position_sec > current_song.duration_sec` is rejected cleanly (or clamped only if explicitly chosen; default: reject out-of-range seek with an invalid-argument error). Seeking to `0` or exact `duration_sec` is valid.
  - **Playback controls when stopped:** Calling `pause()`, `resume()`, `seek()`, or `skip()` when no song is loaded (`STOPPED`) fails cleanly with an invalid-state error rather than crashing.
  - **Deleting or editing a playlist while playing:** If a playlist is modified or deleted while a user is playing it, the user's active playback session must not crash with an out-of-bounds index (either snapshot the track order when playback starts or safely clamp/stop).
  - **Cold-start recommendations:** A brand-new user with zero listening history and no preferred genres must still receive valid recommendations (e.g., top popular songs in the catalog, up to `min(k, total_songs)`), never an error.
  - **Search matching:** Case-insensitive substring matching across song titles, album titles, and artist names (plus optional genre filter); empty match returns an empty collection.
  - **Invalid auth / unauthorized edit:** Missing or invalid session token returns an authentication error; editing another user's playlist returns an authorization error without mutating the playlist.
- **API, Return Values & Error Contracts**
  - **Catalog & search:** Read-only search results grouped or filterable by entity type (songs, albums, artists).
  - **Playlist CRUD:** Return updated playlist snapshot (or ID on creation); fail cleanly on unknown song/playlist, unauthorized user, or out-of-range reorder index.
  - **Playback:** Return the updated read-only playback state snapshot (status, current song, position_sec) after play/pause/resume/seek/skip.
  - **Recommendations:** `get_recommendations(user_id, limit=10)` returns up to `limit` unique `Song` summaries.
- **Time, Persistence & Concurrency Scope**
  - **Persistence:** In-memory only.
  - **Time handling:** Inject a clock for listening-history timestamps and optional elapsed-position calculation while `PLAYING` (manual `seek` / elapsed clock tracking are both fine; if advancing position automatically by elapsed time while `PLAYING`, injected clock makes it deterministic!).
  - **Concurrency:** Single-process multithreaded; concurrent playback commands for the same user, concurrent playlist edits/reads, and concurrent song play-count increments must remain thread-safe and never raise concurrent-modification errors.
- **Scale & Non-Functional Targets**
  - **Target scale:** Hundreds of thousands of songs, tens of thousands of users, thousands of playlists, and high concurrent read/playback traffic.
  - **Latency expectations:** Playback controls (`play`, `pause`, `seek`, `skip`) and song/playlist lookups by ID should be O(1); locking should be scoped per user session / per playlist so one user's playback never blocks another user.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- **Playback position tracking (explicit vs. clock-derived):** If asked whether `position_sec` should advance automatically using elapsed clock time while `PLAYING` or only update on `seek()`, reflect back: "What tradeoffs do you see in realism vs. simplicity, and how would you keep tests deterministic with an injected clock?"
- **Recommendation extensibility:** If asked how to keep recommendation logic swappable as product adds genre-based, artist-based, or collaborative approaches later, ask what minimal interface separates ranking logic from catalog/history storage.
- **Playlist snapshot vs. live reference during playback:** If asked whether a playback session should copy the playlist's track IDs at `play_playlist()` time or read live from the playlist object, ask what happens if the owner deletes or reorders songs mid-playback.
- **Extensibility for offline mode and social sharing:** If asked how to design for requirement 8 (social sharing, offline playback) without over-building now, ask which clean boundaries (visibility/ACL, track metadata vs. media source) leave room for them cheaply.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Collaborative playlists + concurrent reordering):** Playlists can now have multiple collaborator editors in addition to the owner. Two collaborators concurrently reorder and delete songs on the same playlist while a third user is playing it. How do your authorization checks, locking, and playback snapshot stay consistent?
- **Wrench 2 (Up-Next custom queue + Shuffle + Repeat modes):** Users can now enqueue one-off "Play Next" songs without editing the underlying playlist, plus toggle `SHUFFLE` and `REPEAT_ONE` / `REPEAT_ALL` modes. How does `next()` / `previous()` behave cleanly across the temporary queue and the underlying playlist?

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic question):** What happens if User A starts playing a 5-song playlist at track index 4, and User A (or a collaborator) deletes tracks 3 and 4 from that playlist before calling `next()`?
- **Level 2 (Constraint or property reminder):** A playback session's active track sequence should be isolated from live playlist mutations, and playback commands for User A should not contend with playback commands for User B.
- **Level 3 (Conceptual pivot):** Separate the domain cleanly into Catalog (read-heavy songs/albums/artists), Auth & Playlist service (ownership checks + per-playlist lock), per-user `PlaybackSession` (holding a snapshot of track IDs + per-user lock), and a pluggable recommender interface consuming read-only catalog and listening history.
- **Level 4 (Direct rescue):** Give each `User` their own `PlaybackSession` lock and snapshot the playlist's song IDs when `play_playlist` starts; track `(status, current_index, base_position_sec, started_at)` using an injected clock so `pause()` freezes elapsed time cleanly; guard each `Playlist` with its own lock and check `actor_id == playlist.owner_id` before edits; implement a baseline `Recommender` scoring unplayed songs by the user's top listened genres/artists with a global play-count fallback.

## Optimal Clarifying Questions (Candidate Checklist)

- **Audio streaming vs. playback state:** "Are we modeling playback state (`PLAYING`, `PAUSED`, `STOPPED`, `position_sec`, track index) in-memory without real audio byte streaming or codecs?" (Default: yes, pure state machine with injectable clock.)
- **Authentication & authorization scope:** "Is lightweight in-memory session-token auth enough, with owner-only edit access on playlists and visibility rules (`PUBLIC`/`PRIVATE`)?" (Default: yes.)
- **Playlist mutation during active playback:** "If a playlist is edited or deleted while a user is playing it, should the active session keep a snapshot of tracks from `play_playlist()`?" (Default: yes, snapshot tracks at playback start to avoid out-of-bounds crashes.)
- **Recommendation baseline & cold start:** "Should recommendations use a pluggable interface whose default scores unplayed songs by the user's top genres/artists and falls back to globally popular songs on cold start?" (Default: yes.)
- **Search & duplicate playlist tracks:** "Should search be case-insensitive substring matching across songs/albums/artists, and should playlists forbid duplicate songs?" (Default: yes to both.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
MusicStreamingService (1)
  -> catalog: MusicCatalog (artists, albums, songs, play_counts)
  -> auth: AuthService (users, token -> user_id)
  -> playlists: dict[str, Playlist]
  -> sessions: dict[str, PlaybackSession]  (keyed by user_id)
  -> history: dict[str, list[ListenEvent]] (keyed by user_id)
  -> recommender: Recommender (Protocol)

Artist (1)  <- Album (0..*) <- Song (1..*): song_id, title, artist_id, album_id, genre, duration_sec
Playlist    -> playlist_id, owner_id, name, visibility, song_ids: list[str], lock: Lock
PlaybackSession -> user_id, status, queue: tuple[str, ...], index: int, position_sec: float, started_at: float | None, lock: Lock
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- **Collapse AlgoMaster's 17-file over-engineering:** `lld/solutions/python/musicstreamingservice/` splits `Command`, `Observer`, `PlayerStates`, `PlaybackStrategy`, `SubscriptionTier`, `Playable`, and three separate `Singleton` managers (`MusicLibrary`, `UserManager`, `MusicRecommender`). In 45 minutes, a clean `PlaybackStatus` enum + guarded methods on `PlaybackSession` beats 4 State subclasses and Command wrappers, and dependency injection beats Singletons.
- **Keep only the one high-value abstraction (`Recommender` `Protocol`):** Ranking logic genuinely changes over time (genre affinity -> collaborative filtering), whereas play/pause/seek state transitions are fixed and much clearer in one class.
- **Snapshot playlist track IDs on `play_playlist`:** Prevents live playlist edits/deletions from invalidating `current_index` without coupling `Playlist` locks to every active listener's `PlaybackSession`.

### Data Structures, Invariants & Complexity

- **Catalog & indexes:** `songs`, `albums`, `artists` in `dict[str, ...]` for O(1) ID lookup; search scans catalog with case-insensitive substring match in O(N) (upgradable to inverted token index if needed).
- **Per-playlist & per-user locks:** Each `Playlist` and `PlaybackSession` owns its own `threading.Lock`, so User A's playback never contends with User B's playback or unrelated playlist edits.
- **Key invariants:**
  - `0 <= effective_position_sec <= current_song.duration_sec` whenever status is `PLAYING` or `PAUSED`.
  - Only `playlist.owner_id` may mutate or delete a playlist, or read a `PRIVATE` playlist.
  - Starting playback of a track records a `ListenEvent` and atomically increments `song.play_count`.
- **Complexity:** `play`, `pause`, `resume`, `seek`, `next`, `previous`, and ID lookups are O(1). `get_recommendations(user_id, k)` is O(S log S) or O(S) top-k over catalog size S.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import threading
import time
from typing import Callable, Protocol


class PlaybackStatus(str, Enum):
    STOPPED = "STOPPED"
    PLAYING = "PLAYING"
    PAUSED = "PAUSED"


@dataclass(frozen=True)
class Song:
    song_id: str
    title: str
    artist_id: str
    genre: str
    duration_sec: int
    album_id: str | None = None


class Recommender(Protocol):
    def recommend(self, user_id: str, limit: int) -> list[Song]: ...


@dataclass
class PlaybackSession:
    user_id: str
    status: PlaybackStatus = PlaybackStatus.STOPPED
    queue: tuple[str, ...] = ()
    index: int = -1
    base_position_sec: float = 0.0
    started_at: float | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def current_position(self, now: float, duration_sec: int) -> float:
        if self.status != PlaybackStatus.PLAYING or self.started_at is None:
            return self.base_position_sec
        return min(float(duration_sec), self.base_position_sec + max(0.0, now - self.started_at))


class MusicStreamingService:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._songs: dict[str, Song] = {}
        self._play_counts: dict[str, int] = {}
        self._count_lock = threading.Lock()
        self._sessions: dict[str, PlaybackSession] = {}

    def play_queue(self, user_id: str, song_ids: list[str]) -> PlaybackSession:
        if not song_ids or any(sid not in self._songs for sid in song_ids):
            raise ValueError("Invalid song queue")
        session = self._sessions.setdefault(user_id, PlaybackSession(user_id))
        now = self._clock()
        with session.lock:
            session.queue = tuple(song_ids)
            session.index = 0
            session.base_position_sec = 0.0
            session.started_at = now
            session.status = PlaybackStatus.PLAYING
        with self._count_lock:
            self._play_counts[song_ids[0]] = self._play_counts.get(song_ids[0], 0) + 1
        return session

    def seek(self, user_id: str, position_sec: float) -> float:
        session = self._sessions.get(user_id)
        if session is None or session.status == PlaybackStatus.STOPPED:
            raise ValueError("No active playback")
        now = self._clock()
        with session.lock:
            song = self._songs[session.queue[session.index]]
            if position_sec < 0 or position_sec > song.duration_sec:
                raise ValueError("Seek out of bounds")
            session.base_position_sec = float(position_sec)
            if session.status == PlaybackStatus.PLAYING:
                session.started_at = now
            return session.base_position_sec
```

### Must-Pass Verification & Edge-Case Tests

- **Seek boundaries & stopped-state guard:** Seeking to `0` and exact `duration_sec` succeeds while preserving `PLAYING`/`PAUSED`; seeking to `-1`, `duration_sec + 1`, or calling `pause()`/`seek()`/`next()` while `STOPPED` raises `ValueError`.
- **Playlist mutation during active playback:** User starts `play_playlist` on a 4-song playlist, owner deletes 3 songs from the playlist, and listener calls `next()` -> advances safely through the snapshotted queue with zero `IndexError`.
- **Playlist authorization:** Non-owner attempting to add/remove/reorder/delete a playlist or read a `PRIVATE` playlist raises an authorization error without mutating state.
- **Cold-start vs. personalized recommendations:** Brand-new user with zero history receives top globally played songs (up to `min(k, total_songs)`); after playing 3 jazz tracks, recommendations prioritize unplayed jazz tracks.
- **Concurrent playback & play counts:** Multiple threads concurrently play the same hit song for different users -> exact total play count equals number of starts with no lock contention between distinct users' playback sessions.
