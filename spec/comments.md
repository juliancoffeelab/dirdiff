# Comment Threads

A Snapshot fixes the captured code; `through_activity_id` fixes the discussion
a read sees. Placement and its ordering with publication are in
[`rooms.md`](rooms.md#publication); target validation is in
[`formats.md`](formats.md#review-and-media).

## Placement

- A target on an `image` or `blob` bay names the single line `1..1`; any
  other range is refused. Replacing the media makes the Thread outdated.
- A Thread on a File whose capture failed lands as `file_unreadable`, with no
  code location.
- A whole-review Thread can be read and written from every Snapshot of its
  Room.
- `bay_not_found` reaches the browser as `bay-lost`, which has a bay to mark
  and navigate to, or `side-lost`, which has none.
- Listing Threads reads no captured bytes and composes nothing.
- Private source coordinates never cross the HTTP, frontend, draft or cache
  boundaries.
- Original code is never copied into review persistence: a Thread's excerpt is
  read from its Snapshot. A target that creation accepts can always be
  rendered by later reads.

## Reads and writes

- The first page passes no pivot and gets `through_activity_id`; every later
  page passes it back. A page includes only actions at or before the pivot.
  The agent `threads` read follows the same rule.
- The browser supplies no operation, Thread, Comment or revision identifiers.
  Repeating an action performs it again; there is no retry or replay
  protocol.

## Attachments

- A body refers to an image only as `![caption](attachment:DIGEST)`, DIGEST
  being the SHA-256 of its bytes. No relation joins a Comment to an
  attachment.
- The same bytes always get the same name; a repeated upload stores nothing
  new, and the Room keeps the first uploader. An unreferenced attachment stays
  stored.
- The Room accepts PNG (APNG included), JPEG, WebP and GIF, judged from the
  bytes, never the declared type, and only when every frame decodes. SVG is
  refused. A read serves the stored type with `nosniff`.
- An attachment is readable only through a Snapshot of a Room it was uploaded
  to, and its bytes are checked against the digest on every read.

## Browser HUD

- `ReviewProvider` lives for one Snapshot, outside engine-keyed File
  rendering.
- Before the first page arrives, or after the read fails, code markers and
  File actions are disabled: unavailable Threads are never an empty set.
- Markers use only coordinates the backend stored; the frontend mints no bay
  key.
- A Comment body is rendered from its parsed Markdown, never from HTML. The
  only URL rendering fetches is an `attachment:` image, from the Room of the
  Thread's Snapshot; any other image URL shows as its source text.
- An upload from a Comment input goes to the Room of the open Snapshot. Its
  references go into the input when the upload finishes; when the input is
  gone, an error carries them instead.
- History covers one change set area, the File lane's or the Structure
  view's. A shell with no Snapshot has no History. A History action that lands
  in code closes History first, then navigates.
- Closed, History's toggle sits under the view's active registered header, or
  at the top of the change set when none is registered. File headers register,
  and so does the Structure graph's header.
- The File lane is outside the review's error boundary and stays mounted when
  it fails.
