import json
import logging
from importlib.metadata import version
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .engine import Engine
from .platform import Platform
from .scheduler import PREVIEW_TAB, PRIORITIES, Line, Scheduler
from .settings import Settings

log = logging.getLogger("ttsd")

# The mod compares it with its own and asks for /claudecast:setup when they differ.
VERSION = version("claudecast-ttsd")


# Each POST route and the body keys it cannot do without.
ROUTES = {
    "say": (),
    "bind": ("session", "tab"),
    "focus": ("tab",),
    "blur": ("tab",),
    "stop": (),
    "pause": (),
    "resume": (),
    "toggle": (),
    "mute": (),
    "unmute": (),
    "replay": (),
    "reload": (),
    "set": ("key",),
    "preview": ("speaker",),
}


PREVIEW_TEXT = "Hi, this is how I sound. Your session is ready, and I found one thing you should look at."


class BadRequest(Exception):
    pass


def make_server(
    host: str,
    port: int,
    scheduler: Scheduler,
    engine: Engine,
    platform: Platform,
    focus_apps: list[str],
    settings: Settings | None = None,
) -> ThreadingHTTPServer:
    """Binds the port on the caller's thread, so a port in use stops the daemon at start."""
    # Claude Code runs a session in a background process that never sees the terminal's
    # CLAUDECAST_TAB; the process that does binds the session id here, and the other looks it up.
    bindings: dict[str, str] = {}

    def tab_of(body: dict) -> str:
        return str(body.get("tab") or bindings.get(str(body.get("session", "")), ""))

    # Any web page can reach loopback. A foreign Host is DNS rebinding; requiring JSON makes a
    # browser send a CORS preflight, which this server never approves.
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def _trusted(self) -> bool:
            if self.headers.get("Host") not in allowed_hosts:
                self._reply(403, {"error": "forbidden host"})
                return False
            return True

        def do_GET(self) -> None:
            if not self._trusted():
                return
            url = urlparse(self.path)
            if url.path == "/status":
                extra = {"settings": settings.current()} if settings else {}
                self._reply(200, scheduler.snapshot() | {"paused": engine.paused.is_set(), "bindings": bindings, "version": VERSION} | extra)
            elif url.path == "/tab":
                session = parse_qs(url.query).get("session", [""])[0]
                self._reply(200, {"tab": bindings.get(session)})
            elif url.path == "/player":
                tab = parse_qs(url.query).get("tab", [""])[0]
                busy = scheduler.busy()
                self._reply(200, scheduler.tab_state(tab) | {"busy": busy, "paused": engine.paused.is_set(), "muted": scheduler.muted, "version": VERSION})
            else:
                self._reply(404, {"error": "not found"})

        def do_POST(self) -> None:
            if not self._trusted():
                return
            name = urlparse(self.path).path.strip("/")
            if name not in ROUTES:
                return self._reply(404, {"error": "not found"})
            if self.headers.get_content_type() != "application/json":
                return self._reply(415, {"error": "send Content-Type: application/json"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if not isinstance(body, dict):
                    raise BadRequest("body is not a JSON object")
                missing = [key for key in ROUTES[name] if not body.get(key)]
                if missing:
                    raise BadRequest(f"missing {', '.join(missing)}")
            except (ValueError, BadRequest) as error:
                return self._reply(400, {"error": str(error)})
            self._reply(200, getattr(self, "_" + name)(body) or {"ok": True})

        def _say(self, body: dict) -> dict:
            text = " ".join(str(body.get("text", "")).split())
            if not text:
                return {"ok": False, "error": "text is empty"}
            priority = body.get("priority", "normal")
            line = Line(
                tab=tab_of(body),
                label=str(body.get("label", "")),
                text=text,
                mood=str(body.get("mood", "direct")),
                priority=priority if priority in PRIORITIES else "normal",
                topic=str(body.get("topic", "")),
                essential=bool(body.get("essential", False)),
            )
            if scheduler.add(line):
                engine.interrupt()
            return {"ok": True}

        def _bind(self, body: dict) -> None:
            bindings[str(body["session"])] = str(body["tab"])

        def _focus(self, body: dict) -> None:
            tab = str(body["tab"])
            if scheduler.focus(tab):
                engine.interrupt()
            # A session in an app panel (Claude desktop, an IDE) reports no blur: it stays
            # current while the app it was just used in is in front, or until another tab focuses.
            if body.get("hold"):
                app = platform.front_app()
                if app:
                    scheduler.blur(tab, keep=True, app=app)

        def _blur(self, body: dict) -> None:
            scheduler.blur(str(body["tab"]), keep=platform.front_app() in focus_apps)

        def _stop(self, body: dict) -> None:
            if scheduler.stop(tab_of(body) or None):
                engine.interrupt()

        def _pause(self, body: dict) -> None:
            engine.pause()

        def _resume(self, body: dict) -> None:
            engine.resume()

        def _toggle(self, body: dict) -> None:
            engine.toggle()

        def _mute(self, body: dict) -> None:
            scheduler.set_muted(True)
            engine.interrupt()

        def _unmute(self, body: dict) -> None:
            scheduler.set_muted(False)

        def _replay(self, body: dict) -> dict:
            return {"ok": scheduler.replay(body.get("tab"))}

        def _preview(self, body: dict) -> dict:
            if settings is None:
                return {"ok": False, "error": "preview is not available"}
            speaker = str(body["speaker"]).lower()
            try:
                speed = float(body["speed"]) if body.get("speed") is not None else None
            except (TypeError, ValueError):
                return {"ok": False, "error": "speed is not a number"}
            problem = settings.check_speaker(speaker) or (settings.check_speed(speed) if speed is not None else None)
            if problem:
                return {"ok": False, "error": problem}
            if scheduler.muted:
                return {"ok": False, "error": "muted; unmute to hear the preview"}
            text = " ".join(str(body.get("text") or PREVIEW_TEXT).split())
            queue = bool(body.get("queue"))
            scheduler.preview(Line(PREVIEW_TAB, "", text, str(body.get("mood", "pleased")), speaker=speaker, speed=speed), queue=queue)
            if not queue:
                engine.interrupt()
            return {"ok": True}

        def _reload(self, body: dict) -> dict:
            if settings is None:
                return {"ok": False, "error": "reload is not available"}
            return settings.reload()

        def _set(self, body: dict) -> dict:
            if settings is None:
                return {"ok": False, "error": "settings are not available"}
            return settings.set(str(body["key"]), body.get("value"))

        def _reply(self, status: int, payload: dict) -> None:
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args) -> None:
            log.debug(format, *args)

    server = ThreadingHTTPServer((host, port), Handler)
    log.info("listening on http://%s:%d", host, port)
    return server
