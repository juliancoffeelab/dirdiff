---
name: merge-gate
description: Use when the user asks whether a dirdiff change is ready to merge, asks to get it to merge gate, or asks to merge it, and when a board review of a dirdiff change ends.
---

# Merge gate

The verdict tells the human, at a glance, whether the change is fully reviewed
and every reviewer finding is settled. It is an audit of evidence that already
exists and takes about a minute: a gap is reported as a gap.

Preparation is separate and happens only when the human asks to "get it to
merge gate". That phrase asks for one fresh-context review (see
`request-review`), the fixes it leads to, the checks, and consolidation of the
change's unpushed commits into its logical units. Then audit.

## Audit the current head

Name the revision first: the commit, plus "with uncommitted changes" when the
worktree is dirty. Evidence counts only for the content it covered; say which
later changes it does not cover.

- **Review:** a reviewer other than the implementer, with fresh context,
  reviewed the final substantive change against the input listed in
  `request-review`. Cite who, which review (Tab and Snapshot id) and the
  reviewer's own closing statement of no remaining objections. A reviewer that
  stopped answering has not made that statement.
- **Findings:** the board verdict of `babysit-patch` for that review, with its
  counts. A change that moved to another review (a Head review follows the
  HEAD commit) has its counts added up across them; `reviews` lists them.
- **History:** each commit of the change is one logical unit with a reason to
  stand alone and a message that says what it does. Commits that only answer a
  review round are folded into the commit they correct. A planned squash is
  not a finished one.
- **Checks:** the commands run, their result and the revision they ran on.
  `make fullcheck` covers everything; fewer checks are named with what they
  leave out.
- **Seen in the browser:** each user-visible change has a screenshot or a
  described interaction from the running HUD. "None" when nothing visible
  changed.
- **Specs and skills:** code and its document under `spec/` changed together,
  and so did the Snapshot directory reference when its layout changed. "None"
  when neither applies.
- **Approvals:** every fallback, new test, new helper, new module and changed
  test expectation in the diff has the human's approval; quote it.

**Complete when:** each of the seven is supported, failed or unverified for the
named revision.

## Return the verdict

The first line of the reply to the human is the headline, in exactly one of
these shapes, with the real numbers:

```text
✅ READY TO MERGE · abc1234 · 21 findings, 21 resolved, 0 open · reviewed by sol
❌ NOT READY · abc1234 · 21 findings, 18 resolved, 3 open (2 waiting on author, 1 on reviewer)
❓ NOT VERIFIED · abc1234 · 21 findings, 21 resolved, 0 open · reviewer has not confirmed
```

✅ needs all seven items supported. Any failed item gives ❌; otherwise any
unverified item gives ❓. Then one line per item, marked ✅, ❌ or ❓ with its
evidence, and for each ❌ or ❓ the next action and who takes it. Thread ids go
with the open Threads only.

Post the same verdict on the board as a whole-review Thread, so the review
ends with it.

A merge the human asked for goes ahead only on ✅ and only for the revision
the verdict names; a head that moved since is audited again.
