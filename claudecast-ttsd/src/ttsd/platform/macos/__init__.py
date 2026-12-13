import logging
from collections.abc import Callable

from . import front, idle, media_keys
from .music import Ducker

log = logging.getLogger("ttsd")


class MacOS:
    def front_app(self) -> str:
        return front.app()

    def idle_seconds(self) -> float | None:
        return idle.idle_seconds()

    def screen_locked(self) -> bool | None:
        return idle.screen_locked()

    def music(self, apps: list[str], level: float) -> Ducker:
        return Ducker(apps, level)

    def media_keys(self, toggle: Callable[[], None], apps: list[str]) -> Callable[[str], None] | None:
        try:
            return media_keys.NowPlaying(toggle, apps).set
        except Exception:
            log.exception("media keys unavailable")
            return None

    def run(self) -> None:
        media_keys.run_main_loop()
