import logging
import subprocess
import threading

log = logging.getLogger("ttsd")

# Both Spotify and Music expose "sound volume" (0-100) and "player state" to AppleScript.
_DUCK = """
if application "{app}" is running then
  tell application "{app}"
    if player state is playing then
      set v to sound volume
      set sound volume to (v * {level}) as integer
      return v
    end if
  end tell
end if
return -1
"""
_PAUSE = """
if application "{app}" is running then
  tell application "{app}"
    if player state is playing then
      pause
      return "paused"
    end if
  end tell
end if
return ""
"""
_PLAY = 'if application "{app}" is running then tell application "{app}" to play'
_RESTORE = 'if application "{app}" is running then tell application "{app}" to set sound volume to {volume}'


def _osascript(script: str) -> str:
    try:
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as error:
        log.warning("osascript: %s", error)
        return ""
    if result.returncode != 0:
        log.warning("osascript: %s", result.stderr.strip())
    return result.stdout.strip()


class Ducker:
    """Lowers music apps while speech plays and puts their volume back afterwards."""

    def __init__(self, apps: list[str], level: float):
        self.apps = apps
        self.level = level
        self.saved: dict[str, int] = {}
        self.held: list[str] = []
        self.lock = threading.Lock()

    def duck(self) -> None:
        threading.Thread(target=self._duck, daemon=True).start()

    def restore(self) -> None:
        threading.Thread(target=self._restore, daemon=True).start()

    def _duck(self) -> None:
        with self.lock:
            for app in self.apps:
                if app in self.saved:
                    continue
                out = _osascript(_DUCK.format(app=app, level=self.level))
                if out.lstrip("-").isdigit() and int(out) >= 0:
                    self.saved[app] = int(out)

    def hold(self) -> None:
        """Pauses the music apps that are playing, so a paused line pauses the music too."""
        with self.lock:
            self.held = [app for app in self.apps if _osascript(_PAUSE.format(app=app)) == "paused"]

    def release(self) -> None:
        """Plays what hold paused; runs before the next duck, which only lowers a playing app."""
        with self.lock:
            for app in self.held:
                _osascript(_PLAY.format(app=app))
            self.held = []

    def _restore(self) -> None:
        with self.lock:
            for app, volume in self.saved.items():
                _osascript(_RESTORE.format(app=app, volume=volume))
            self.saved.clear()
