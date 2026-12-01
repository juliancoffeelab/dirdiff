---
name: merge-gate
description: Use when the user asks whether a dirdiff change is ready to merge, asks to get it to merge gate, or asks to merge it, and when a board review of a dirdiff change ends.
---

# Merge gate

A one-minute audit, at the end of the work, of evidence that already exists. A
gap is reported as a gap; the audit starts no work.

"Get it to merge gate" asks for more: one fresh-context review
(`request-review`), its fixes, the checks, and the unpushed commits
consolidated into logical units. Then the audit.

## Audit the head

Name the revision: the commit, plus "with uncommitted changes" when dirty.
Evidence counts only for the content it covered.

- **Review:** a fresh-context reviewer other than the implementer reviewed the
  final change. Cite who, the Tab and Snapshot id, and its own closing
  statement of no objections. A reviewer that stopped answering made none.
- **Findings:** the board's counts for that review, added up across reviews
  when the change moved (`reviews` lists them).
- **History:** each commit is one logical unit with a message that says what it
  does. Commits answering a review round are folded into what they correct.
- **Checks:** the commands, their result, the revision. `make fullcheck` covers
  everything; fewer checks are named with what they leave out.
- **Seen in the browser:** the human looked at the visible changes in the
  running HUD; quote them, or list what to open. "None" when nothing visible
  changed.
- **Approvals:** every fallback, new test, new helper, new module and changed
  test expectation has the human's approval; quote it.

## Verdict

The first line of the reply, in one of these shapes with the real numbers:

```text
✅ READY TO MERGE · abc1234 · 21 findings, 21 resolved, 0 open · reviewed by sol
❌ NOT READY · abc1234 · 21 findings, 18 resolved, 3 open (2 waiting on author, 1 on reviewer)
❓ NOT VERIFIED · abc1234 · 21 findings, 21 resolved, 0 open · reviewer has not confirmed
```

✅ needs all six supported; any failed item gives ❌; otherwise any unverified
item gives ❓. Then one line per item with its mark and evidence, and for each
❌ or ❓ the next action and who takes it. Post the same verdict as a
whole-review Thread.

A merge the human asked for goes ahead only on ✅ and only for the revision
named; a head that moved is audited again.
