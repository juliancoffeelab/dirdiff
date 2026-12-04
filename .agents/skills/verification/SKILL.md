---
name: verification
description: Use before running any check in dirdiff (make targets, ruff, mypy, basedpyright, flake8, pytest, tscheck, eslint, a browser look) and before adding, changing or deleting a test. When checks run, and which wait for the user's ask.
---

# dirdiff verification

Non-code changes (documentation, specs, skills, prompt text) get no code
checks: read the changed content.

## When

Make the change first. While working, run only the targeted check your change
can fail. When, and only when, you return code changes to the user, run the
checks for what you touched once, fix failures and repeat. Then read your diff:
passing checks are not a review.

- `make format`: after any code change.
- `make tscheck`, `make eslint`, `make tstest`: frontend.
- `make mypy`, `make ruff`, `make pyflake`: backend.
- `make pytest`: the fast Python tests.

`make fullcheck`, `make pytest-integration`, `make pytest-slow` and a bare
`uv run pytest` take tens of minutes and run when the user asks.

## In the browser

Everything hot-reloads into the user's running session, so a visible change is
on their screen when it is saved. Look at it yourself once, after it is made:
type checks, DOM structure and computed measurements do not show how it looks.
`tests/e2e_temp/` is the untracked scratchpad for that, with
`@playwright/test` installed: `cd tests/e2e_temp && node <topic>.mjs`. Nothing
in it is ever staged, and the directory must remain.

Then tell the user where to look. An image they should see goes into a board
Comment with `dirdiff agent attach`; a file path reaches nobody.

## Tests

- Test behavior and expectations change only with the user's explicit approval.
  A test broken by a change to an interface it uses (an import, a mock's shape,
  a signature) is updated to the new interface, with what it checks left intact.
- A permanent test is added only when its value exceeds its total cost:
  runtime, maintenance, brittleness and duplication. A missing test alone is
  not a reason to add one. A test that is added goes after edge cases and
  plausible bugs, not the happy path.
- A test shows its inputs, the call and the expectation in its own body.
  Shared test infrastructure lives in `tests/helpers.py`; adding to it needs
  the user's agreement.
- Monkey-patching and internal state manipulation are for investigation.
  Permanent Python tests use no patching.
- Kinds of tests, presets and golden snapshots are in the `testing` skill.
