# Rooms and captured file state

A Room contains Snapshots and review Threads. A Tab's law of correspondence
selects the Room.

## Boundary

- `RoomLord` and `Room` are the only boundary HTTP and rendering use; capture,
  publication and relational records do not cross it. `RoomLord` reaches the
  database only through `dirdiff.db`.
- The HUD knows only the opaque `snapshot_id` from `/api/manifest`, never Room
  identity, lifetime or storage. Snapshot ids are never reused.
- `corresponding_room` finds or creates the Room by the law of correspondence
  alone, then captures the current state or reuses an equal Snapshot. Snapshot
  identity never takes part in correspondence.
- `find_room` finds the Room containing a Snapshot, which is globally unique.
- A Room holds no selected Snapshot: every File and Thread operation names its
  Snapshot.
- Room and RoomLord receive no repository, catalog or live source root, and
  resolve no revision. `Room.capture_context()` returns the persisted selection
  and Mark id (none for a Preset Room); passed back to `corresponding_room`,
  they select the same Room.
- Agent routes capture through the same `corresponding_room` as the browser,
  with no other Room identity, and never recapture a Room found from a
  Snapshot.
- After capture, `/api/lazy-info`, `/api/file-diff` and `/api/file-media` read
  captured state only.
- Removing a repository Mark deactivates it; marking the same path again
  reactivates the same Mark id, so Room and Snapshot identity survive.

## Law of correspondence

The key is canonical JSON built by RoomLord from the selection and compared
for equality only.

- Head: `{"commit": baseline}`, the HEAD commit id, or the empty-tree hash for
  an unborn HEAD. The baseline stays frozen after HEAD moves; a new Head capture
  from the browser selects a new Room. An agent descriptor carries its baseline;
  once HEAD has moved past it, agent captures and new Threads in that Room are
  refused, while reading and answering its existing Threads stay possible.
- Compare Refs: `{"left": identity, "right": identity}`. Commit-backed refs are
  frozen to commit ids; `index` and `worktree` stay live. Snapshot labels use
  these canonical values.
- Branch Review: `{"base": identity, "review": identity}`; the branch pair is
  resolved afresh for each capture.
- Pull Request: the URL as a JSON string. The commits used for capture and the
  branch names are not part of Room or Snapshot identity.
- Preset: `{"catalog": id, "subset": id}`, without a Mark.

## Change sources

- A source observes complete content identities once per capture and serves
  later loads from that observation or from the exact immutable version it
  listed; it never rereads a mutable side.
- Absent sides stay absent; callers never pair Files themselves.
- Capture detects renames and never copies, so a path names at most one File
  on its side.
- Sources stop at bytes: what bytes are is decided by `dirdiff.formats`. They
  hold no state between captures, compare no Snapshots and select no Rooms.
- Git LFS pointers are expanded from local storage only.
- `/api/pull-request/prepare` fetches the forge-recorded target and head by SHA
  and computes the merge base locally. Prepared commits stay reachable for
  later captures. The manifest never contacts a forge or fetches refs.

## Captured state

- A Snapshot holds no engine result; capture runs no engine.
- Per-File line counts belong to diff engines, never to Snapshot metadata.
  Aggregate added/removed counts come from the source, both present or both
  absent.
- A File whose capture failed keeps its metadata and carries the exact reason
  in `FileMeta.capture_error`; its sides are generated diagnostics, and a caller
  checks the reason before decoding or composing them. Sibling Files stay
  available.
- Snapshot equality covers each side's full-tree identity, path presence, entry
  kind and executable bit, content identity (data and link facts), VCS tracking
  and change classification, and the lazy override with the policy text that
  supplies it. It excludes source order, labels, aggregate counts and renderer
  output.
- An equal Snapshot is reused only when it holds what current code requires of
  a Snapshot; otherwise capture makes a new one. Stored Snapshots are never
  rewritten.
- Reusing an equal Snapshot re-verifies every referenced side against its
  digest, so missing or modified content fails the manifest.
- A symbolic-link side is identified by its record, never by probing the file
  system.

## Stored trees

- A Snapshot records either one stored complete tree (its side and address) or
  the reason none could be stored. A Snapshot captured before trees were stored
  records neither.
- The other side is rebuilt as the stored tree with the Snapshot's captured
  Files laid over it. A preset's left tree is its left Files plus every file
  identical in a directory case's `old/` and `new/`.
- Stored trees are shared by all Snapshots, addressed by content, and never
  changed or removed.
- Failing to store a tree never fails capture; it is recorded as the reason.
  Two paths naming one file-system entry are such a failure, and neither is
  stored over the other.
- Room answers a Snapshot's left and right complete side trees (rebuilding the
  other side once and keeping it, or returning the stored tree for both when
  there are no Files), or the reason none can be had; it refuses an unknown
  Snapshot or one that records neither.
- Rebuilding reads only the tree store and the captured Files, never a source,
  and refuses what it cannot rebuild faithfully: a failed File on the rebuilt
  side, a path missing from the stored tree, or two paths naming one entry.
- A rebuilt side has no executable bit and no repository-reference kind, and
  holds LFS payloads where a commit holds the pointer.

## Publication

- A Snapshot is visible only once its rows are committed, referencing a
  complete, immutable directory.
- Thread placements for a new Snapshot are committed with it; reusing an equal
  Snapshot derives none. Capture callers supply no predecessor or ancestry.
- Reading Threads never creates or repairs placements. Creating a Thread
  commits its origin and first Comment together; a whole-review Thread also
  gets a placement in every existing Snapshot of its Room
  ([`comments.md`](comments.md)).
- The agent capture response points at the published Snapshot directory; its
  layout is described in
  `.agents/skills/board-review/references/snapshot_structure.md`.
- Captured Files keep absolute paths, so changing `--store-path` affects only
  new Snapshots. Database and store paths inside a reviewed repository are
  refused.
