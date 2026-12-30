# In-Memory Virtual File System (VFS) - Interviewer Spec

- **Source:** lld/components/README.md (Catalog only)
- **Round Type & Target Bar:** 45-60 min Systems Component LLD (Amazon / FAANG Intern & New-Grad bar)

## 45-Min Scope Cut (Product vs. Time Budget)

- **In scope:** Hierarchical in-memory file system rooted at `/` supporting normalized Unix-style paths (`.`, `..`, repeated slashes), `mkdir` (with optional `parents=False`), `ls`, `write_file` / `read_file`, `delete` (with optional `recursive=False`), `move` (atomic rename/reparent with subtree-cycle prevention), and `get_size` reporting file size or recursive directory size.
- **Out of scope:** Hard links and symbolic links (held as a wrench), POSIX user/group permissions and ACLs (held as a wrench), per-user disk quotas, open file descriptors with seek/stream offsets, and real OS disk persistence.

## Opening Prompt (Given Upfront)

Design an in-memory virtual file system supporting directories and files under a single root path `/`. Callers should be able to create directories, list directory contents, read and write files, delete entries, move or rename files and directories safely, and query the total byte size of any file or directory subtree.

## Predetermined Clarifications (Release Only If Asked)

- **Entity Model & Granularity**
  - The file system always starts with an empty root directory `/` that cannot be deleted or moved.
  - Every entry is either a File (holding string or byte content, with byte size `len(content)`) or a Directory (holding uniquely named child entries).
  - Names within a single directory are case-sensitive and unique (a file and a directory cannot share the same name inside the same parent directory).
- **Core Business Rules & Limits**
  - Path normalization: all paths are absolute starting with `/`; collapse repeated slashes (`//` -> `/`), resolve `.` (current directory) and `..` (parent directory; `/..` clamps to `/`), and ignore trailing slashes except for `/`.
  - `mkdir(path, parents=False)`: creates a directory. If `parents=False`, the immediate parent directory must already exist and `path` must not already exist; if `parents=True`, creates any missing intermediate directories and succeeds idempotently if `path` is already a directory (still fails if an ancestor or target is a file).
  - `write_file(path, content, append=False)`: creates the file or overwrites (or appends to) an existing file. Parent directory must exist (does not auto-create missing parents unless explicitly asked; fail if parent is missing or is a file, or if `path` is an existing directory).
  - `read_file(path)`: returns the file's content; fails if `path` does not exist or is a directory.
  - `ls(path)`: for a directory, returns the sorted list of immediate child entry names; for a file, returns `[basename]`.
  - `delete(path, recursive=False)`: removes a file or empty directory; removing a non-empty directory requires `recursive=True` (otherwise fails). Deleting `/` is always forbidden.
  - `move(src, dst)`: moves or renames a file or directory atomically. Cannot move `/` or move a directory into itself or any of its own descendants (cycle prevention). Strict rename semantics in the baseline: `dst`'s parent must exist and `dst` must not already exist; `move(x, x)` is a safe no-op if `x` exists (else `FileNotFoundError`).
  - `get_size(path)`: for a file, returns its content length; for a directory, returns the total size of all files recursively inside its subtree (directories themselves contribute 0 bytes).
- **Exact Boundaries & Edge Cases**
  - Reject relative paths (not starting with `/`) or empty paths with `ValueError`.
  - Paths attempting to traverse through a file (for example, `/a/file.txt/child`) must fail with `NotADirectoryError` (or `PathError`).
  - Moving a directory `/a/b` to `/a/b/c` or `/a/b/c/d` must fail without mutating the tree; note that moving `/a/b` to `/a/bc` is valid (must check path segments, NOT raw string prefix `dst.startswith(src)`!).
  - Failed `move`, `mkdir`, `write_file`, or `delete` operations must leave the file system completely unchanged (atomic failure).
  - Deleting or moving a directory updates recursive sizes accurately for all affected ancestors (if cached) or stays exact on query.
- **API, Return Values & Error Contracts**
  - Dedicated exceptions (or standard Python `FileNotFoundError`, `FileExistsError`, `IsADirectoryError`, `NotADirectoryError`, `ValueError`, plus a domain `VFSError` / `InvalidOperationError` for non-empty dir delete or subtree move cycle).
  - `mkdir(path, parents=False) -> None`
  - `ls(path) -> list[str]`
  - `write_file(path, content, append=False) -> None`
  - `read_file(path) -> str | bytes`
  - `delete(path, recursive=False) -> None`
  - `move(src, dst) -> None`
  - `get_size(path) -> int`
- **Time, Persistence & Concurrency Scope**
  - Purely in-memory; single-threaded in the baseline.
  - No clock dependency in the baseline (optional `created_at_ms` / `modified_at_ms` via injectable integer-ms clock if candidate asks about metadata).
