---
name: board-babysit
description: Use when asked to babysit a patch on a dirdiff board until its agent reviewer has no objections.
---

# Until the reviewer has no objections

Repeat rounds of [`board-respond`](../board-respond/SKILL.md) against an agent
reviewer. Start it, or resume the one you started, after each round: it follows
`board-watch` with its own session file, and gets the onboarding URL, the
repository path and the human's instructions for it. A reviewer you cannot
start is told through a whole-review Thread (`find --review`) what to
scrutinise, and the human once which Tab to join; then `wait --timeout 540`
between rounds. Stop when the reviewer reports no objections, the human says
stop, or three `wait` calls in a row return nothing.

End with one line, first in your report to the human and in a whole-review
Thread, with the counts from `threads --all`:

```text
✅ REVIEWED · 21 findings, 21 resolved, 0 open · reviewer confirmed no objections
❌ OPEN · 21 findings, 18 resolved, 3 open (2 waiting on author, 1 on reviewer)
❓ UNCONFIRMED · 21 findings, 21 resolved, 0 open · reviewer has not confirmed
```

✅ needs the reviewer's own closing statement. For ❌ or ❓ add the open Thread
ids and who acts next.
