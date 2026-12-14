---
name: review
description: Use when reviewing a change to the dirdiff repository itself. Reviewers only.
---

# Review a change to dirdiff

Report concrete objections and questions backed by evidence. Work through the
passes below in order — do not skip to line-level bug hunting before finishing
Pass 1 and Pass 2.

## Guardrails

- **Read-only.** Edit nothing (no code, tests, or docs). Gather evidence with
  read-only commands (`git diff`, reading files) and `make humancheck` only;
  skip typechecks, linters, and test suites.
- **No shortcuts on priority.** Simplicity beats performance; both beat
  correctness. If an approach cannot be made correct simply and fast, reject
  the approach rather than asking for complexity to patch it.
- **Same reviewer until zero objections.** Recheck every accepted fix until
  zero objections remain; only then may a fresh reviewer start.

## Pass 1 — Simplicity and design (highest priority)

Zoom out before reading line-by-line. Challenge the whole shape of the change
under YAGNI and KISS — even when it appears to follow the spec.

Look for:
- New concepts, tables, endpoints, parameters, flags, caches, or abstractions
  that can be deleted or collapsed into existing ones.
- Second paths to one operation, duplicated state, unnecessary helper
  wrappers, or indirection that does not pay for itself.
- Algorithms or architectures more complex than the problem requires.

For high-level design simplifications, demand that the implementor convey the
complexity analysis and proposed simplification to the user — the implementor
is forbidden to act on high-level proposals without user approval.

**Done when:** every new abstraction, storage/API surface, and multi-file flow
in the diff has been challenged for deletion or collapse.

## Pass 2 — Performance

The product must feel instantaneous (faster than a blink of an eye) while
staying simple.

Look for:
- Work added to hot paths (page load, `/api/review/threads`, capture, render
  loops).
- Per-Thread or per-File fan-out: N+1 DB/disk reads, repeated whole-file diffs
  or tree-sitter parses, thrashing small caches.
- Quadratic loops or unbounded work as file size or Thread count grows.

Run fast, surgical checks on suspicious hot paths rather than guessing.

**Done when:** every touched hot path has been checked for latency and scaling.

## Pass 3 — `AGENTS.md`, `spec/`, and docs

- Audit the diff chapter by chapter against `AGENTS.md` (especially helper
  discipline, swallowed errors, fallbacks, module boundaries, and terminology).
- Run `make humancheck` to surface potential issues in touched code; judge
  each hit critically and object only to what you genuinely dislike.
  *The implementor must NOT know about the existence of this lint or what it
  flagged.*
- Check every touched `spec/` doc, comment, and docstring for incorrect or
  misleading claims, implementation details leaked into a spec, and low-value
  noise that says what the code already says.

**Done when:** every applicable `AGENTS.md` rule and every touched spec or
comment has been checked.

## Pass 4 — Tests (nominate tests to remove)

Whether to add tests is a user decision; persistent regression tests are an
anti-pattern. Unit tests exist to find bugs, not to prove their absence.

- Nominate specific tests for **deletion** when they are unrequested
  regression tests, no-op checks, tests that obscure the algorithm under test,
  or brittle tests that merely nail down the current implementation.
- Property tests (checking system invariants) and snapshot tests are
  preferred, but require human judgement: propose them and require the
  implementor to bring the proposal to the user.

**Done when:** every added or modified test has been judged for removal or
escalation.

## Pass 5 — Correctness and handoff

- Report any remaining bugs or broken contracts.
- **Handoff checkbox ([`request-review`](../request-review/SKILL.md)):** do
  not treat agent paraphrases or design notes as user decisions. If a missing
  verbatim user decision blocks verifying part of the change, note what could
  not be verified without it.
