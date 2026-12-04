# Navigation

## Mounted DOM

- Navigation is scoped to one mounted `ChangeSet` root. Renderers write File
  and hunk identity into the DOM, and navigation reads it there when an
  operation runs; nothing else holds hunks or the selection.
- While an explicit navigation is unfinished, text bays make no
  rich-to-virtual exit. When the last one settles, the shell root emits
  `navigation-idle`.

## Hunk coordinates

- A hunk is addressed by manifest `fileIndex`, its bay's `bay_key` and the
  bay-local `hunkIndex`. File-state pseudo-hunks (`husk`, `lazy`, `zero`)
  carry the File index, index zero and no bay. A collapsed hunk becomes `skip`
  at the same coordinates. Which bays carry a stop is in
  [`formats.md`](formats.md#bays).
- The selection is the `data-selected-hunk-*` attributes on its `FileCard`. It
  survives representation replacement. A `real` or `skip` selection resolves
  on bay key and bay-local index, never on kind; a file-state selection
  resolves to the card's first target.
- The target's decoration does not survive replacement; only `selectHunk()`
  restores it.
- Next, Previous, FileTree destinations and scroll-follow never traverse a
  `skip` target, though one may stay selected.

## Selection

- `selectHunk()` is the only operation that changes an existing selection. Its
  direct callers are `nextHunk()`, `prevHunk()`, `scrollFollow()`,
  `navigateToFile()` and `writeInitialHunkSelection()`.
- `ChangeSetSnapshot` writes the initial selection on mount; the
  NavigationProvider outlives snapshots.
- FileTree name navigation selects hunks; line-pin navigation never does.
- A destination inside a virtual bay is enriched, with real geometry, before
  it is selected and scrolled to, so no later render-mode change displaces a
  completed navigation.

## Scroll-follow

- Scroll-follow selects only during user-driven document scrolling;
  programmatic navigation stops it. It exists only while a File lane is
  mounted, and open History stops the document from scrolling under it.
- It counts only visible, rich, participating `real` targets, and only selects:
  it never scrolls, enriches, expands or fetches.

## Hunk display

- `ChangeSetShell` publishes the selection read from the DOM as the selected
  File's index (for FileTree), each File's own position (for its header) and
  the position across all Files (for `DebugHud` only). Navigation and
  selection never read them. Before the first calculation a File's position is
  null.

## FileTree

- File and directory collapse is one shared `ChangeSet` value. FileTree
  changes only tree visibility and File expansion, and never selects or loads
  Files. Name activation goes through `navigateToFile()`, which never fetches
  and never changes expansion.
- FileTree never moves the main document.

## Line pins

- The URL hash holds at most one `pin`, `{file, bay, side, line}`, and is the
  only record of it. A pin never selects a hunk.
- `LinePins` parses, toggles the URL and cancels restoration; the lane loads;
  Navigation makes the final scroll; each bay widget paints its own pinned row.
- Paint follows rendered rows: a pinned row can vanish on collapse, fold or
  virtualization while the URL keeps the pin.
- A line-number click toggles the URL and repaints; it never navigates or
  loads.
- `ChangeSet` parses the pin once, before the lane starts. The lane loads the
  target, lazy or not, and awaits `LinePins.restore()` before later Files.
- `FileCardHandle.prepareLine()` answers `ready` with the line's `LineCell`,
  `missing` or `stopped`; it never fetches, paints, selects or scrolls. A
  completed line navigation returns the `LineCell` only while its row is still
  mounted.
- Toggling the URL and disposing the snapshot abort restoration. A pin is
  removed automatically only while the URL still holds it.
