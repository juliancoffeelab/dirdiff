# File meat

## File model

One manifest entry becomes one stable `FileCard` in `Husk`, `Full`, or `Lazy`
state. The article keeps the manifest file index and identity across state
replacement; header, body, hunk targets, and navigation operations change
inside that boundary. Loading and canonical backend state come from the file
lane ([`file-lane.md`](file-lane.md)). `FileCard.tsx` is the `hud/fileCard/`
facade: outside code imports only it (`local/file-card-facade` lint).

A successful backend file response becomes `FullFile` immediately. Render
admission is a separate value: before admission the card already shows its Full
header and statistics and omits the body.

Every non-terminal `FileCard` exposes at least one hunk target, carrying a file
index and a hunk index whatever its kind. A stale pseudo kind is never a
substitute for missing coordinates. Collapsing a file keeps every coordinate in
the DOM as a `skip` target. Unexpected renderer failure is terminal local
damage and is the one state that exposes none: it reports a Toast, shows an
unrecoverable strip, offers no Retry, and is not a backend `LazyFile`.

The Full header is outside `FileRendererBoundary`, so body-renderer damage
replaces only the body. File headers close only review UI anchored inside their
own outgoing DOM when a state replacement disposes them.

A Lazy header never invents values: unavailable statistics show `?`, never
zeroes.

## Bays

Bay expansion (`BayExpansion`) is held by the card, keyed by bay key, because
the card outlives body collapse and rich/virtual remounts. Expansion reads the
backend's `default_expanded` until the reviewer changes it and is dropped with
the card. Line-pin navigation opens a bay by writing that state, not by
reaching a mounted bay through the DOM.

Bay render modes (`BayRenderModes`) are `ChangeSet` state, keyed by File index
and bay key, because the File header and FileTree both show a File's aggregate
mode. A text bay registers its mode for exactly its mounted lifetime, so a File
whose body is unmounted has no mode.

Every bay, of any kind, is mounted inside a wrapper carrying `data-bay-key`.
The card keeps one `BayHandle` per mounted bay, registered on mount and removed
on cleanup, and the wrapper is how the facade finds the handle for an element.

A bay collapsed by default still writes its first hunk coordinate, and that
anchor stays landable, unlike a collapsed File's skipped hunks: a change the
reviewer cannot land on is a hidden change.

Content with no rows (`image` and `blob` bays) does not participate in
rich/virtual replacement and stays mounted, so its chrome carries its single
hunk stop. An image bay hosts one review line per side, builds the same
`LineCell` for it as a text row, and paints Comment triggers and line pins with
the same painters, because line pins and navigation act on it as on a text
line. Only the one-frame, one-bay `flatfile` text shape renders
without bay chrome.

## Text grid

`textGrid.ts` holds the row DOM of one text bay and everything done to it:
folds, Comment trigger and line-pin paint, move outlines and hover, click
delegation, and when chunks are laid out or warmed. It imports nothing from
Solid. `TextDiffGrid` is
its adapter: it creates the grid once its row host is mounted, hands it the
rendering inputs and review markers from two effects, and disposes it with the
host. The grid does not load files or select hunks. The facade also exports
the grid for the Structure view's item panel, which mounts one grid per run of
an item's rows outside any card ([`structure.md`](structure.md)). The caller
decides whether a grid draws its column header, and handles a move click by
bringing the move's other end into view: a bay through Navigation's line
navigation, asserting that the other end is in its bay. The grid cancels an
unfinished jump and shows a rejection as a failed move navigation.

- It has one persistent root and replaces its row children atomically when a
  rendering input other than review markers changes. Review marker changes only
  update classes on mounted Comment triggers; they never replace rows, detach a
  composer anchor, or erase selected-hunk DOM.
- Every row replacement, including fold changes, first closes only the review
  composer or Thread panel whose trigger is inside that grid.
- A marker paint failure, including one in reading which markers changed,
  disables every Comment trigger of that grid without reading its lines again,
  and is reported to the adapter, which shows the "Review markers unavailable"
  strip; the rows stay. The grid paints no markers again until it is remounted.
