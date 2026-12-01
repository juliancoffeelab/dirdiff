# Rooms and captured file state

## Purpose

A Room contains Snapshots and review Threads. One Tab's law of correspondence
selects the Room. `RoomLord` and `Room` are the only application boundary used
by HTTP and rendering; Snapshot capture, publication, and relational records do
not cross it. `RoomLord` calls `dirdiff.db` and issues no SQL.

The HUD knows only the opaque `snapshot_id` returned by `/api/manifest`. It does
not know Room identity, Room lifetime, or storage layout. Snapshot ids are never
reused.

## Contract

- `corresponding_room` applies the law of correspondence only to find or create
  the Room. It separately uses the supplied capture inputs to capture or reuse
  the current state. Snapshot identity never participates in correspondence.
- `find_room` is for follow-up endpoints: a Snapshot key is globally unique, so
  it finds the containing Room without a correspondence law or live source state.
- A Room never stores or implies a selected Snapshot key. Every File and Thread
  operation names its Snapshot explicitly.
- Neither Room nor RoomLord receives a repository/catalog service or live source
  root, resolves a revision, or constructs a source. `Room.capture_context()`
  returns the persisted selection and Mark id (absent for Preset Rooms); source
  setup interprets them outside Room, and passing them back to
  `corresponding_room` selects the same Room.
- A File with a persisted `capture_error` carries the exact reason in
  `FileMeta.capture_error`; its captured bytes are generated diagnostics.
  Callers must check it before decoding or composing the sides.
- Snapshot-scoped `threads` results bind every `Thread` to the supplied
  Snapshot and require its placement there. Room-scoped results include every
  discussion whose origin belongs to the Room; when the supplied Snapshot
  predates a Thread, the handle is bound to its origin Snapshot. Comment and
  lifecycle operations use the handle's bound Snapshot. Room neither
  interprets private source coordinates nor implements discussion state
  transitions.
- After capture, `/api/lazy-info`, `/api/file-diff` and `/api/file-media` read
  captured state only; they never reload Git, index, worktree, or preset
  contents.
- Agent routes capture through the same `corresponding_room` operation as the
  browser manifest and introduce no other Room identity. None recovers a Room
  from a Snapshot to recapture it.
- Repository-mark removal deactivates the Mark instead of deleting its row, so
  Room and Snapshot identity survive; marking the same path again reactivates
  the same Mark id.

## Law of correspondence

The key is canonical JSON built by RoomLord from the selection; Room does not
interpret it. SQLite compares it for equality only, and partial unique indexes
keep marked and Mark-less Room identities distinct despite nullable uniqueness.

- Head: `{"commit": baseline}`. Git setup supplies the HEAD commit id, or the
  empty-tree hash for unborn HEAD. The baseline stays frozen after HEAD advances;
  a new Head capture from the browser selects a new Room. An agent descriptor
  carries the baseline explicitly, so it keeps comparing against it.
- Compare Refs: `{"left": identity, "right": identity}`. Commit-backed refs are
  frozen to commit ids; `index` and `worktree` stay as live ephemeral sides.
  Snapshot labels use these canonical values, not the request's ref spelling.
- Branch Review: `{"base": identity, "review": identity}`. Opaque non-null JSON
  to Room; Git setup resolves the branch pair freshly for each capture.
- Pull Request: the URL as a JSON string. The merge-base and head commits used
  for capture do not identify the Room and cannot replace, extend, or verify
  the URL key. Its base and source branch names are display facts, outside Room
  and Snapshot identity.
- Preset: `{"catalog": id, "subset": id}` in one Mark-less Room.

## Change sources

- Observation obtains complete content identities, acquiring any data needed to
  do so. The source retains those results for its one capture lifetime; later
  `load` calls return the observed data or read the exact listed immutable
  version and never reread mutable sides.
- Callers never reconstruct File pairing: absent sides stay absent.
- Sources do not compute whole-Snapshot equality, select Rooms, or retain state
  between captures. Loading stops at bytes; what bytes are is decided by
  `dirdiff.formats`.
- Git LFS pointers are expanded from local storage only; no download or filter
  runs, and the local store's content-addressed objects are trusted without
  recomputing their digest.
- Pull Request preparation (`/api/pull-request/prepare`) fetches the
  forge-recorded target and head objects by SHA and computes the merge base
  locally; it never selects a newer revision from updated tracking refs. Each
  observed commit is retained under `refs/dirdiff/prepared/<sha>` so restored
  review URLs stay capturable after Git garbage collection; these refs never
  expire and are independent of Room and Snapshot identity. Manifest uses the
  URL only for correspondence and the two commits only for capture; it never
  contacts a forge or fetches refs.

## Captured state

- Per-File replaced or modified line counts belong to diff engines, never to
  Snapshot metadata. Aggregate added/removed counts come from the source and are
  both present or both absent; untracked worktree Files stay outside Git's
  tracked aggregate.
- RoomLord never chooses acquisition order from entry kind, Git modes, storage
  ids, or link facts. The source holds one complete observation per capture and
  hides exact-version reads, filesystem access, LFS expansion, gitlinks, and link
  traversal. Observation is sequential across Files and promises no atomic
  worktree view and no retries.
- An expected outer failure is contained to its side: capture keeps the File
  metadata, writes machine-generated diagnostic content, and persists the exact
  error. Sibling Files stay available. Unexpected programming failures abort
  capture.
- Snapshot equality covers: each side's opaque full-tree identity (what the
  source needs beyond the captured Files to determine that side's complete
  tree, see Stored trees); left/right path presence; entry kind and executable
  bit per present side; each side's opaque source content identity (data and
  link facts); VCS tracking and change classification; the lazy override and the
  complete source policy text supplying it. It excludes source order, labels,
  aggregate counts, directory-tree output, and renderer output. Canonical path
  sorting defines the hash input only.
