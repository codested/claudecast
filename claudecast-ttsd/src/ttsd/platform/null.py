import threading
from collections.abc import Callable


class _Silent:
    def duck(self) -> None:
        pass

    def restore(self) -> None:
        pass

    def hold(self) -> None:
        pass

    def release(self) -> None:
        pass


class Null:
    """For an OS nobody has written a platform for yet: speech works, the extras do not."""

    def front_app(self) -> str:
        return ""

    def idle_seconds(self) -> float | None:
        return None

    def screen_locked(self) -> bool | None:
        return None

    def music(self, apps: list[str], level: float) -> _Silent:
        return _Silent()

    def media_keys(self, toggle: Callable[[], None], apps: list[str]) -> None:
        return None

    def run(self) -> None:
        threading.Event().wait()