- `rowDom.ts` is the row vocabulary: it builds detached rows and holds every
  spelling of row-internal classes and attributes, with readers that turn a
  mounted line or move token back into a `LineCell` or `Move`. It has no
  reactivity, and its only listeners are fold toggles. It creates the row
  chunks, so it also holds the document-wide chunk warm-up pass, its one piece
  of retained state. The one painted line pin is found under the ChangeSet
  root the painter is given.

Backend row order is authoritative. Inline view may merge presented rows, but
hunk identity stays attached to the backend boundary that produced it. When the
bay's `interleave_inline_rows` is true, each changed equal row is one presented
row in the tool's own order: each shared stretch, then the left deletions, then
the right insertions. The shared text anchors the two sides and a disagreement
throws. Split view ignores the flag.

The rendering layer combines each engine token partition with the syntax spans
of the same row side, preserving every displayed character. Invalid engine
tokens or syntax spans fail at the backend boundary; the grid renders the parts
directly and never intersects ranges or slices source by backend offsets.
Syntax splitting never merges different move relationships.

Move outline geometry is rebuilt after row replacement and on grid resize; its
observer and listeners end with the grid. A move click changes no line pins or
hunk selection, and an unfinished jump is cancelled by a newer move click or
grid disposal.

## Folded lines

The backend marks hunk boundaries and accepts foldable ranges from the same
canonical engine-row change classification, so fold discovery never compares
row text independently or discards rows such as trailing blanks. A fold range
containing a hunk boundary is a backend contract violation and throws.

The text grid stores expanded folds locally. Expansion changes only that
grid's row DOM; it selects no hunk and neither navigates, fetches, nor changes
file collapse.

## Rich and virtual bays

Every expanded text bay alternates between rich and virtual representation,
per bay. Rich/virtual replacement changes representation only; it does not
change file state, expansion, selection, counters, or URL. Entry and exit
distances differ (hysteresis): a bay is rich before it reaches the viewport and
virtual only after it moves farther away.

- A mounting bay chooses its first representation from the stable card's
  rectangle (its own wrapper does not exist yet). Render admission mounts card
  bodies top-down, so cards above already hold their real height and a bay in
  view paints rich on its first frame.
- The exit observer suppresses virtualization while Navigation has unfinished
  commands.
- Zones are viewport multiples, so each mounted bay rebuilds its observers on
  window `resize` and on `navigation-idle`. The listener is per bay because the
  distances are the bay's own cost band. Both listeners go away when the bay
  unmounts.
- Rich to virtual: the bay is measured first and the virtual body uses that
  exact height, so the page does not jump.
- `VirtualBay` holds the complete undecorated old and new text so native browser
  search finds both sides.

## Disposal

File expansion is stored by `ChangeSet` and shared by the file list and
FileTree; state replacement creates no other expansion value.

Disposing a `FileCard` disposes its bays: each text bay disconnects its
observers and resize listener, removes its handle, and clears its registered
render mode; its grid removes its listeners and resize observer. The FullFile
body removes the card's handle and drops local fold and bay expansion state.
The card does not outlive its `ChangeSetSnapshot`; query cancellation and
observer disposal remain the lane's responsibility.

## Operations exposed to navigation

Navigation reaches a File's body only through the facade's typed handles. A
handle exists exactly while its element is mounted. File presentation never
calls `selectHunk()`.

- `fileCardAt(root, fileIndex)` returns the File's `FileCardHandle`. Its
  `prepareLine(target, abortSignal)` expands the File and the target's bay,
  then hands the line to that bay. Calling it before the FullFile body is
  mounted is a contract error.
- `bayContaining(element)` returns the `BayHandle` of the bay holding an
  element, or null outside any bay; `virtualBays(root)` returns every mounted
  virtual bay in document order.
- `BayHandle`: `mode()` is the text bay's render mode and null for an image
  bay. `enrich()` makes the bay rich and resolves once its geometry is real.
  `intersectsRichEntryZone(viewportTop)` answers without changing
  representation, and is asked only of virtual bays. `prepareLine(target,
  abortSignal)` enriches the bay, unfolds the folds holding the line, and
  returns its `LineCell` or a precise missing/stopped result. None of these
  scroll, paint a pin, select a hunk, or fetch.

The facade also spells the card's own DOM for navigation and the ChangeSet
shell, so neither reads it directly: the cards under a root, the card holding
an element, a card's file index, whether any File renderer is damaged, and the
split side a text selection stays on.
