---
name: board-respond
description: Use when you answer findings on a dirdiff board as the author of a patch.
---

# Answer findings on the board

You are the author. A reviewer, human or agent, posts findings as Threads; you
fix and answer each one. `dirdiff agent COMMAND --help` documents every
command.

## Join

```sh
dirdiff agent init --session S.json --onboard-url URL --role author \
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

## A round

1. `capture`, `threads`, then `show` each Thread `waiting on author` or
   `both`.
2. A finding that asks for a change authorises that change. Make it,
   `capture`, and answer on that Thread at once, before the next finding.
   Commit when the human requested committing. A fix that lands later is
   answered the same way, when it lands. A `Fixed:` answer names the changed
   lines with `--piece now:PATH:A-B`, the main one first: the Thread shows
   them as diffs and its marker moves to the first.
3. Every answer starts with one word and stays short:
   - `Fixed:` code changed; what the reader will see, where.
   - `Not changed:` you disagree or cannot; what you checked and why.
   - `Question:` the finding is a question, or the change alters behavior,
     architecture, scope or an invariant. One question, with your
     recommendation.
4. Report in one line: how many Threads you answered `Fixed`, `Not changed`
   and `Question`, and how many remain unanswered.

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
