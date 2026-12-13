import sys
import time

from ttsd import platform, watch
from ttsd.platform.null import Null
from ttsd.scheduler import Line, Scheduler


def test_an_os_without_a_platform_gets_null(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert isinstance(platform.current(), Null)


def test_null_degrades_to_nothing():
    host = Null()
    music = host.music(["Spotify"], 0.3)
    for call in (music.duck, music.restore, music.hold, music.release):
        call()
    assert host.front_app() == ""
    assert host.idle_seconds() is None
    assert host.screen_locked() is None
    assert host.media_keys(lambda: None, []) is None


def test_unknown_idle_time_never_holds_lines(monkeypatch):
    monkeypatch.setattr(watch, "IDLE_POLL_SECONDS", 0.01)
    s = Scheduler()
    watch.idle(Null(), s, away_after=0)
    time.sleep(0.05)
    assert not s.away
    s.add(Line("a", "repo", "Still spoken.", priority="low"))
    assert s.busy()


class _Locked(Null):
    def idle_seconds(self) -> float | None:
        return 1.0

    def screen_locked(self) -> bool | None:
        return True


def test_a_locked_screen_is_away_before_the_idle_time(monkeypatch):
    monkeypatch.setattr(watch, "IDLE_POLL_SECONDS", 0.01)
    s = Scheduler()
    watch.idle(_Locked(), s, away_after=1800)
    time.sleep(0.05)
    assert s.away


def test_blurred_tab_ends_when_its_app_leaves_the_front(monkeypatch):
    monkeypatch.setattr(watch, "FRONT_POLL_SECONDS", 0.01)

    class Front(Null):
        app = "dev.zed.Zed"

        def front_app(self) -> str:
            return self.app

    host = Front()
    s = Scheduler()
    s.focus("a")
    s.blur("a", keep=True)
    watch.front(host, s, ["dev.zed.Zed"])
    time.sleep(0.05)
    assert s.current_tab == "a"
    host.app = "com.apple.Safari"
    time.sleep(0.05)
    assert s.current_tab is None


def test_held_tab_stays_current_while_the_app_it_was_used_in_is_in_front(monkeypatch):
    monkeypatch.setattr(watch, "FRONT_POLL_SECONDS", 0.01)

    class Front(Null):
        app = "com.anthropic.claudefordesktop"

        def front_app(self) -> str:
            return self.app

    host = Front()
    s = Scheduler()
    s.focus("app:s1")
    s.blur("app:s1", keep=True, app=host.app)
    watch.front(host, s, ["dev.zed.Zed"])
    time.sleep(0.05)
    assert s.current_tab == "app:s1"
    host.app = "com.apple.Safari"
    time.sleep(0.05)
    assert s.current_tab is None
    assert s.held_app is None


def test_a_left_app_session_is_current_again_when_its_app_returns(monkeypatch):
    monkeypatch.setattr(watch, "FRONT_POLL_SECONDS", 0.01)

    class Front(Null):
        app = "com.anthropic.claudefordesktop"

        def front_app(self) -> str:
            return self.app

    host = Front()
    s = Scheduler()
    s.focus("app:s1")
    s.blur("app:s1", keep=True, app=host.app)
    watch.front(host, s, [])
    host.app = "com.google.Chrome"
    time.sleep(0.05)
    assert s.current_tab is None
    host.app = "com.anthropic.claudefordesktop"
    time.sleep(0.05)
    assert s.current_tab == "app:s1"
    host.app = "com.google.Chrome"
    time.sleep(0.05)
    assert s.current_tab is None


def test_only_this_users_lock_screen_counts():
    from ttsd.platform.macos.idle import locked_for

    other_locked = [{"kCGSSessionUserIDKey": 502, "CGSSessionScreenIsLocked": True}, {"kCGSSessionUserIDKey": 501}]
    assert locked_for(other_locked, 501) is False
    assert locked_for([{"kCGSSessionUserIDKey": 501, "CGSSessionScreenIsLocked": True}], 501) is True
    assert locked_for([], 501) is None
