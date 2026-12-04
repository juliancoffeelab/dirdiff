# File formats and composition

Formats turn a pair of captured File sides into what the HUD reviews. The
backend decides what a File contains; the frontend decides how each bay is
painted, by payload kind.

`formats` depends on `engines`, `rendering` and change-source data;
`rendering` depends on `engines`. Nothing in `engines` depends on `rendering`.

## Composition

    File
      Frame
        Bay

- Every File, a flat one included, arrives as frames of bays; there is no
  other File shape.
- Composition reads only the captured sides: a File's path and bytes, never
  the repository. A two-sided File gets a specialized kind only when both sides
  agree; otherwise it is text.
- A frame or bay that exists on one side only arrives as one-sided, never
  padded with blank content. An added or removed side differs from present
  empty content.
- Composition is total for captured content: a File never arrives as an error
  where a diff was expected. Bytes that are not valid text are shown as byte
  facts with the reason, never decoded with replacement characters.
- `BayBody` is the only frontend place that examines a bay's `kind`.
- The backend decides no layout, fetch timing, scrolling or painting.

## Engines and enrichment

- Composition calls a line engine ([`engines.md`](engines.md#line-engines))
  and enriches its result; enrichment never changes the engine's alignment or
  summary.

## Bays

- A bay key is File-local identity: the same captured facts always give the
  same keys in the same order. A notebook cell's key is its cell id. Line pins
  and Threads use the key the HUD renders; the frontend never derives or
  rewrites one.
- Bays arrive in document order within a File and presentation order within a
  frame; the frontend never regroups them.
- Collapsing changes only what is painted, never review coordinates, changed
  state or navigation stops.
- Each text bay numbers its hunks from zero. File-wide navigation order is the
  frontend's walk over frames, bays and their stops, in payload order.
- A changed bay is always a navigation stop. A changed bay without changed
  text rows (an image, a blob, a moved cell) carries one stop at index zero; an
  unchanged or empty text bay carries none. A File made only of bays without
  stops is zero-hunk.
- An image bay has one reviewable line and no changed-line counts. The composed
  response carries a reference; the bytes come from the media endpoint.

## Symbolic links

- A link's own bay holds its raw target spelling. The target is a separate
  collapsed bay composed by the target's format; a notebook target arrives as
  one text document.
- The change source resolves links at capture: inside the repository, without
  revisiting a path, and with a bounded target size. Nothing after capture
  follows a live link.

## Review and media

- A review target names the Snapshot File pair, bay key, side and a one-based
  inclusive line range. Only a key that composing the same Snapshot produces is
  accepted; no live content is searched and no key is guessed.
- `/api/file-media` serves the exact bytes of one image bay, named by its bay
  key. The response is immutable: Snapshot ids are never reused and the
  endpoint never reads a worktree.
- The HTTP layer never classifies Files or builds bays.
