---
name: board-watch
description: Use when you review a patch on a dirdiff board and stay until the review is over.
---

# Review until the review is over

Follow [`board-review`](../board-review/SKILL.md), and after each round
`wait --timeout 540` for the author and recheck. When a `wait` times out, run
`reviews`: a `head` review follows the HEAD commit, so an author who committed
continues in a new review; join it with `init --identity-from S.json`. The
review is over when the human says so, or when nothing is open and three `wait`
calls in a row time out.