- **Scale & Non-Functional Targets**
  - Path resolution should be O(D) where D is path depth.
  - Expect up to tens of thousands of files and deep directory trees; ask the candidate about the read/write tradeoff of `get_size` (O(1) cached ancestor sizes vs. O(subtree) traversal).

## Bounce-Back Design Choices (Do Not Choose for Candidate)

- Separating directory entries (names) from underlying file/directory nodes (inode model) vs. storing names directly on tree nodes, and how that decision affects future links or atomic moves.
- `get_size(path)` maintenance: propagating size deltas up the ancestor chain on every write/delete/move for O(1) `get_size` vs. computing recursively on demand (and the invariant complexity on `move`).
- `move(src, dst)` semantics when `dst` already exists (strictly reject vs. overwrite file vs. move inside existing directory).
- Path resolution with `..` when an intermediate segment does not exist (e.g., `/nonexistent/../a`): lexical normalization before traversal vs. step-by-step traversal verifying each intermediate directory exists.

## Mid-Round Wrenches (Pick 1-2 After Baseline Works)

- **Wrench 1 (Hard Links and Symbolic Links):** Add `hard_link(src, dst)` (two paths pointing to the same underlying file data so writes through either path are visible through both, and deleting one keeps the file alive until the last link is removed) and `symlink(target, link_path)` (path alias resolved on lookup, with cycle detection capping symlink depth at e.g. 16 hops). Ask what changes in the entity model and `get_size`.
- **Wrench 2 (Per-User POSIX Permissions and Disk Quota):** Add owner/mode bits (`r`, `w`, `x`) checked against a caller `user_id` on every operation (including directory traverse `x` permission along intermediate segments) plus a global or per-user byte quota enforced atomically on `write_file`.

## 4-Rung Hint Ladder

- **Level 1 (Diagnostic):** What does your subtree-cycle check do if someone runs `move("/a/b", "/a/bc")`? What about `move("/a/b", "/a/b/c")`?
- **Level 2 (Constraint/Property):** Splitting a path into normalized segments lets both traversal and descendant checks operate on exact segment lists rather than brittle string prefixes, and validating all preconditions before detaching `src` guarantees failed moves never corrupt the tree.
- **Level 3 (Conceptual Pivot):** Represent `FileNode` and `DirectoryNode` cleanly with a single normalized path-resolver helper returning `(parent_dir, name, target_node)`. If caching directory sizes, update ancestor deltas along `src`'s old parent chain and `dst`'s new parent chain inside `move`.
- **Level 4 (Direct Rescue):** Normalize paths by splitting on `/`, skipping empty and `.` parts, popping on `..` when non-empty. Traverse from `root` verifying every intermediate node is a `DirectoryNode`. For `move(src, dst)`, normalize both to segment lists, verify `src` exists and is not `/`, verify `dst_segments[:len(src_segments)] != src_segments` (prevents moving into own subtree), resolve `dst_parent` and confirm `dst_name` is unused, then detach `src_node` from `src_parent.children`, attach to `dst_parent.children[dst_name]`, and adjust cached ancestor sizes by `-delta` on old ancestors and `+delta` on new ancestors.

## Optimal Clarifying Questions (Candidate Checklist)

- **1. Path normalization semantics:** "Should paths be strictly absolute starting with `/`, collapsing `//`, skipping `.`, and clamping `/..` to `/` lexically before traversal?" (Default assumption: yes, reject empty or relative paths with `ValueError`.)
- **2. Inode vs. directory-entry separation:** "Should names live in the parent directory's `children` map rather than on the file/directory node itself so atomic moves and future hard links work cleanly?" (Default assumption: yes, decouple directory entry names from underlying inode data.)
- **3. `move(src, dst)` destination and cycle rules:** "If `dst` already exists, should `move` fail with `FileExistsError`, and must moving `/a/b` into `/a/b/c` fail while `/a/b` to `/a/bc` succeeds?" (Default assumption: yes, strict reject on existing `dst`, segment-list prefix check for subtree cycles.)
- **4. `get_size(path)` read/write tradeoff:** "Should `get_size(path)` be O(1) via maintained ancestor size totals on every write/delete/move, or computed recursively on demand?" (Default assumption: maintain cached recursive `size` up the parent chain for O(1) `get_size`.)
- **5. `ls` and `delete` edge cases:** "Does `ls(file_path)` return `[basename]`, and must deleting a non-empty directory require `recursive=True` while deleting `/` is always forbidden?" (Default assumption: yes.)

## Ground Truth Design & Reference Solution (45-Min Reasonable)

### Core Entities & Relationships (Text Class Diagram)

