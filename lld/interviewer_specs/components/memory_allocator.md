# Memory Allocator Simulation (Free-List / Buddy Allocator) - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Simulated contiguous byte-buffer heap allocator of fixed size `total_bytes` supporting `allocate(size_bytes) -> int` (returning an aligned byte offset into the buffer) and `free(offset: int) -> None`, with block splitting on allocation, immediate coalescing of adjacent free blocks on `free`, alignment enforcement (for example, 8-byte alignment), `write(offset, data)` / `read(offset, length)` bounds-checked helpers (optional), and fragmentation/utilization stats (`used_bytes`, `free_bytes`, `largest_free_block`, `external_fragmentation`).
- **Out of scope:** `reallocate(offset, size_new)` with in-place growth into an adjacent free block (held as a wrench), strict double-free / corrupted-pointer hardening beyond validating known allocated offsets (held as a wrench if candidate uses raw in-buffer headers), virtual memory / OS `sbrk`/`mmap` growth, and multi-threaded per-thread arena caches.

## Opening Prompt (Given Upfront)

Design an in-memory heap allocator simulation over a fixed-size contiguous byte buffer. Callers should be able to allocate aligned blocks of arbitrary byte sizes, free previously allocated blocks by their returned offset, and query heap utilization and fragmentation metrics. Make sure allocating from a larger free region splits space cleanly and freeing adjacent regions coalesces them so large future allocations can still succeed.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The allocator manages a single fixed contiguous address space of `total_bytes` bytes addressed by integer offsets `0 .. total_bytes - 1` (optionally supporting byte reads and writes within allocated ranges).
  - Every successful `allocate(size_bytes)` returns the starting byte `offset` of an exclusive, non-overlapping allocated block of at least `size_bytes` usable bytes.
  - Alignment: every returned `offset` must be a multiple of `alignment` (default `8` bytes, configurable as a power of two). Requested sizes are rounded up to satisfy alignment and minimum block granularity.
- **Core Business Rules & Limits**
  - Non-overlapping invariant: two simultaneously allocated blocks must never overlap in `[offset, offset + allocated_size)`.
  - Splitting: when an allocation is served from a larger free region, split off the unused remainder as a new free block (unless the remainder is smaller than the minimum allocatable block size, in which case absorb the remainder into the allocated block to avoid unusable tiny fragments).
  - Coalescing: when `free(offset)` releases a block, merge it with any immediately adjacent free predecessor and/or successor block so contiguous free space is reclaimed and available for larger allocations.
  - Allocation failure: if no free block can satisfy `size_bytes` (even if total free bytes across disconnected fragments exceed `size_bytes`), `allocate` raises `MemoryError`.
  - `read(offset, length)` / `write(offset, data)` (when implemented): validate that `offset` is a currently allocated block start and `[0, length]` fits within that block's allocated size, raising `ValueError` otherwise.
  - Fragmentation metrics:
    - `allocated_bytes`: total bytes currently occupied by active allocations (note internal rounding/overhead if queried).
    - `free_bytes`: total bytes currently free.
    - `largest_free_block`: size of the single largest contiguous allocatable free block (`0` if full).
    - `external_fragmentation`: `0.0` if `free_bytes == 0`, else `1.0 - (largest_free_block / free_bytes)`.
- **Exact Boundaries & Edge Cases**
  - Constructor validates `total_bytes > 0`, `alignment` is a positive power of two (e.g., 1, 4, 8, 16), `total_bytes >= alignment`, and `total_bytes % alignment == 0`, raising `ValueError` otherwise.
  - `allocate(size_bytes)`: raise `ValueError` if `size_bytes <= 0`. If `size_bytes > total_bytes`, fail cleanly with OOM (`MemoryError` / `None`).
  - `free(offset)`: freeing an invalid offset (out of bounds, middle of an allocated block, never allocated) or an already-freed offset (double-free) must raise `ValueError` rather than corrupting allocator state or merging twice!
  - Full-cycle reclaim test: allocating N blocks filling the heap and freeing them in ANY order (forward, reverse, alternating odd then even) must coalesce back into a single contiguous free block of `total_bytes`.
  - Exact fit: allocating a block whose aligned size exactly matches a free block leaves no zero-byte free block behind.
