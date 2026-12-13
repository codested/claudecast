#!/usr/bin/env bash
# The plugin and the daemon ship as one release: their three version strings must match, and a
# change to either needs a new one, or `claude plugin update` keeps users on the old copy.
# Dependency bumps alone do not count: install.sh syncs them, and the HTTP API stays the same.
#   scripts/versions.sh check [base-ref]   fail on a mismatch, or on changes without a bump
#   scripts/versions.sh bump <version>     set all three
set -euo pipefail
cd "$(dirname "$0")/.."

PLUGIN=claudecast-mod/.claude-plugin/plugin.json
DAEMON=claudecast-ttsd/pyproject.toml
MOD=claudecast-mod/hooks/register.tsx

plugin_version() { sed -n 's/^  "version": "\(.*\)",$/\1/p' "$PLUGIN"; }
daemon_version() { sed -n 's/^version = "\(.*\)"$/\1/p' "$DAEMON"; }
mod_version() { sed -n "s/^export const VERSION = '\(.*\)'$/\1/p" "$MOD"; }

case "${1:-}" in
  bump)
    new="${2:?usage: scripts/versions.sh bump <version>}"
    sed -i.bak "s/^  \"version\": \".*\",$/  \"version\": \"$new\",/" "$PLUGIN"
    sed -i.bak "s/^version = \".*\"$/version = \"$new\"/" "$DAEMON"
    sed -i.bak "s/^export const VERSION = '.*'$/export const VERSION = '$new'/" "$MOD"
    rm -f "$PLUGIN.bak" "$DAEMON.bak" "$MOD.bak"
    (cd claudecast-ttsd && uv lock -q)
    echo "all three at $new"
    ;;
  check)
    p="$(plugin_version)" d="$(daemon_version)" m="$(mod_version)"
    if [ -z "$p" ] || [ "$p" != "$d" ] || [ "$p" != "$m" ]; then
      echo "versions differ: $PLUGIN=$p $DAEMON=$d $MOD=$m; run: mise run bump <version>" >&2
      exit 1
    fi
    base="${2:-}"
    if [ -n "$base" ] && ! git diff --quiet "$base"...HEAD -- claudecast-mod claudecast-ttsd/src; then
      # A base without the plugin has no version to compare with.
      old="$( (git show "$base:$PLUGIN" 2>/dev/null || true) | sed -n 's/^  "version": "\(.*\)",$/\1/p')"
      if [ "$old" = "$p" ]; then
        echo "claudecast-mod or ttsd changed but the version is still $p; run: mise run bump <version>" >&2
        exit 1
      fi
    fi
    echo "version $p"
    ;;
  *) echo "usage: scripts/versions.sh check [base-ref] | bump <version>" >&2; exit 2 ;;
esac
