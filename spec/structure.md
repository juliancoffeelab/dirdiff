# Structure

The Structure view shows a Snapshot as a graph of items and the relations
between them. It is a third `view` beside `split` and `inline`; the File lane
is not mounted while it shows, so no hunk is selected and scroll-follow is not
installed.

## Analysis

- An engine is one call over two directories holding complete trees; it
  returns a complete `Analysis` or raises. The engine config is required and
  the backend invents none.
- `derive_structure` is the one place statuses are decided. A kept `parent`
  always names a kept item; a far item exists on both sides unless it is
  unfollowed. The HUD rejects a record in which a relation end or a `parent`
  names no item.
- Capture runs no engine. Room writes both side trees from the Snapshot's
  stored tree and its captured Files (`rooms.md`), so the worktree never
  reaches the analysis, and the rebuilt side's limits (no executable bit, no
  repository-reference kind, LFS payloads where a commit holds the pointer)
  are the analysis's limits too.
- Nothing is cached on the backend; the record lives only in the HUD's query
  cache, keyed with the engine config.
- "Hide cosmetic changes" is an option of dirdiff's sem engine (sem has no
  such flag), stored as a preference, not a view filter: with it, the engine
  reports a pair sem judged non-structural as unmodified. Toggling it is a new
  record, so the graph remounts with fresh view state.
- `{kind: "unavailable", reason}` is the reason capture recorded when it could
  not store a tree, or any `DirdiffError` while writing the trees or
  analysing. Those failures are computed per request, never frozen into the
  Snapshot.
- An unknown Snapshot, or one captured before trees were stored, is a bad
  request, refused before anything is written.

## Graph

- The view derives everything it shows from the record in the query cache;
  nothing it computes is stored elsewhere.
- No change is hidden: every changed item and changed relation is drawn or
  counted by the box that hides it. Merging a chain of single children never
  hides a changed item or a changed relation's end, and an item kind the view
  does not know is still shown.
- A File block's status is its manifest `file_kind`. A path that is one File's
  old path and another's new path shows both statuses, never one chosen for
  it.
- sem labels an item `reordered` even when nothing else about it changed; the
  view counts that as a move within its one parent.
- Every shown name is unique among the shown blocks.

## State and layout

- Open state, selection, zoom and the pan offset belong to the mounted view:
  never in the URL or storage.
- The graph is laid out only on an explicit action: a block opened or
  collapsed, Collapse all / Open all, Retry. Hover and selection
  never lay it out; hover moves nothing.
- A collapse that hides the selected item ends the selection.
- Layout runs in one Web Worker per mounted view, so it never blocks the page.
  The worker starts on first use and is terminated when the view unmounts. A
  worker that fails to load or dies fails every layout until Retry, which
  starts a new worker; nothing restarts one on its own.
- A newer layout supersedes a running one: the worker finishes layouts in
  order and the older result is dropped. While a layout runs, a click on the
  graph does nothing, since the boxes it would act on are about to be
  replaced.
- A layout failure is local to the view and offers Retry.
- The graph moves by one pan offset, never by scrolling (a find-in-page scroll
  of the canvas is undone), and part of it always stays inside the canvas.
  Zoom scales the drawn graph, never the layout, so hit targets scale with it.

## Item panel

- The panel reads the item's File with the File lane's `/api/file-diff` query
  (same cache entry, the header's line engine), so the panel and the lane
  never disagree on rows or bay keys.
- Capture detects renames but never copies, so a path names at most one File
  on its side; ChangeSet and the panel assert it.
- A comment made in any run of the panel is the same line Thread as in the
  File lane.
- A move click decides from the runs' rows whether the other end is shown
  before revealing anything.
- History uses its fixed split host, and the graph's header registers with
  Review as a File header does (`comments.md`).
