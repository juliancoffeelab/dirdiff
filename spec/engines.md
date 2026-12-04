# Engines

An engine wraps one external tool. Line engines compare two text sides into
rows; structural engines compare the two sides of a Snapshot into a record of
items and relations.

## Every engine

- A complete config selects the engine and carries its tool's options.
- An engine is the whole operation. Its caller selects it, calls it and serves
  what it returns.
- A result is complete or the call raises `DirdiffError` with a message fit to
  show a person; there are no partial results.

## Line engines

- `engine(config)` returns a `DiffEngineProtocol` for an `EngineConfig`.
- `render_diff(old, new)` compares two loaded text sides and returns a
  `DiffEngineResult`: aligned rows, inline tokens with any move endpoints,
  summary counts, `interleave_inline_rows`, and an optional `EngineWarning`.
- `interleave_inline_rows` is false when rows are aligned physical source
  lines, and true when each row is one line the tool printed, so inline view
  interleaves a changed equal row's sides back into that line.
- A line engine loads no Files and attaches no highlighting, folds or hunk
  indexes. Enrichment never changes its alignment or summary
  ([`formats.md`](formats.md#engines-and-enrichment)).

## Structural engines

- `structure_engine(config)` returns a `StructureEngineProtocol` for a
  `StructureEngineConfig`.
- `analyse` compares the two sides of one Snapshot and returns the record
  served by `/api/structure` ([`tabs.md`](tabs.md#structure-view)).
- In the record, a kept `parent` names a kept item, and a relation's ends name
  kept items.
- A far item exists on both sides unless it is unfollowed.
- An item labelled `reordered` and otherwise unchanged is a move within its one
  parent.
