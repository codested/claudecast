# claudecast

Claude Code sessions that talk. Three parts, one repo:

| Folder | What |
|---|---|
| `claudecast-ttsd/` | Python daemon (uv): speech queue, voice model, playback. HTTP on `127.0.0.1:7789`. |
| `claudecast-pty/` | Go pass-through pty: gives each terminal tab an id (`CLAUDECAST_TAB`) and reports its focus. App panels (Claude desktop, IDE panels) need none: the mod uses `app:<session id>` and holds focus while the app is in front. |
| `claudecast-mod/` | Claude Code mod `claudecast@claudecast`: `<say>` blocks to speech, the button row, `/claudecast:setup`. |

`install.sh` installs ttsd and claudecast-pty; `mise run test` runs every test.

## Other people use other machines

People run this on Apple Silicon Macs, Intel Macs and Linux laptops, in Zed, VS Code,
iTerm, Ghostty and others. **A change must not break a platform, a voice or a terminal you do
not use.** Concretely:

- OS-specific code goes behind `claudecast-ttsd/src/ttsd/platform/` (`Platform`, `Music`). The daemon core
  never calls `osascript`, `lsappinfo`, `dbus` or the like directly.
- Speech models go behind `claudecast-ttsd/src/ttsd/voices/` (`Voice`). The engine never imports a model
  library.
- A missing feature degrades, never fails: return `""`, `None` or a no-op, as `platform/null.py`
  does. Only a missing voice may stop the daemon, with a message that says what to do.
- Changing a protocol in `platform/__init__.py` or `voices/__init__.py` means updating every
  implementation in the same change.
- OS-only dependencies get an environment marker in `claudecast-ttsd/pyproject.toml`
  (`; sys_platform == 'darwin'`), so `uv sync` still works everywhere.
- `install.sh` must keep running on macOS and Linux and keep an existing config.
- Run `mise run test`. When you touch a platform you cannot run, say so in the PR.

## Adding a platform or a voice

- Platform: add `platform/<os>.py` implementing `Platform`, and pick it in `platform.current()`.
  Linux today gets `Null`: speech works; ducking, media keys, idle and front-app detection
  do not. Good fits for Linux: MPRIS through `playerctl` for music and media keys,
  `xprintidle` or logind's `IdleHint` for idle time.
- Voice: add `voices/<name>.py` implementing `Voice`, register it in `voices.load()`, and put
  its dependencies in an extra. `generate` yields mono float32 chunks; yield early, since the
  first chunk decides how soon the user hears anything.

## Known gaps

- App panels report no focus or blur: a session there becomes current when used and stays so
  while its app is in front (`/focus` with `hold`), and again when that app returns to the front.
  Switching sessions inside Claude desktop without typing or pressing a button does not move
  the focus.
- Kokoro has no moods; `instruct` is ignored. Ming maps each mood onto one of seven emotions.

## Questions about using it

"Which voices can I use", "change the voice", "make it faster" are about the running setup, not
the code: answer them with the `/claudecast:settings` skill (`claudecast voices`, `claudecast
preview`), not from `voices/`. The voice engines (`qwen3-mlx`, `ming`, `kokoro`) are a different thing: each
has its own speakers.

## Code comments

A comment says why the code is the way it is now: no history, no ticket ids, no restating
what the code does, at most three lines.
