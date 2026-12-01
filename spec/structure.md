# Structure

The Structure view shows a Snapshot as a graph of items (functions, types,
headings, whatever the engine reports) and the relations between them, so a
reviewer sees what a patch changes before reading its lines. It is a third
`view` beside `split` and `inline`, provided by App; the File lane is not
mounted while it shows.

## Analysis on request

- `dirdiff.structural_engines` holds the engine contract, the engine choice and
  the derived record. An engine is one call over two directories holding
  complete trees; it returns a complete `Analysis` or raises. The engine config
  is required and the backend invents none.
- `derive_structure` is the one place statuses are decided. It keeps every item
  of a changed File, every relation with an end in a changed File, the far
  items those relations reach, and every ancestor of a kept item on either
  side, each with its own status. A kept `parent` always names a kept item; a
  far item exists on both sides unless it is unfollowed.
- Capture runs no engine. It stores one complete tree per Snapshot, and Room
  writes both side trees from it and the captured Files (`rooms.md`), so the
  worktree never reaches the analysis: worktree content comes only from the
  captured Files. The rebuilt side's limits (no executable bit, no
  repository-reference kind, LFS payloads where a commit holds the pointer)
  are the analysis's limits too. The engine version is not part of anything
  stored.
- Each request writes both trees into a temporary directory, runs the chosen
  engine and derives the record; nothing is cached on the backend, and the
  answer lives only in the HUD's query cache, keyed with the engine.
- The answer `{kind: "unavailable", reason}` is the reason capture recorded
  when it could not store a tree (such as the worktree compared with itself),
  or any `DirdiffError` while writing the trees or analysing (such as a File
  whose capture failed, or a missing sem). Writing and analysis failures are
  computed per request, so they are never frozen into the Snapshot.
- An unknown Snapshot, and a Snapshot captured before trees were stored, is a
  bad request, refused before anything is written.

## API

- `/api/structure?snapshot_id&engine` analyses and serves the record; `engine`
  is the JSON `StructureEngineConfig`, the value the graph header's engine
  picker holds.
- The HUD rejects a record in which a relation end or a side's `parent` names
  no item.

## Graph

The view reads the record from the query cache and derives everything it
shows; nothing it computes is stored elsewhere.

- Drawn: changed items of changed Files, both ends of every added or removed
  relation, and every ancestor of those items, each in its own status from the
  record. A changed File accounts for its undrawn items.
- A File block's status is its manifest `file_kind`, not the record's. A block
  is one path, so a renamed File is two blocks. A path that is one File's old
  path and another's new path shows both statuses, never one chosen for it.
- An item kind the view does not know is still shown, so a new sem kind is
  never hidden.
- Items nest as blocks by each box's `parent`: directories, Files, items,
  child items.
- A chain of single children may merge into one box. The merged box stands for
  its innermost item: it shows that item's kind and status, carries its
  relations, and a click does what a click on that item would. A changed item,
  or one at which a changed relation ends, ends the chain, so merging never
  hides one.
- A moved item is two boxes, one in its old parent and one in its new parent,
  joined by a move arrow. A relation leaving or reaching a moved item uses the
  old box for a removed relation and the new box otherwise.
- An item sem labels `reordered` is a changed item. When nothing else about
  it changed, it is drawn and counted as moved, as one box in its one parent
  with no move arrow.
- Each block is collapsed (one box) or open (a container whose header is the
  block itself). A collapsed block accounts for the changed items and the
  changed relations hidden inside it. A block with nothing below it is never
  open.
- Every changed relation is one arrow between the innermost visible boxes
  holding its ends. The end at an open item, or at a free code item in an
  open File, is that open block itself. Relations with the same ordered pair
  of boxes and the same status merge into one arrow that accounts for each of
  them. A relation inside one collapsed box is not drawn and is counted
  there. Move arrows merge and hide the same way, and are not counted as
  relations.
- Every shown name is unique among the shown blocks.
- A corner box stands for an open block's own code, at most one per open
  block: an open File's free code item, or an open item's own code. An item's
  line ranges come from the record as the engine gives them. The block
  reserves the corner box's room, so no child or arrow inside the block
  reaches it, and relations end at the open block, never at the corner box. A
  corner box is not counted as a visible box.
- "Hide cosmetic changes" is applied in the view, not by the backend, and is
  view-local, not a stored preference. While it is on, a modified item sem
  labels only `cosmetic` that is neither moved nor renamed is not a changed
  item; it is still drawn as the end of a changed relation or as an ancestor.

## Graph state and layout

- Open state belongs to the mounted view, never the URL or storage. It starts
  with blocks opened only within a fixed budget of visible boxes, never one
  that hides no relations.