- **API, Return Values & Error Contracts**
  - `MemoryAllocator(total_bytes: int, alignment: int = 8)`
  - `allocate(size_bytes: int) -> int` (raises `ValueError` if `size_bytes <= 0`; raises `MemoryError` or returns `None` on OOM)
  - `free(offset: int) -> None` (raises `ValueError` on invalid offset or double-free)
  - `get_stats() -> AllocatorStats` (`total_bytes`, `allocated_bytes`, `free_bytes`, `largest_free_block`, `free_block_count`, `external_fragmentation`)
  - Optional `read(offset, length) -> bytes` and `write(offset, data: bytes) -> None` enforcing bounds within the allocated block.
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory simulation; single-threaded synchronous baseline; no clock dependency.
- **Scale & Non-Functional Targets**
  - `free(offset)` including neighbor coalescing should be fast (O(1) or O(log F), avoiding a linear scan over all blocks on every free if possible; probe complexity tradeoffs).
  - Expect stress tests with thousands of interleaved random allocations and frees verifying zero overlaps, accurate stats, and full coalescing when all blocks are freed.

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Allocation architecture: free-list allocator (flexible block sizes, low internal fragmentation, possible external fragmentation) vs. power-of-two buddy allocator (O(log N) split/coalesce via XOR buddy address, higher internal fragmentation up to ~50%).
- Placement policy (for free-list): first-fit vs. best-fit vs. next-fit vs. segregated size-class lists, and the latency vs. external-fragmentation tradeoffs.
- Metadata placement: external block descriptors/maps (cleaner Python simulation, zero payload header overhead, easy double-free validation) vs. in-band headers and boundary tags stored directly inside the `bytearray` (closer to real C `malloc`, requires reserving header/footer bytes and preserving payload alignment).
- Coalescing timing: immediate coalescing on every `free()` vs. deferred coalescing only when an allocation fails (and how each affects `largest_free_block` stats and free-path latency).

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (`reallocate(offset, size_new)` with In-Place Growth & Shrinking):** Implement `reallocate(offset, size_new) -> int` that preserves existing bytes up to `min(old_size, size_new)`. If shrinking, split off and coalesce any trailing excess space in place; if growing and the immediately following neighbor block is free and provides enough combined space, expand in place without copying or changing `offset`; otherwise allocate a new block, copy bytes, and free the old block (leaving the old block untouched if allocation fails!).
- **Wrench 2 (Double-Free Detection & Segregated Fast Paths):** If the candidate used in-band boundary tags, probe how to detect double-free and invalid interior-offset `free()` calls reliably without trusting caller pointers; if they used a single linear free list, probe how to upgrade `allocate` from O(F) scan to near-O(1) using segregated size-class free lists while keeping coalescing O(1).

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** Suppose you allocate three adjacent blocks A, B, C, then free A, then free C, and finally free B. Does your `free(B)` merge with BOTH its left neighbor A and its right neighbor C into a single block?
- **Level 2 (Constraint/Property):** Tracking each block's physical address order (its immediate left and right neighbors in the heap) separately from whether a block is allocated or free makes checking both neighbors on `free()` an O(1) operation.
- **Level 3 (Conceptual Pivot):** Maintain every block (allocated or free) in a doubly linked physical-order chain by offset, keep an `allocated_by_offset` lookup map for O(1) `free` validation and double-free rejection, and keep free blocks indexed for allocation search; on `free`, flip the block to free and merge with `prev` if free and `next` if free.
- **Level 4 (Direct Rescue):** Represent each `Block(offset, size, is_free, prev_phys, next_phys)` initialized to one free block `(0, total_bytes, True)`. Keep `allocated: dict[int, Block]` and a free list (or size-sorted/segregated free buckets). On `allocate(size_bytes)`, round `need = ((size_bytes + alignment - 1) // alignment) * alignment`, pick a free block with `block.size >= need`, split off `Block(offset + need, size - need, True)` if remainder `>= alignment` and wire physical prev/next links, mark `block.is_free = False`, record `allocated[block.offset] = block`, and return `block.offset`. On `free(offset)`, pop `block` from `allocated` (raise `ValueError` if absent), mark `is_free = True`, merge with `block.prev_phys` if free and then with `block.next_phys` if free (removing absorbed neighbors from the free index and updating physical links), and insert the coalesced block into the free index.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Free-list vs. power-of-two buddy allocator:** "Should we implement a free-list allocator with arbitrary aligned sizes (lower internal fragmentation) or a power-of-two buddy allocator?" (Default assumption: free-list allocator with immediate neighbor coalescing and alignment rounding.)
- **2. External block metadata vs. in-band headers:** "Is external block metadata (storing block descriptors alongside a `bytearray` buffer) acceptable for this simulation, giving exact double-free detection without payload header overhead?" (Default assumption: yes.)
- **3. Split remainder threshold and alignment:** "Should requested sizes round up to a multiple of `alignment` (default 8 bytes), and split off any remainder `>= alignment` as a new free block?" (Default assumption: yes, leaving zero 0-byte blocks.)
- **4. OOM and double-free contracts:** "Should `allocate` raise `MemoryError` on OOM and `free(offset)` raise `ValueError` on unknown, interior, or already-freed offsets?" (Default assumption: yes.)
- **5. Fragmentation formula and `reallocate` scope:** "Is `external_fragmentation = 0.0 if free_bytes == 0 else 1.0 - largest_free_block / free_bytes`, and is `reallocate` deferred as a follow-up wrench?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
AllocatorStats (dataclass, frozen)
  +-- total_bytes / allocated_bytes / free_bytes: int
  +-- largest_free_block / free_block_count: int
  +-- external_fragmentation: float

