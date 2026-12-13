# Comment Threads

A Snapshot fixes the captured code; `through_activity_id` fixes the discussion
a read sees. Placement and its ordering with publication are in
[`rooms.md`](rooms.md#publication); target validation is in
[`formats.md`](formats.md#review-and-media).

## Placement

- A Thread on a File whose capture failed lands as `file_unreadable`, with no
  code location.
- `bay-lost` has a bay to mark and navigate to; `side-lost` has none.
- Private source coordinates never cross the HTTP, frontend, draft or cache
  boundaries.
- Markers use only coordinates the backend stored; the frontend mints no bay
  key.

## Reads and writes

- The first page passes no pivot and gets `through_activity_id`; every later
  page passes it back. A page includes only actions at or before the pivot.
  The agent `threads` read follows the same rule.
- The browser supplies no operation, Thread, Comment or revision identifiers.
  Repeating an action performs it again; there is no retry or replay
  protocol.

## Attachments

- A body refers to an image only as `![caption](attachment:DIGEST)`, DIGEST
  being the SHA-256 of its bytes.
- An attachment is readable only through a Snapshot of a Room it was uploaded
  to.

## Security

- A Comment body is rendered from its parsed Markdown, never from HTML. The
  only URL rendering fetches is an `attachment:` image, from the Room of the
  Thread's Snapshot; any other image URL shows as its source text.
- An attachment read serves the stored type with `nosniff`.