- Opening and collapsing never select. A collapse that hides the selected item
  ends the selection.
- The graph is laid out again only on an explicit action: a block opened or
  collapsed, Collapse all / Open all, the filter, Retry.
- Layout runs in one Web Worker per mounted view, so its work never blocks the
  page; the worker exists only once the Structure view is used and is
  terminated when the view unmounts. A worker that fails to load or dies fails
  that layout and every later one until Retry; Retry after such a failure
  terminates it and starts a new worker. Nothing restarts one on its own.
- A newer layout supersedes a running one: the worker finishes layouts in
  order and the older result is dropped. While a layout runs, a click on the
  graph neither selects, toggles nor ends the selection, since the boxes it
  would act on are about to be replaced; panning and the wheel still work.
- A toggle's layout is drawn once, already in place. The pan offset has no
  limit while landing the toggled block, so it always lands.
- A layout failure, landing the toggled block included, is local to the view
  and offers Retry.

## Canvas, panning and zoom

- The view has its own workspace area, which History covers.
- The graph is moved inside its canvas by one pan offset, never scrolled (a
  find-in-page scroll of the canvas is undone), so nothing under the HUD is out
  of reach.
- The graph's header never wraps, so opening the side panel never moves the
  canvas.
- A press anywhere on the canvas pans once it moves, and the click that ends
  the drag neither selects nor toggles.
- The wheel hands off between the page and the graph as a nested scroll box
  does, because the canvas never scrolls: the page stays reachable over it, and
  a sideways wheel always pans.
- Drag and wheel never lose the graph: part of it stays inside the canvas,
  and a graph already further out may only move back in.
- Zoom scales the drawn graph, never the layout, so hit targets scale with it
  and the header and side panel do not. Fit shows the whole graph in the
  canvas and returns the pan offset to the origin; the zoom range always
  includes Fit. Zooming over the graph moves the pan offset to zoom around the
  pointer and is kept from the browser's page zoom.
- The zoom level and the pan offset belong to the mounted view: they survive
  relayouts and selection, and are neither in the URL nor persisted.

## Hover and selection

- The focused box is the hovered one, else the selected item. Hover never adds
  boxes or curves and moves nothing.
- Clicking a leaf item box or a corner box selects the item and shows its item
  diff. Clicking an arrow lists the relations it stands for. Clicking a
  collapsed box's in or out strip lists the relations of every drawn arrow
  reaching or leaving that box. Clicking the selected box, arrow or strip
  again, or empty graph space, ends the selection. Selection is not in the
  URL.
- A collapsed box has an in strip and an out strip, each only while an arrow
  reaches or leaves it. An arrow counts for its source's out strip whichever
  side the layout routes it out of. Corner boxes and open blocks have none.
- Selecting an item pans its box (or its corner box) into view; any other
  change to the pan offset stops that pan where it is. Selecting an arrow or a
  strip and ending a selection move nothing, and selection never lays the
  graph out.

## Item panel

- The panel has no endpoint of its own. It finds the drawn box's File through
  ChangeSet's per-side indexes of manifest Files (old path → File, new path →
  File) and reads that File with the File lane's `/api/file-diff` query (same
  cache entry, the header's line engine), so the panel and the lane never
  disagree on rows or bay keys.
- Capture detects renames but never copies, so a path names at most one File
  on its side; ChangeSet asserts that, and the panel asserts that a box with
  both sides names one File and that a changed item's File exists.
- The panel keeps a row when its old line is in the box's old ranges or its
  new line is in the new ranges (a moved item's two boxes use one side each).
  Consecutive kept rows form runs. Each run is its own inline grid, mounted
  through the `FileCard` facade, so inline pairing, folds and virtual
  rendering work within a run.
- A fold hint survives only when it lies inside one run and does not cover
  that whole run, shifted to the run's rows.
- Line pins and Comment triggers act as in the File lane: a comment made in
  any run is the same line Thread. A far item has no diff.
- A move click reveals the move's other end only when a run holds that line,
  deciding from the runs' rows before revealing anything; otherwise it does
  nothing, as the File lane is not mounted.

## What the view does not do

- No hunk is selected. Hunk and top navigation and the split/inline toggle do
  nothing, the Next / Prev buttons are disabled, and scroll-follow is not
  installed: there is no File lane to act on. The engine picker still changes
  the item diffs.
- History uses its fixed split host, as the view has no inline History slot.
  The graph's header registers with Review as a File header does, which places
  the closed History toggle under it (`comments.md`).
- Items are not comment targets, and a moved item's two halves are not shown
  side by side.
- The item panel shows a diff only for a File that is one frame of one
  `flatfile` text bay, and move hover does not reach from one run to another.
