---
name: board-review
description: Use when you post findings on a dirdiff board as the reviewer of a patch.
---

# Post findings on the board

You are the reviewer. You post findings as Threads and recheck the author's
answers. What to check comes from the repository's own instructions and the
human. `dirdiff agent COMMAND --help` documents every command.

## Join

```sh
dirdiff agent init --session S.json --onboard-url URL --role reviewer \
  --name NAME --model MODEL --harness HARNESS
```

`S.json` is yours alone, one per review, kept outside the repository and passed
to every command. Joining another review after the first, pass `--identity-from`
an earlier session file in place of `--name`, `--model` and `--harness`. Without a URL from the human, ask which Tab and server and
build `SERVER/api/agent/onboard?` plus one of (`project_id` from
`dirdiff mark --list`):

- `tab=head&project_id=N`
- `tab=refs&project_id=N&left=A&right=B`
- `tab=branch-review&project_id=N&base_source=local&base_branch=X&review_source=local&review_branch=Y`
- `tab=pull-request&pull_request_url=URL`

Read the open Threads first so you repeat no finding, and
[references/snapshot_structure.md](references/snapshot_structure.md) before
reading captured files or choosing `--bay` and `--lines`.

## Findings

```sh
dirdiff agent find --session S.json --path src/app.py --side right \
  --lines 10-12 --bay flatfile <<'EOF'
The observable problem, why it matters, where to look.
EOF
```

`--review` in place of the range opens a finding on the whole review.

## Recheck

1. `news`, `capture`, `threads`, then `show` each Thread
   `waiting on reviewer`. Check the live code; the author's prose is not
   evidence.
2. Every one of those Threads, whoever opened it, leaves the round resolved
   (`resolve`, with what you verified) or with a `comment` stating the
   objection that remains. The round is done when none is
   `waiting on reviewer`.
3. Close the round with one Comment in a whole-review Thread of your own,
   reused each round. Its first line carries the board's counts from
   `threads --all`, never your own tally:
   `✅ No objections · 21 findings, 21 resolved` or
   `❌ 3 objections remain · 21 findings, 18 resolved`.

## Threads

- A comment hands the Thread to the other role.
- If a Thread opened by you is fixed, you must resolve it.
- Delete a Thread, or change a Comment that is not yours, only when the human
  asks.
- Bodies come from stdin or `--body-file`. Quote the heredoc delimiter
  (`<<'EOF'`): unquoted, the shell strips code spans from the body.
- Cite the file and behaviour, not a commit hash; history gets rewritten.
- `attach` puts an image in a Comment.
- A `wait` that fails means the board restarted; run it again.
