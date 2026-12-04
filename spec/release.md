# Installed release

One console command, two installation forms. An editable installation is the
development application; a standard installation is the release application,
with a compiled HUD. Both expose the same API and Tab behavior.

## Installation mode

- The installed distribution's `direct_url.json` alone selects the mode.
  Missing metadata, malformed JSON or an invalid direct-URL shape stops the
  command. An index installation has no `direct_url.json` and is release.
- Development keeps its state under `~/.local/share/dirdiff/`, release under
  `~/.local/share/dirdiff/release/`. Neither reads or copies the other's. The
  database default applies to every command, `dirdiff mark` included.

## The installed package

- A standard wheel carries everything the command needs at runtime: the
  compiled HUD, the Alembic configuration and migrations, the agent skills and
  the presets. It never needs the checkout, Bun, frontend source or
  `node_modules`. Presets that need filesystem symlinks are left out.
- Development reads the checkout's migrations and `.agents/skills`.
- The CLI chooses one absolute Preset root (`--presets-root` when given) and
  passes it to the server, which discovers nothing.

## Servers

- `create_app` serves no frontend. Release serves `index.html` at `GET /` for
  any query string and the build at `/assets`; any other unknown path is a 404.
  Release is one server, without reload or Vite.
- A development HUD is always paired with its backend.
- The development backend restarts on a Python change under `src/dirdiff` or
  `alembic/versions`, and opening the database upgrades it. A revision the
  database already records is not rerun. The watch list is fixed at launch.
- A stop or reload waits at most five seconds for open requests, then cancels
  them, and each cancelled request gets HTTP 500. A synchronous handler's
  thread carries on with its work.
