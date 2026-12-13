import logging
import threading
import time
from collections.abc import Callable

from .platform import Platform
from .scheduler import Scheduler

log = logging.getLogger("ttsd")

FRONT_POLL_SECONDS = 1
IDLE_POLL_SECONDS = 5


def in_front(app: str, held_app: str | None, focus_apps: list[str]) -> bool:
    return app in focus_apps or (bool(app) and app == held_app)


def front(platform: Platform, scheduler: Scheduler, focus_apps: list[str], interrupt: Callable[[], None] = lambda: None) -> None:
    """Ends a blurred tab's focus once its app is no longer in front, and gives a held tab its
    focus back when the app it was used in returns to the front."""

    def loop() -> None:
        while True:
            time.sleep(FRONT_POLL_SECONDS)
            tab, app, left = scheduler.blurred, scheduler.held_app, scheduler.left
            if tab is None and left is None:
                continue
            now = platform.front_app()
            if tab is not None and not in_front(now, app, focus_apps):
                log.info("left %s", tab)
                scheduler.leave(tab, app)
            elif tab is None and left is not None and now == left[1]:
                log.info("back to %s", left[0])
                if scheduler.back(*left):
                    interrupt()

    threading.Thread(target=loop, name="front", daemon=True).start()


def idle(platform: Platform, scheduler: Scheduler, away_after: float) -> None:
    def loop() -> None:
        while True:
            # Reading or waiting for a reply leaves mouse and keyboard alone for minutes, so a locked
            # screen is the sign of being gone; the idle time only catches a screen left unlocked.
            seconds = platform.idle_seconds()
            away = platform.screen_locked() is True or (seconds is not None and seconds >= away_after)
            if away != scheduler.away:
                log.info("away" if away else "back")
                scheduler.set_away(away)
            time.sleep(IDLE_POLL_SECONDS)

    threading.Thread(target=loop, name="idle", daemon=True).start()
