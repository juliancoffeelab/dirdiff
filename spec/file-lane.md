# File lane

The File lane loads the Files of one mounted snapshot for `FileCard`, and ends
when the snapshot is disposed.

## The snapshot

- A mounted snapshot's `DiffParams`, complete engine config, manifest,
  `snapshot_id` and manifest-order File list never change. The engine is not
  part of manifest or Room identity.
- An engine config change, Git options included, replaces the lane and keeps
  the manifest, the Snapshot and `ReviewProvider`. A preference change that
  leaves the config equal replaces nothing.
- A File index is its depth-first manifest index, stable for the snapshot and
  shared by the lane, `FileCard`, navigation and FileTree.
- An inactive Tab mounts no snapshot, and neither does the Structure view.

## Backend

- One File query is one manifest entry of one Snapshot under one complete
  engine config, and the whole config is part of its key.
  `word_boundary.regex` is part of it only under mode `custom`.
- A File response names its manifest entry. Lazy-info describes exactly the
  manifest entries marked lazy, once each, each with a lazy reason.

## To `FileCard`

For each manifest index the lane supplies:

- one `Husk`, `Full` or `Lazy` state;
- whether the File is admitted for rendering;
- load and Retry operations, which enqueue in the lane;
- manifest identity and statistics.

`FileCard` never observes a query and never makes a request.

## To the host

- File expansion belongs to the host. When an explicit or line-target load
  succeeds, the lane tells the host, which expands the File unless the user
  collapsed it meanwhile.
- The host turns a line pin into one manifest index and gives the lane that
  index and a restoration gate. Loading after the target waits until
  restoration finishes. A failed target leaves the pin dormant, and Retry
  reuses it; the URL is unchanged.
- One File's failure never stops later Files.
- Reload stops the lane and awaits it, resets File expansion, then refetches
  the manifest.
- After the snapshot is disposed, nothing from it writes the DOM, reports
  progress or scrolls.
