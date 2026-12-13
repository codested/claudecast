import json
import socket
import threading
import urllib.error
import urllib.request

import pytest

from ttsd.platform.null import Null
from ttsd.scheduler import Scheduler
from ttsd.config import Config
from ttsd.server import make_server
from ttsd.settings import Settings


class Engine:
    def __init__(self):
        self.paused = threading.Event()
        self.interrupts = 0

    def interrupt(self):
        self.interrupts += 1

    def pause(self):
        self.paused.set()

    def resume(self):
        self.paused.clear()

    def toggle(self):
        self.resume() if self.paused.is_set() else self.pause()


@pytest.fixture
def daemon():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    scheduler, engine = Scheduler(), Engine()
    files: list = [Config()]

    def load() -> Config:
        if isinstance(files[-1], Exception):
            raise files[-1]
        return files[-1]

    settings = Settings(Config(), scheduler, ["sohee", "eric", "serena"], load)
    server = make_server("127.0.0.1", port, scheduler, engine, Null(), [], settings)
    scheduler.files = files
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}"

    def call(path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url + path, data=data, headers={"Content-Type": "application/json"} | (headers or {}))
        with urllib.request.urlopen(request, timeout=2) as response:
            return json.load(response)

    yield call, scheduler, engine
    server.shutdown()
    server.server_close()


def status_of(call, *args, **kwargs) -> int:
    try:
        call(*args, **kwargs)
    except urllib.error.HTTPError as error:
        return error.code
    return 200


def test_mute_is_global_and_reported_to_every_tab(daemon):
    call, scheduler, engine = daemon
    assert call("/player?tab=a")["muted"] is False
    call("/mute", {})
    assert call("/player?tab=a")["muted"] is True
    assert call("/player?tab=b")["muted"] is True
    assert engine.interrupts == 1
    call("/say", {"tab": "a", "text": "Dropped while muted."})
    assert not scheduler.busy()
    call("/unmute", {})
    assert call("/player?tab=a")["muted"] is False


def test_a_bound_session_speaks_for_its_tab(daemon):
    call, scheduler, _ = daemon
    call("/bind", {"session": "s1", "tab": "a"})
    assert call("/tab?session=s1") == {"tab": "a"}
    call("/say", {"session": "s1", "text": "Hello."})
    assert call("/player?tab=a")["speaking"] is True


def test_blur_without_a_front_app_ends_focus_at_once(daemon):
    call, scheduler, _ = daemon
    call("/focus", {"tab": "a"})
    call("/blur", {"tab": "a"})
    assert scheduler.current_tab is None


def test_hold_without_a_front_app_keeps_focus_until_another_tab_takes_it(daemon):
    call, scheduler, _ = daemon
    call("/focus", {"tab": "app:s1", "hold": True})
    assert scheduler.current_tab == "app:s1"
    assert scheduler.blurred is None
    call("/focus", {"tab": "app:s2", "hold": True})
    assert scheduler.current_tab == "app:s2"


def test_hold_keeps_focus_while_the_app_used_is_in_front():
    class Front(Null):
        def front_app(self) -> str:
            return "com.anthropic.claudefordesktop"

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    scheduler = Scheduler()
    server = make_server("127.0.0.1", port, scheduler, Engine(), Front(), [])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/focus",
            data=json.dumps({"tab": "app:s1", "hold": True}).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(request, timeout=2).close()
        assert scheduler.current_tab == "app:s1"
        assert scheduler.blurred == "app:s1"
        assert scheduler.held_app == "com.anthropic.claudefordesktop"
    finally:
        server.shutdown()
        server.server_close()


def test_player_reports_the_daemon_version(daemon):
    call, _, _ = daemon
    assert call("/player?tab=a")["version"] == call("/status")["version"]


def test_empty_text_is_refused(daemon):
    call, _, _ = daemon
    assert call("/say", {"tab": "a", "text": "  "})["ok"] is False


def test_a_port_in_use_fails_at_start():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        with pytest.raises(OSError):
            make_server("127.0.0.1", taken.getsockname()[1], Scheduler(), Engine(), Null(), [])


