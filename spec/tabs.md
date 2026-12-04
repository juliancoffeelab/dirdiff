# Tabs and preferences

## Tabs

- A Tab holds one complete `DiffParams` and passes it unchanged to `ChangeSet`
  and the manifest, as one JSON `selection` query value.
- A repository-backed selection exists only with a repository.
- `engine` is independent of `DiffParams` and takes no part in manifest or Room
  identity. The URL holds only the engine name.
- `view` is `split` or `inline`, which show the File lane, or `structure`,
  which replaces it with the Structure view under the same Snapshot and
  `ReviewProvider`. Switching between `split` and `inline` keeps the mounted
  lane.

## Structure view

- The Structure view shows a Snapshot's record as a graph of items and
  relations.
- `GET /api/structure?snapshot_id&engine`, where `engine` is the JSON
  `StructureEngineConfig`, answers the record of that Snapshot from that
  structural engine ([`engines.md`](engines.md#structural-engines)).
- The record reflects the Snapshot only, never the worktree, so the limits of
  a rebuilt side ([`rooms.md`](rooms.md#stored-trees)) are its limits.
- A Snapshot that cannot be analysed answers `{kind: "unavailable", reason}`
  with status 200. That answer is not part of the Snapshot: asking again
  analyses again.
- An unknown Snapshot, or one captured before trees were stored, is a bad
  request.
- While it shows, the File lane is not mounted: no hunk is selected and
  scroll-follow is not installed.
- The item panel reads an item's File through the File lane's
  `/api/file-diff` query, with the header's line engine, so the panel and the
  lane never disagree on rows or bay keys.
- A comment in the item panel is the same line Thread as in the File lane.
- History uses its fixed split host, and the graph's header registers with
  Review as a File header does ([`comments.md`](comments.md)).

## Preferences

- Preferences change only through `savePreferences`. A save that completes
  after its Profile was left never overwrites the current local cache.
- localStorage holds preference values only, with no Profile identity. A
  Profile's read writes the database value into it; an anonymous read uses it.
  A field absent from a stored anonymous value takes the localStorage schema's
  explicit default; over HTTP every field is required.
- A Profile's preference row is created with initial values only when absent;
  a save replaces all values.
- The custom Git word pattern is kept whatever mode is selected; NULL means
  none was entered. Only Git compiles it, and its rejection reaches the File
  card as an engine error.