_Block (doubly linked in physical address order)
  +-- offset: int
  +-- size: int
  +-- is_free: bool
  +-- prev_phys: _Block | None
  +-- next_phys: _Block | None

MemoryAllocator
  +-- _total_bytes / _alignment: int
  +-- _buf: bytearray
  +-- _allocated: dict[int, _Block]    (offset -> active block)
  +-- _free_blocks: dict[int, _Block]  (offset -> free block)
  +-- allocate(size_bytes) -> int
  +-- free(offset) -> None
  +-- read(offset, length) -> bytes
  +-- write(offset, data) -> None
  +-- get_stats() -> AllocatorStats
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Uses external `_Block` nodes in a doubly linked physical-address chain plus `_allocated` and `_free_blocks` dicts instead of packing raw C boundary tags into `bytearray` bytes, avoiding pointer-math bugs while still achieving O(1) bidirectional coalescing and O(1) double-free rejection.
- Uses clean best-fit scan over `_free_blocks` in the 45-minute baseline (easy to upgrade to segregated size-class buckets if Wrench 2 is requested).
- Leaves `reallocate`, thread-local arenas, and OS virtual memory growth out of the baseline.

### Data Structures, Invariants & Complexity

- **Backing structures:** Doubly linked physical block list (`prev_phys` / `next_phys`) covering `[0, total_bytes)` contiguously; `_allocated: dict[int, _Block]` and `_free_blocks: dict[int, _Block]`.
- **Key invariants:**
  - Partition invariant: blocks in physical order are contiguous (`b.next_phys.offset == b.offset + b.size`), non-overlapping, have `size >= alignment` and `offset % alignment == 0`, and sum to `total_bytes`.
  - Immediate coalescing invariant: no two adjacent blocks in physical order are BOTH free (`not (b.is_free and b.next_phys.is_free)`).
  - Disjoint index invariant: every `_Block` is in EITHER `_allocated` OR `_free_blocks`, never both and never neither.
- **Complexity:** O(F) `allocate` (F = number of free blocks; upgradeable to O(1) with segregated size classes); O(1) `free` with bidirectional neighbor coalescing; O(F) `get_stats`; O(total_bytes + B) space.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AllocatorStats:
    total_bytes: int
    allocated_bytes: int
    free_bytes: int
    largest_free_block: int
    free_block_count: int
    external_fragmentation: float


class _Block:
    def __init__(self, offset: int, size: int, is_free: bool) -> None:
        self.offset, self.size, self.is_free = offset, size, is_free
        self.prev_phys: _Block | None = None
        self.next_phys: _Block | None = None