```text
VFSError (Exception)

_Inode (base node; holds no path name)
  +-- inode_id: int
  +-- size: int                (file byte length, or recursive subtree bytes)

_FileInode (_Inode)
  +-- content: bytes           (or str; size == len(content))

_DirInode (_Inode)
  +-- children: dict[str, _Inode]   (directory entries: name -> inode)

VirtualFileSystem
  +-- _root: _DirInode
  +-- _next_inode: int
  +-- mkdir(path, parents=False) -> None
  +-- ls(path) -> list[str]
  +-- write_file(path, content, append=False) -> None
  +-- read_file(path) -> bytes
  +-- delete(path, recursive=False) -> None
  +-- move(src, dst) -> None
  +-- get_size(path) -> int
```

### Reasonableness & Simplifications vs. Bloated Reference Solutions

- Separates directory entries (`_DirInode.children[name] -> _Inode`) from inode payloads (`_FileInode` / `_DirInode`) with no stored `name` or `parent` back-pointer on `_FileInode`, which keeps `move` atomic and makes adding hard links (Wrench 1) trivial without building a full POSIX vnode/dentry cache or block-device layer.
- Maintains recursive directory sizes by walking the already-resolved ancestor path returned by `_resolve_ancestors`, giving O(1) `get_size()` without needing mutable parent pointers that break under hard links.
- Performs lexical path normalization into `list[str]` segments before traversal, avoiding regex parsing and eliminating string-prefix bugs (`/a/b` vs. `/a/bc`) on `move`.

### Data Structures, Invariants & Complexity

- **Backing structures:** Tree of `_DirInode` (holding `dict[str, _Inode]`) and `_FileInode` (holding `bytes` and `size`).
- **Key invariants:**
  - Inode vs. directory entry separation: names exist ONLY as keys in `_DirInode.children`; moving a node rebinds one dict key without modifying the subtree.
  - Path normalization invariant: every valid path normalizes to a canonical segment list `list[str]` (`[]` denotes `/`).
  - Subtree-cycle invariant on `move(src, dst)`: reject whenever `len(dst_segs) >= len(src_segs)` and `dst_segs[:len(src_segs)] == src_segs` (exact segment prefix check, never `str.startswith`).
  - Recursive size accounting invariant: for every `_DirInode d`, `d.size == sum(child.size for child in d.children.values())`; every `write_file`, `delete`, and `move` adjusts all affected ancestors atomically AFTER all preconditions succeed.
  - Atomic failure: every validation check runs before any tree mutation, so failed operations leave the tree and cached sizes untouched.
- **Complexity:** O(D) for `mkdir`, `write_file`, `read_file`, `delete`, `move`, and `get_size` (where D is path depth; `get_size` is O(D) path lookup and O(1) size read); O(D + C log C) for `ls` on a directory with C children.

### Core Public API & Reference Skeleton (Python)

