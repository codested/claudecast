#!/usr/bin/env bash
# Installs ttsd as a login service, builds claudecast-pty and links claudecast and claudecast-pty into
# ~/.local/bin. Safe to run again: it updates in place and keeps an existing config.
# VOICE=kokoro forces the CPU voice on Apple Silicon too; VOICE=ming picks Ming 3.0 there.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin"
# Fixed, not CLAUDECAST_CONFIG: the service reads the default path.
CONFIG="$HOME/.config/claudecast/config.toml"
KOKORO_DIR="$HOME/.local/share/claudecast/kokoro"
KOKORO_URL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
QWEN_MODEL="mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16"
MING_MODEL="mlx-community/Ming-3.0-tts-0.5B-8bit"
OS="$(uname -s)"

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
fail() { printf 'install.sh: %s\n' "$*" >&2; exit 1; }

case "$OS" in
  Darwin) hint="brew install" ;;
  Linux) hint="your package manager, e.g. sudo apt install" ;;
  *) fail "$OS is not supported yet; see AGENTS.md to add it" ;;
esac
command -v git >/dev/null || fail "git is missing; install it with $hint git"
command -v uv >/dev/null || fail "uv is missing; install it with: curl -LsSf https://astral.sh/uv/install.sh | sh"
command -v go >/dev/null || fail "Go is missing; install it with $hint go (Debian/Ubuntu: golang-go)"
if [ "$OS" = Linux ] && ! ldconfig -p 2>/dev/null | grep -q libportaudio; then
  fail "PortAudio is missing; install it with $hint libportaudio2"
fi

if [ -z "${VOICE:-}" ]; then
  if [ "$OS" = Darwin ] && [ "$(uname -m)" = arm64 ]; then VOICE=qwen3-mlx; else VOICE=kokoro; fi
fi

say "Installing ttsd with the $VOICE voice"
if [ "$VOICE" = kokoro ]; then
  uv sync --project "$DIR/claudecast-ttsd" --frozen --extra kokoro
  mkdir -p "$KOKORO_DIR"
  for file in kokoro-v1.0.onnx voices-v1.0.bin; do
    # Through a .part file, so a broken download is fetched again on the next run.
    if [ ! -f "$KOKORO_DIR/$file" ]; then
      curl -fL --progress-bar -o "$KOKORO_DIR/$file.part" "$KOKORO_URL/$file"
      mv "$KOKORO_DIR/$file.part" "$KOKORO_DIR/$file"
    fi
  done
else
  uv sync --project "$DIR/claudecast-ttsd" --frozen
  if [ "$VOICE" = ming ]; then
    say "Downloading $MING_MODEL (about 1.5 GB, once)"
    uv run --project "$DIR/claudecast-ttsd" hf download "$MING_MODEL" >/dev/null
  else
    say "Downloading $QWEN_MODEL (about 4.4 GB, once)"
    uv run --project "$DIR/claudecast-ttsd" hf download "$QWEN_MODEL" >/dev/null
  fi
fi

say "Building claudecast-pty"
(cd "$DIR/claudecast-pty" && go build -o bin/claudecast-pty .)
mkdir -p "$BIN"
ln -sf "$DIR/claudecast-pty/bin/claudecast-pty" "$BIN/claudecast-pty"
ln -sf "$DIR/claudecast-ttsd/.venv/bin/claudecast" "$BIN/claudecast"

# Configs from before the claudecast names lived in ~/.config/ttsd.
if [ ! -f "$CONFIG" ] && [ -f "$HOME/.config/ttsd/config.toml" ]; then
  mkdir -p "$(dirname "$CONFIG")"
  mv "$HOME/.config/ttsd/config.toml" "$CONFIG"
  rmdir "$HOME/.config/ttsd" 2>/dev/null || true
fi
if [ ! -f "$CONFIG" ]; then
  say "Writing $CONFIG"
  mkdir -p "$(dirname "$CONFIG")"
  {
    echo "# Defaults are in config.example.toml; keep only what you change here."
    echo "voice = \"$VOICE\""
    if [ "$VOICE" = kokoro ]; then
      echo 'speaker_current = "af_heart"'
      echo 'speaker_background = "am_michael"'
      echo 'speed = 1.2'
      echo 'speed_background = 1.3'
      echo 'gain = 1.0'
    elif [ "$VOICE" = ming ]; then
      echo 'speaker_current = "us_emma"'
      echo 'speaker_background = "uk_george"'
      echo 'speed = 1.0'
      echo 'speed_background = 1.0'
    fi
    # macOS terminals pass their bundle id to the shells they start. App panels (Claude desktop,
    # an IDE's Claude panel) need no entry: a session there holds focus while its app is in front.
    if [ -n "${__CFBundleIdentifier:-}" ] && [ "$__CFBundleIdentifier" != com.anthropic.claudefordesktop ]; then
      echo "focus_apps = [\"$__CFBundleIdentifier\"]"
    fi
  } > "$CONFIG"
fi

say "Starting ttsd as a login service"
if [ "$OS" = Darwin ]; then
  label=dev.codested.claudecast-ttsd
  # Older installs registered the service under this label; two services would fight over the port.
  legacy=com.golfnext.claudecast-ttsd
  launchctl bootout "gui/$(id -u)/$legacy" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/$legacy.plist"
  plist="$HOME/Library/LaunchAgents/$label.plist"
  mkdir -p "$(dirname "$plist")"
  sed -e "s|__TTS_DIR__|$DIR|g" -e "s|__HOME__|$HOME|g" "$DIR/launchd/$label.plist" > "$plist"
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  # bootout returns before the old service is gone; bootstrap meanwhile fails with error 5.
  for _ in $(seq 20); do
    launchctl print "gui/$(id -u)/$label" >/dev/null 2>&1 || break
    sleep 0.5
  done
  for attempt in 1 2 3; do
    launchctl bootstrap "gui/$(id -u)" "$plist" && break
    [ "$attempt" = 3 ] && fail "launchctl could not start ttsd; try: launchctl bootstrap gui/$(id -u) $plist"
    sleep 2
  done
  log="$HOME/Library/Logs/claudecast-ttsd.log"
else
  unit="$HOME/.config/systemd/user/claudecast-ttsd.service"
  mkdir -p "$(dirname "$unit")"
  sed -e "s|__TTS_DIR__|$DIR|g" "$DIR/systemd/claudecast-ttsd.service" > "$unit"
  systemctl --user daemon-reload
  systemctl --user enable --now claudecast-ttsd.service
  systemctl --user restart claudecast-ttsd.service
  log="journalctl --user -u claudecast-ttsd -f"
fi

say "Waiting for ttsd to load its voice"
for _ in $(seq 120); do
  # claudecast reads the port from the config, which may not be the default.
  if "$BIN/claudecast" status >/dev/null 2>&1; then
    say "ttsd is running. Log: $log"
    case ":$PATH:" in *":$BIN:"*) ;; *) echo "Add $BIN to your PATH." ;; esac
    echo "In a terminal, start Claude Code through claudecast-pty, e.g. alias claude='claudecast-pty claude' in your shell rc."
    echo "Claude desktop and IDE panels need nothing more."
    exit 0
  fi
  sleep 2
done
fail "ttsd did not answer within 4 minutes; check: $log"
