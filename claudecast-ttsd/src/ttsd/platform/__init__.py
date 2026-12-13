"""What ttsd needs from the operating system, so each OS can bring its own implementation.

Every method may do nothing: a missing feature makes ttsd less polite, never broken. See
AGENTS.md before changing a signature here; every platform implements it.
"""

import sys
from collections.abc import Callable
from typing import Protocol


class Music(Protocol):
    """The music apps listed in duck_apps. All four run on the caller's thread or their own."""

    def duck(self) -> None:
        """Lowers apps that are playing to the duck level while speech plays."""

    def restore(self) -> None:
        """Puts back the volume duck lowered."""

    def hold(self) -> None:
        """Pauses apps that are playing, because the user paused speech."""

    def release(self) -> None:
        """Plays what hold paused."""


class Platform(Protocol):
    def front_app(self) -> str:
        """Id of the app in front, matched against focus_apps; "" when unknown."""

    def idle_seconds(self) -> float | None:
        """Seconds since the last keyboard or mouse input; None when unknown, never away."""

    def screen_locked(self) -> bool | None:
        """True while the screen is locked; None when unknown, which leaves only the idle time."""

    def music(self, apps: list[str], level: float) -> Music: ...

    def media_keys(self, toggle: Callable[[], None], apps: list[str]) -> Callable[[str], None] | None:
        """Routes play/pause keys to toggle while ttsd speaks. Returns the callback ttsd tells
        "playing", "paused" or "stopped"; None when the OS has no media keys to claim."""

    def run(self) -> None:
        """Blocks the main thread; macOS needs it for its run loop."""


def current() -> Platform:
    if sys.platform == "darwin":
        from .macos import MacOS

        return MacOS()
    from .null import Null

    return Null()