class MemoryAllocator:
    def __init__(self, total_bytes: int, alignment: int = 8) -> None:
        if total_bytes <= 0 or alignment <= 0 or (alignment & (alignment - 1)) != 0 or total_bytes % alignment != 0:
            raise ValueError("invalid total_bytes or alignment")
        self._total, self._align = total_bytes, alignment
        self._buf = bytearray(total_bytes)
        root = _Block(0, total_bytes, True)
        self._allocated: dict[int, _Block] = {}
        self._free: dict[int, _Block] = {0: root}

    def allocate(self, size_bytes: int) -> int:
        if size_bytes <= 0:
            raise ValueError("size_bytes must be positive")
        need = ((size_bytes + self._align - 1) // self._align) * self._align
        best = min((b for b in self._free.values() if b.size >= need), key=lambda b: (b.size, b.offset), default=None)
        if best is None:
            raise MemoryError("out of memory")
        del self._free[best.offset]
        rem = best.size - need
        if rem >= self._align:
            split = _Block(best.offset + need, rem, True)
            split.prev_phys, split.next_phys = best, best.next_phys
            if best.next_phys is not None:
                best.next_phys.prev_phys = split
            best.next_phys = split
            best.size = need
            self._free[split.offset] = split
        best.is_free = False
        self._allocated[best.offset] = best
        return best.offset

    def free(self, offset: int) -> None:
        block = self._allocated.pop(offset, None)
        if block is None:
            raise ValueError(f"invalid or double-freed offset: {offset}")
        block.is_free = True
        if block.prev_phys is not None and block.prev_phys.is_free:
            left = block.prev_phys
            del self._free[left.offset]
            left.size += block.size
            left.next_phys = block.next_phys
            if block.next_phys is not None:
                block.next_phys.prev_phys = left
            block = left
        if block.next_phys is not None and block.next_phys.is_free:
            right = block.next_phys
            del self._free[right.offset]
            block.size += right.size
            block.next_phys = right.next_phys
            if right.next_phys is not None:
                right.next_phys.prev_phys = block
        self._free[block.offset] = block

    def write(self, offset: int, data: bytes) -> None:
        block = self._allocated.get(offset)
        if block is None or len(data) > block.size:
            raise ValueError("invalid write offset or length")
        self._buf[offset : offset + len(data)] = data

    def read(self, offset: int, length: int) -> bytes:
        block = self._allocated.get(offset)
        if block is None or length < 0 or length > block.size:
            raise ValueError("invalid read offset or length")
        return bytes(self._buf[offset : offset + length])

    def get_stats(self) -> AllocatorStats:
        free_bytes = sum(b.size for b in self._free.values())
        largest = max((b.size for b in self._free.values()), default=0)
        frag = 0.0 if free_bytes == 0 else 1.0 - (largest / free_bytes)
        return AllocatorStats(self._total, self._total - free_bytes, free_bytes, largest, len(self._free), frag)
```

### Must-Pass Verification & Edge-Case Tests

- **1. Three-way coalescing (left + middle + right):** On a 64-byte heap (`alignment=8`), allocate A(16), B(16), C(32); free A, free C, then free B; assert `get_stats()` reports `free_block_count == 1`, `largest_free_block == 64`, `external_fragmentation == 0.0`, and `allocate(64)` succeeds.
- **2. Alignment rounding and exact-fit splitting:** Allocate 5 bytes (`alignment=8`); assert returned offset is divisible by 8 and `allocated_bytes == 8`; allocate remaining 56 bytes and assert `free_block_count == 0` (no zero-byte free block).
- **3. External fragmentation OOM:** On a 64-byte heap, allocate four 16-byte blocks, free the 1st and 3rd (`free_bytes == 32`, `largest_free_block == 16`, `external_fragmentation == 0.5`); assert `allocate(24)` raises `MemoryError`.
- **4. Double-free and interior-offset rejection:** Allocate A at offset 0 (size 16); assert `free(8)` raises `ValueError`, `free(0)` succeeds, and a second `free(0)` raises `ValueError` without corrupting stats.
- **5. Randomized stress test (zero overlaps + full reclaim):** Run 500 random allocate/free/read/write ops tracking live intervals; assert no two active blocks ever overlap, written bytes read back intact, and freeing all active blocks in random order yields 1 free block of `total_bytes`.
