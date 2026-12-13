---
name: setup
description: Install or update the claudecast speech daemon (ttsd) and claudecast-pty on this machine, so Claude Code sessions speak, in a terminal or in Claude desktop. Use for /claudecast:setup, "set up the voice", "install claudecast", "the voice daemon is not running", or when the voice row or a session-start notice says the voice daemon is missing, stopped or out of date.
---

# Set up claudecast

The voice mod speaks through a local daemon, ttsd, on `127.0.0.1:7789`. Sessions speak in a
terminal started through `claudecast-pty`, and in app panels (Claude desktop, the Claude panel in
VS Code) with nothing more. This skill installs what is needed from the codested/claudecast repo.

0. **Where does this session run?** Read `echo "$CLAUDE_CODE_ENTRYPOINT|$__CFBundleIdentifier|$TERM_PROGRAM"`
   and decide in this order (an IDE launched from a terminal passes `TERM_PROGRAM` on to its panel):
   - An entrypoint naming desktop, or bundle id `com.anthropic.claudefordesktop`: **Claude desktop**.
   - An entrypoint naming an IDE (`vscode`, `jetbrains`), or a bundle id with no `TERM_PROGRAM`:
     **app panel**, handled like Claude desktop.
   - Anything else (`dev.zed.Zed`, `com.mitchellh.ghostty`, `com.googlecode.iterm2`,
     `com.apple.Terminal`, VS Code's integrated terminal with `TERM_PROGRAM=vscode`): **terminal**;
     note its bundle id. On Linux there is no bundle id: treat it as a terminal.
   Say in one line which one you found.
1. **Already running?** Run `curl -sf http://127.0.0.1:7789/status`.
   - No answer: the daemon is not installed or not running. Go on with step 2.
   - An answer: compare its `version` with this plugin's. When they differ, go on with step 2.
     When they match, ask whether to reinstall anyway; on no, skip to step 5. To update the
     plugin too: `claude plugin marketplace update claudecast && claude plugin update
     claudecast@claudecast`, then `/reload-plugins` (in Claude desktop: start a new session).
2. **Get the repo** into `~/.local/share/claudecast/src`. When it exists and `git -C
   ~/.local/share/claudecast/src remote get-url origin` contains `codested/claudecast`, run `git
   -C ~/.local/share/claudecast/src pull --ff-only`. When the origin is anything else (older
   installs came from a repo with unrelated history), delete the folder and clone it as below;
   settings live in `~/.config/claudecast`, not there. When it does not exist, `gh repo clone codested/claudecast
   ~/.local/share/claudecast/src`. Without gh: `git clone https://github.com/codested/claudecast.git
   ~/.local/share/claudecast/src`.
3. **Run `install.sh`** from that folder, with a 10-minute timeout. On Apple Silicon it
   downloads a 4.4 GB voice model once; tell the user before starting. Everywhere else it uses
   Kokoro, a 350 MB CPU voice without moods.
4. **When it stops on a missing tool**, it prints the install command. Commands without sudo
   (uv's installer, `brew install`), run after asking. For sudo ones, ask the user to type
   `! <command>` themselves, then run `install.sh` again.
5. **Per surface:**
   - **Terminal:** the terminal's bundle id must be in `focus_apps` in
     `~/.config/claudecast/config.toml` (a session stays the one you look at while that app is in
     front). Add it when missing, keeping the others, then `mise run daemon:restart` (or
     `launchctl kickstart -k gui/$(id -u)/dev.codested.claudecast-ttsd`). Check the user's shell rc
     for `claudecast-pty`; if missing, ask with AskUserQuestion before adding
     `alias claude='claudecast-pty claude'` to it.
   - **Claude desktop or an app panel:** nothing to add. The session is current while you use it
     and its app stays in front. If the user also works in a terminal, offer the terminal steps.
6. **Check:** `claudecast say "claudecast is ready" --mood pleased` must be heard. In a terminal,
   tell the user to open a new tab and start `claude` again; in Claude desktop, to start a new
   session. The voice row (a card in Claude desktop) appears above the prompt.

Voice, speed and the background voice: `/claudecast:settings`.
