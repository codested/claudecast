---
name: settings
description: List, preview and change claudecast's voices and voice settings - which voices (speakers) exist, the voice of the session you look at (foreground) and of the others (background), their speed, volume, the chime, and whether background sessions speak at all. Use for /claudecast:settings and for any question or request about claudecast's voices or speakers, also inside the claudecast repository, where "voices" otherwise reads as the voice engines in the code, e.g. "what voices can I use", "which voices are there", "list the voices", "change the voice", "make it faster", "turn off the background voice", "preview voices".
---

# claudecast settings

The gear in the voice bar opens a menu for the same live keys; mention it once when the user
wants to try several voices or speeds by hand.

Settings live in `~/.config/claudecast/config.toml`; defaults and every key are in
`~/.local/share/claudecast/src/config.example.toml`. ttsd applies these without a restart:

| Key | What |
|---|---|
| `speaker_current` | Foreground voice: the session you look at |
| `speaker_background` | Background voice: every other session |
| `speed`, `speed_background` | Playback speed, 0.5 to 3.0 (1.0 is the model's own) |
| `background` | `false`: only the session you look at speaks (urgent lines still do) |
| `gain` | Volume multiplier |
| `chime`, `session_pause` | The chime and pause when another session starts speaking |

Anything else (`voice`, `model`, `port`, `focus_apps`, `duck_apps`, moods) needs
`mise run daemon:restart` in `~/.local/share/claudecast/src`.

## Steps

1. **Ask what to do first**, unless the request already says: AskUserQuestion "What do you want
   to change?" with the options
   - **Voice:** which speaker talks (foreground, background or both)
   - **Background voice on/off:** whether sessions you are not looking at speak
   - **Speed:** how fast the voice talks
   The user can name something else (volume, the chime) under Other. A plain question such as
   "what voices can I use" is the Voice path without the change at its end, unless they want one.
   Then follow that path only.

2. **Voice.**
   - `claudecast voices` lists the speakers this voice model has, the foreground (`*`) and
     background (`+`) ones marked. The names come from the running model, never from the repo:
     do not look them up in code.
   - Offer them as runnable previews. Claude desktop puts a run button on each shell code block,
     so write every preview as its own fenced `bash` block, one command per block, the current
     foreground and background voices named in a line above their block:

     ```bash
     claudecast preview --all
     ```

     ```bash
     claudecast preview serena
     ```

     and so on for each speaker. `--all` plays every voice in turn, each saying its name. A
     preview plays before anything else, cuts off what is speaking and changes nothing; it
     refuses while muted (say so and offer `claudecast unmute`). With qwen3-mlx, `eric` and
     `dylan` speak with a Sichuan and a Beijing accent; say so beside them. In a terminal session,
     where blocks have no run button, offer to run the previews yourself instead.
   - Ask with AskUserQuestion whether the new voice is for the foreground, the background or
     both, then which speaker (up to four options, the current one marked; the user can name
     another). Set `speaker_current`, `speaker_background` or both.

3. **Background voice on/off.** Say what it does now (`claudecast status`, `settings.background`)
   and what the other setting means: on, sessions you are not looking at speak a short line in
   the background voice; off, only the session you look at speaks, plus urgent lines, and the
   others wait until you open them. Confirm with AskUserQuestion, then set `background`.

4. **Speed.** Read `speed` and `speed_background` from `claudecast status`. Ask with
   AskUserQuestion which voice (foreground, background, both) and how fast (e.g. a little
   faster, much faster, slower; the range is 0.5 to 3.0, 1.0 the model's own). Offer a preview
   at the new speed as a runnable block before writing it:

   ```bash
   claudecast preview sohee --speed 1.6
   ```

5. **Write the change** into `~/.config/claudecast/config.toml` with Edit: change the key, or
   add it when the file does not set it. Keep every other line.

6. **Apply:** `claudecast reload`. Its answer lists `changed`, `rejected` (with the reason; fix
   the file and reload again) and `needs_restart` (keys only a restart applies; offer
   `mise run daemon:restart`). Confirm in one line what changed.

Without the `claudecast` CLI on PATH, the same calls are
`curl -s -X POST -H 'Content-Type: application/json' -d '{"speaker":"serena"}' http://127.0.0.1:7789/preview`
and `... -d '{}' http://127.0.0.1:7789/reload`.
