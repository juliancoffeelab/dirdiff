---
name: request-review
description: Use when you implemented a change to dirdiff and are about to ask for its review.
---

# Handing work to a reviewer

Give the reviewer:

- the outcome and scope under review;
- the user's relevant messages verbatim: corrections, approvals, rejected
  alternatives, deferrals. A paraphrase is not a user decision;
- the diff;
- which checks ran, with their result.

The reviewer reads the specs and the code itself. Its own instructions are the
`review` skill; do not read them.

When the user requires a zero-objection review, the same reviewer rechecks
every fix until it reports zero objections. A fresh reviewer starts only after
that, with fresh context and the same input.