```python
from __future__ import annotations


class VFSError(Exception):
    pass


class _Inode:
    def __init__(self, inode_id: int, size: int = 0) -> None:
        self.inode_id = inode_id
        self.size = size


class _FileInode(_Inode):
    def __init__(self, inode_id: int, content: bytes = b"") -> None:
        super().__init__(inode_id, len(content))
        self.content = content


class _DirInode(_Inode):
    def __init__(self, inode_id: int) -> None:
        super().__init__(inode_id, 0)
        self.children: dict[str, _Inode] = {}


class VirtualFileSystem:
    def __init__(self) -> None:
        self._next_id = 1
        self._root = self._new_dir()

    def _new_dir(self) -> _DirInode:
        node = _DirInode(self._next_id)
        self._next_id += 1
        return node

    def _normalize(self, path: str) -> list[str]:
        if not path or not path.startswith("/"):
            raise ValueError("path must be absolute")
        segs: list[str] = []
        for part in path.split("/"):
            if not part or part == ".":
                continue
            if part == "..":
                if segs:
                    segs.pop()
            else:
                segs.append(part)
        return segs

    def _traverse(self, segs: list[str]) -> tuple[list[_DirInode], _Inode]:
        ancestors: list[_DirInode] = [self._root]
        curr: _Inode = self._root
        for part in segs:
            if not isinstance(curr, _DirInode):
                raise NotADirectoryError(part)
            if part not in curr.children:
                raise FileNotFoundError(part)
            curr = curr.children[part]
            if isinstance(curr, _DirInode):
                ancestors.append(curr)
        return ancestors, curr

    def _add_size(self, dirs: list[_DirInode], delta: int) -> None:
        for d in dirs:
            d.size += delta

    def mkdir(self, path: str, parents: bool = False) -> None:
        segs = self._normalize(path)
        if not segs:
            if parents:
                return
            raise FileExistsError("/")
        curr = self._root
        for i, part in enumerate(segs):
            nxt = curr.children.get(part)
            if nxt is None:
                if not parents and i < len(segs) - 1:
                    raise FileNotFoundError(part)
                nxt = self._new_dir()
                curr.children[part] = nxt
            elif not isinstance(nxt, _DirInode):
                raise FileExistsError(part) if i == len(segs) - 1 else NotADirectoryError(part)
            elif i == len(segs) - 1 and not parents:
                raise FileExistsError(path)
            curr = nxt

    def write_file(self, path: str, content: bytes | str, append: bool = False) -> None:
        segs = self._normalize(path)
        if not segs:
            raise IsADirectoryError("/")
        data = content.encode("utf-8") if isinstance(content, str) else content
        ancestors, parent = self._traverse(segs[:-1])
        if not isinstance(parent, _DirInode):
            raise NotADirectoryError(path)
        existing = parent.children.get(segs[-1])
        if isinstance(existing, _DirInode):
            raise IsADirectoryError(path)
        if existing is None:
            node = _FileInode(self._next_id, data)
            self._next_id += 1
            parent.children[segs[-1]] = node
            self._add_size(ancestors, len(data))
        else:
            assert isinstance(existing, _FileInode)
            new_content = existing.content + data if append else data
            delta = len(new_content) - existing.size
            existing.content = new_content
            existing.size = len(new_content)
            self._add_size(ancestors, delta)

    def read_file(self, path: str) -> bytes:
        _, node = self._traverse(self._normalize(path))
        if not isinstance(node, _FileInode):
            raise IsADirectoryError(path)
        return node.content

    def ls(self, path: str) -> list[str]:
        segs = self._normalize(path)
        _, node = self._traverse(segs)
        return sorted(node.children) if isinstance(node, _DirInode) else [segs[-1]]

    def delete(self, path: str, recursive: bool = False) -> None:
        segs = self._normalize(path)
        if not segs:
            raise VFSError("cannot delete root")
        ancestors, parent = self._traverse(segs[:-1])
        if not isinstance(parent, _DirInode) or segs[-1] not in parent.children:
            raise FileNotFoundError(path)
        target = parent.children[segs[-1]]
        if isinstance(target, _DirInode) and target.children and not recursive:
            raise VFSError("directory not empty")
        del parent.children[segs[-1]]
        self._add_size(ancestors, -target.size)

    def move(self, src: str, dst: str) -> None:
        src_segs, dst_segs = self._normalize(src), self._normalize(dst)
        if not src_segs or not dst_segs:
            raise VFSError("cannot move root")
        src_anc, src_parent = self._traverse(src_segs[:-1])
        if not isinstance(src_parent, _DirInode) or src_segs[-1] not in src_parent.children:
            raise FileNotFoundError(src)
        if src_segs == dst_segs:
            return
        if len(dst_segs) >= len(src_segs) and dst_segs[: len(src_segs)] == src_segs:
            raise VFSError("cannot move directory into its own subtree")
        dst_anc, dst_parent = self._traverse(dst_segs[:-1])
        if not isinstance(dst_parent, _DirInode):
            raise NotADirectoryError(dst)
        if dst_segs[-1] in dst_parent.children:
            raise FileExistsError(dst)
        node = src_parent.children.pop(src_segs[-1])
        dst_parent.children[dst_segs[-1]] = node
        self._add_size(src_anc, -node.size)
        self._add_size(dst_anc, node.size)

    def get_size(self, path: str) -> int:
        _, node = self._traverse(self._normalize(path))
        return node.size
```

### Must-Pass Verification & Edge-Case Tests

- **1. Path normalization and edge cases:** Verify `/a//b/./c/../d/` normalizes to `/a/b/d`, `/../../a` clamps to `/a`, relative path `"a/b"` raises `ValueError`, and traversing `/file.txt/child` raises `NotADirectoryError`.
- **2. Subtree-cycle check vs. sibling prefix:** Create `/a/b/file` and `/a`; assert `move("/a/b", "/a/b/sub")` raises `VFSError` leaving `/a/b` intact, whereas `move("/a/b", "/a/bc")` succeeds (catches `dst.startswith(src)` bug!).
- **3. Recursive size accounting across write, overwrite, append, move, and delete:** Write 10 bytes to `/x/y/f1`, append 5 bytes (`get_size("/") == 15`, `get_size("/x/y") == 15`), overwrite with 3 bytes (`get_size("/") == 3`), move `/x/y` to `/z/y` (`get_size("/x") == 0`, `get_size("/z") == 3`, `get_size("/") == 3`), then `delete("/z", recursive=True)` (`get_size("/") == 0`).
- **4. Non-empty delete protection and root protection:** Assert `delete("/")` raises `VFSError` and `delete("/x", recursive=False)` on a non-empty directory raises `VFSError` without mutating children.
- **5. Atomic failure on `move`:** Attempt `move("/a/f1", "/b/existing")` where `/b/existing` already exists; assert `FileExistsError` is raised and `/a/f1` remains untouched with unchanged directory sizes.