- The hash input starts with a versioned domain. It moves forward whenever the
  equality facts change or what a stored Snapshot must contain changes (its
  stored tree included): an equal Snapshot is reused as stored, so without the
  move a capture after the change would keep a Snapshot the code no longer
  accepts. Old Snapshots stay readable as they are and are never rewritten; a
  new capture gets a new Snapshot.
- Sources namespace their side identities so incompatible materialization rules
  cannot silently identify equal data. Room treats one full-tree identity, the
  stored side's, as a storage address (Stored trees); the others it only
  hashes.
- A source may establish content identity without loading bytes, so an
  already-captured successful Snapshot stays independent of source availability.
  If acquisition finds a side unavailable and changes an identity, equality is
  rechecked before publication.
- Per-side content digests authenticate each published raw side; link metadata
  and optional reached data are authenticated separately. Reusing an equal
  retained Snapshot re-verifies every referenced raw side, link metadata, and
  link target against its digest, so missing or modified content fails the
  manifest instead of advertising an unreadable Snapshot.

## Relational state

Absence is represented by row absence: an absent File side, a symlink record,
a lazy reason, and its content have no row. A symlink row belongs to one present
side; its target path and hash are present together, only after a successful
walk. Chain hops, the terminal diagnosis, and the final repository target stay
in the authenticated metadata, not relationally. No relation stores manifest
ordering, directory trees, display names, rendered rows, or per-File line
counts. The Tab lives on the Room relation only. The lazy-reason content
relation retains the exact preset metadata input that participated in identity
without adding it to Room File metadata. A symbolic-link side is identified by
its link row, never by a filesystem probe.

## Stored trees

- A Snapshot stores one complete tree as captured state: the side the source
  reads apart from the captured Files (a commit, or the index when it is read
  as its own tree; the left one when both sides qualify). The other side is not
  stored; Room rebuilds it as the stored tree with the Snapshot's captured
  Files laid over it, in either direction: every path a File has on the stored
  side is removed, directories that removal empties go too, and every
  other-side File is written. A preset's left tree is its left Files and every
  file identical in a directory case's `old/` and `new/`.
- The tree store is shared by every Snapshot of every Room. A tree is
  addressed by its source's full-tree identity, which determines its content,
  so capture writes it only when that address is absent: into staging, then
  one rename, and a concurrent capture that stored it first keeps its tree.
  Stored trees are never changed or removed.
- A Snapshot records exactly one of: its stored tree (side and address), or
  the reason no tree could be stored, such as the worktree compared with
  itself, which has no tree the source reads. A tree that cannot be stored
  never fails capture: a source raises `DirdiffError` for every failure to
  write it, Git's and the file system's included. Two paths that name one
  entry on the file system the tree is written to (paths differing only in
  case on a case-insensitive one, or a file where another path needs a
  directory) are such a failure, naming both paths; neither is stored over the
  other. A Snapshot captured before trees were stored records neither and has
  no trees.
- Room answers a Snapshot's stored tree or its recorded reason, and raises for
  an unknown Snapshot and for one that records neither: a request can name a
  Snapshot captured before the upgrade, so that is a refused request, not a
  value of the Snapshot.
- Rebuilding reads only the tree store and the Snapshot's captured Files,
  never a source. It raises for a File with a capture error that has an
  other-side File (the record does not say which side failed), when the stored
  tree lacks a path a File has on its side, and, as capture does, when two
  paths of the rebuilt side name one entry on this file system; the paths the
  stored tree left in place count under their spelling there. Capture and
  rebuild apply that one check. A missing stored tree is a broken store and
  asserts.
- Limits of a rebuilt side, accepted: the Snapshot stores neither the
  executable bit (rebuilt Files are never executable) nor the
  repository-reference kind (a rebuilt repository reference is a file holding
  its id, and a stored tree holds none, so a modified or deleted one makes the
  rebuild raise), and its LFS sides hold the payload where a commit tree holds
  the pointer.

## Publication

- A link side has private `left-link.json`/`right-link.json` and, after
  successful resolution, `left-target`/`right-target` beside it. Final absolute
  paths are fixed once at publication and stored; later reads never probe
  sibling filenames to decide whether a side is a link.
- Under the database-wide advisory lock, capture rechecks for equal state,
  renames the complete staging directory to `snapshots/<snapshot_id>`, and
  inserts all rows in one transaction. A Snapshot is visible only through
  committed rows referencing a complete immutable directory. If derivation or
  publication fails after the rename, the directory is moved back to staging
  and removed.
- Before publication, a new Snapshot's stored tree is written to the tree
  store if its key is not there yet (Stored trees).
- Thread placement derivation reads the new Snapshot's captured bytes, so it
  runs after the rename and before the transaction; placements are committed
  with the Snapshot. A genuinely new Snapshot derives only the placements it is
  missing; reuse of an equal Snapshot derives none. Capture callers never select
  a predecessor or supply ancestry. Ordinary Thread reads never create or
  repair placements; creating a Thread inserts its origin row and first
  Comment action in one transaction. A whole-review Thread's creation also
  inserts its placement into every existing Snapshot of the Room, in that same
  transaction (see `comments.md`).
- The agent capture response points at this same published directory; it
  creates no other representation. Private `*-link.json` and `*-target` files
  are not changed Files.
- Captured File rows retain absolute paths, so changing `--store-path` affects
  only new publication and does not relocate existing Snapshots. Database and
  store paths inside a reviewed repository are rejected before storage
  directories are created.
