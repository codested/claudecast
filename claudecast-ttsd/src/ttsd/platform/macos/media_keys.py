import logging
import subprocess
from collections.abc import Callable

log = logging.getLogger("ttsd")

# MPNowPlayingPlaybackState and MPRemoteCommandHandlerStatus values.
_STATES = {"playing": 1, "paused": 2, "stopped": 3}
_SUCCESS = 0


class NowPlaying:
    """Claims the media keys and AirPods presses while ttsd speaks or is paused.

    AirPods send play or pause by what macOS last believed, which lags behind ttsd, so every
    press toggles. Once ttsd has spoken, macOS keeps sending it presses even when it is quiet;
    those go on to the music apps.
    """

    def __init__(self, toggle: Callable[[], None], music_apps: list[str]):
        from MediaPlayer import MPNowPlayingInfoCenter, MPRemoteCommandCenter

        self.info = MPNowPlayingInfoCenter.defaultCenter()
        self.toggle = toggle
        self.music_apps = music_apps
        center = MPRemoteCommandCenter.sharedCommandCenter()
        for command in (center.togglePlayPauseCommand(), center.pauseCommand(), center.playCommand()):
            command.addTargetWithHandler_(self._handle)
        self.state = ""
        self.set("stopped")

    def _handle(self, event) -> int:
        log.info("media key %s while %s", event.command().description().split("type=")[-1].split(" ")[0], self.state)
        if self.state == "stopped":
            self._forward()
        else:
            self.toggle()
        return _SUCCESS

    def _forward(self) -> None:
        """Play/pause the first music app that is running."""
        script = "\n".join(
            f'if application "{app}" is running then\n  tell application "{app}" to playpause\n  return\nend if'
            for app in self.music_apps
        )
        subprocess.Popen(["osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def set(self, state: str) -> None:
        if state == self.state:
            return
        self.state = state
        rate = 1.0 if state == "playing" else 0.0
        self.info.setNowPlayingInfo_({"title": "Claude", "MPNowPlayingInfoPropertyPlaybackRate": rate})
        self.info.setPlaybackState_(_STATES[state])


def run_main_loop() -> None:
    """MediaPlayer calls its handlers on the main run loop, so the main thread runs it."""
    from Foundation import NSRunLoop

    NSRunLoop.mainRunLoop().run()