def test_only_listed_routes_answer(daemon):
    call, _, _ = daemon
    assert status_of(call, "/reply", {}) == 404
    assert status_of(call, "/_init__", {}) == 404
    assert call("/mute?from=test", {}) == {"ok": True}


def test_bad_bodies_get_400(daemon):
    call, _, _ = daemon
    assert status_of(call, "/focus", {}) == 400
    assert status_of(call, "/bind", {"session": "s1"}) == 400
    assert status_of(call, "/say", ["not", "an", "object"]) == 400


def test_browsers_are_turned_away(daemon):
    call, _, _ = daemon
    # A page can send text/plain without a CORS preflight; it must not reach a route.
    assert status_of(call, "/say", {"text": "hi"}, {"Content-Type": "text/plain"}) == 415
    # DNS rebinding: the page's own name arrives as Host.
    assert status_of(call, "/status", None, {"Host": "evil.example:7789"}) == 403


def test_preview_plays_next_in_the_asked_voice(daemon):
    call, scheduler, engine = daemon
    call("/say", {"tab": "a", "text": "Queued first."})
    assert call("/preview", {"speaker": "Serena", "speed": 1.2}) == {"ok": True}
    u = scheduler.next(timeout=0)
    assert (u.speaker, u.speed, u.tab) == ("serena", 1.2, "preview")
    assert engine.interrupts == 1


def test_preview_refuses_an_unknown_speaker_and_a_muted_daemon(daemon):
    call, scheduler, _ = daemon
    assert "unknown speaker" in call("/preview", {"speaker": "nobody"})["error"]
    call("/mute", {})
    assert "muted" in call("/preview", {"speaker": "eric"})["error"]


def test_reload_applies_live_keys_and_names_the_rest(daemon):
    call, scheduler, _ = daemon
    scheduler.files.append(Config(speaker_current="serena", speed=1.6, background=False, port=9999))
    reply = call("/reload", {})
    assert reply["ok"] is True
    assert set(reply["changed"]) == {"speaker_current", "speed", "background"}
    assert reply["needs_restart"] == ["port"]
    assert scheduler.background is False


def test_reload_rejects_an_unknown_speaker_and_keeps_the_old_one(daemon):
    call, scheduler, _ = daemon
    scheduler.files.append(Config(speaker_background="nobody", speed_background=9.0))
    reply = call("/reload", {})
    assert reply["ok"] is False
    assert set(reply["rejected"]) == {"speaker_background", "speed_background"}
    assert reply["current"]["speaker_background"] == "eric"


def test_reload_rejects_wrong_types_and_reports_a_broken_file(daemon):
    call, scheduler, _ = daemon
    scheduler.files.append(Config(speed="1.2", gain="loud", background="false", speaker_current="Serena"))
    reply = call("/reload", {})
    assert set(reply["rejected"]) == {"speed", "gain", "background"}
    assert reply["current"]["speaker_current"] == "serena"
    assert scheduler.background is True
    scheduler.files.append(ValueError("Expected '=' after a key (at line 3)"))
    reply = call("/reload", {})
    assert reply["ok"] is False and "line 3" in reply["error"]


def test_voices_marks_foreground_and_background():
    from ttsd.ctl import voices_text

    text = voices_text({"speakers": ["sohee", "eric", "serena"], "speaker_current": "sohee", "speaker_background": "eric"})
    assert text.splitlines()[:3] == ["*  sohee", " + eric", "   serena"]


def test_previews_play_before_session_lines_and_queue_in_order(daemon):
    call, scheduler, engine = daemon
    call("/say", {"tab": "a", "text": "Queued first.", "priority": "urgent"})
    call("/preview", {"speaker": "serena"})
    call("/preview", {"speaker": "eric", "queue": True})
    assert engine.interrupts == 1
    first, second = scheduler.next(timeout=0), scheduler.next(timeout=0)
    assert [(u.tab, u.speaker) for u in (first, second)] == [("preview", "serena"), ("preview", "eric")]
    call("/preview", {"speaker": "sohee"})
    call("/preview", {"speaker": "eric"})
    assert [l.speaker for l in scheduler.pending if l.tab == "preview"] == ["eric"]
