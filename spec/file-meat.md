# File meat

## FileCard

- One manifest entry is one `FileCard`, in `Husk`, `Full` or `Lazy` state. Its
  manifest index and identity never change across states. Loading comes from
  the File lane ([`file-lane.md`](file-lane.md)).
- `FileCard.tsx` is the facade of `hud/fileCard/`; outside code imports only
  it.
- A successful File response is `Full` at once; admission only decides whether
  the body is mounted.
- Every card exposes at least one hunk target with a File index and a hunk
  index, except one whose renderer failed unexpectedly: that card is terminal,
  exposes none, and is not a backend `LazyFile`.
- A collapsed File keeps every coordinate as a `skip` target.
- Body damage never replaces the Full header.
- A Lazy header shows an unavailable statistic as `?`, never as zero.

## Bays

- Bay expansion starts from the backend's `default_expanded` and lives as long
  as the card. Line-pin navigation opens a bay through that state.
- Bay render modes are `ChangeSet` values keyed by File index and bay key, and
  exist exactly while their text bay is mounted.
- Every bay is mounted in a wrapper carrying `data-bay-key`.
- A bay collapsed by default still exposes its first hunk coordinate as a
  landable target.
- An image bay has one review line per side, with the same `LineCell`, Comment
  triggers and line pins as a text row.

## Text grid

- `textGrid.ts` holds the row DOM of one text bay. It loads no Files and
  selects no hunks. The facade exports it for the Structure view's item panel
  ([`tabs.md`](tabs.md#structure-view)).
- The grid's caller decides whether it draws a column header and where a move
  click leads.
- A review marker change never replaces rows. Any other rendering change
  replaces rows, and first closes the review composer or Thread panel anchored
  in that grid.
- Backend row order is authoritative; inline view may merge rows but keeps
  each hunk on the boundary that produced it. With `interleave_inline_rows`,
  inline view presents each changed equal row in the tool's order: shared
  stretches, then left deletions, then right insertions. Split view ignores the
  flag.
- Engine tokens and syntax spans are validated at the backend boundary; the
  grid renders their combination without losing a displayed character, and
  never merges different move relationships.
- A move click changes no line pins and no hunk selection.

## Folded lines

- Hunk boundaries and foldable ranges come from the same engine-row change
  classification. A fold containing a hunk boundary is a backend contract
  violation.
- Unfolding changes only that grid's rows: it selects, navigates, fetches and
  collapses nothing.

## Rich and virtual bays

- Each expanded text bay is rich or virtual. Switching changes representation
  only, never File state, expansion, selection, counters or the URL, and never
  moves the page.
- No bay leaves rich while Navigation has unfinished commands.
- `VirtualBay` holds both sides' complete text, so browser search finds it.

## To navigation

Navigation reaches a File's body only through the facade's handles, each
existing exactly while its element is mounted. File presentation never calls
`selectHunk()`.

- `fileCardAt(root, fileIndex)` returns the `FileCardHandle`. Its
  `prepareLine(target, abortSignal)` expands the File and the target's bay and
  hands the line to that bay; it requires a mounted Full body.
- `bayContaining(element)` returns the bay's `BayHandle`, or null;
  `virtualBays(root)` returns mounted virtual bays in document order.
- `BayHandle.mode()` is a text bay's render mode, null for an image bay.
  `enrich()` resolves once the bay is rich with real geometry.
  `intersectsRichEntryZone(viewportTop)` answers for a virtual bay without
  changing it. `prepareLine(target, abortSignal)` enriches, unfolds and returns
  the `LineCell` or a missing/stopped result.
- None of these scroll, paint a pin, select a hunk or fetch.
- The facade spells the card DOM for navigation and the shell: cards under a
  root, the card holding an element, a card's File index, whether any renderer
  is damaged, and the split side a text selection stays on.
