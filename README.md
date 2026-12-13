# claudecast

Claude Code sessions that talk. Claude wraps what you must hear in `<say>` blocks, and a local
daemon speaks them: the tab you look at in full, other tabs as a short "your session is ready".

![The claudecast row above the prompt in Claude desktop: pause, stop, replay, mute and settings](docs/claude-desktop.png)

## Install

```sh
claude plugin marketplace add codested/claudecast
claude plugin install claudecast@claudecast
```

Then, in Claude Code, run `/claudecast:setup`. It clones this repo to
`~/.local/share/claudecast/src`, runs `install.sh`, and in a terminal starts `claude` through
`claudecast-pty`. In Claude desktop, add the marketplace `codested/claudecast` under + next to the
prompt, then Plugins; setup needs nothing more there.

Needs git, [uv](https://docs.astral.sh/uv/) and Go; on Linux also `libportaudio2`. The skill
tells you what is missing.

| Machine | Voice | Size | Moods |
|---|---|---|---|
| Apple Silicon Mac | Qwen3-TTS 1.7B on MLX | 4.4 GB | yes |
| Intel Mac, Linux | Kokoro 82M on CPU | 350 MB | no |

## Daily use

```sh
claudecast say "hello" --mood pleased   # speak a test line
claudecast voices                       # the speakers this voice model has
claudecast preview serena --speed 1.5   # hear a voice; changes nothing
claudecast reload                       # apply config.toml's voices, speeds and background now
claudecast mute | unmute | stop | replay [tab] | status
mise run daemon:logs                # follow the log
mise run daemon:restart             # after editing ~/.config/claudecast/config.toml
```

A row above the prompt (a card in Claude desktop) pauses or resumes, stops, replays the tab's
last message, and mutes every tab. Settings: `~/.config/claudecast/config.toml`, every key is in
`config.example.toml`; `/claudecast:settings` changes voices and speeds with previews. Words the
voice gets wrong go under `[pronounce]`. While muted, no summaries are generated for the voice.

## What works where

| | macOS | Linux |
|---|---|---|
| Speech, queue, buttons, per-tab voice | yes | yes |
| Tab stays current while the terminal app is in front | yes | no, focus only |
| Spotify and Music duck while it speaks | yes | not yet |
| AirPods and play/pause key control speech | yes | not yet |
| Holding lines while you are away, one recap | yes | not yet |

Claude desktop and the VS Code Claude panel have no terminal, so no claudecast-pty: there a
session is the one you look at once you use it (a prompt, a button, opening it), until you
switch to another app; switching back to that app makes it the one you look at again. On
Linux, until another session is used. To add what is missing, see
[AGENTS.md](AGENTS.md).

## Working on claudecast

Run `mise install` once after cloning: it installs gitleaks and turns on the pre-commit secret
scan. `mise run test` runs every test, as CI does; [AGENTS.md](AGENTS.md) has the rules.

## License

[MIT](LICENSE)
