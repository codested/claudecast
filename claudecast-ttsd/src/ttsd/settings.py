"""Applies config.toml again without a restart, for the keys the running daemon reads live."""

import logging
import math
from collections.abc import Callable

from . import config, voices
from .config import Config
from .scheduler import Scheduler

log = logging.getLogger("ttsd")

SPEAKERS = ("speaker_current", "speaker_background")
SPEEDS = ("speed", "speed_background")
NUMBERS = SPEEDS + ("gain", "session_pause")
SWITCHES = ("chime", "background")
LIVE = SPEAKERS + NUMBERS + SWITCHES
SPEED_RANGE = (0.5, 3.0)


class Settings:
    def __init__(self, config: Config, scheduler: Scheduler, speakers: list[str], load: Callable[[], Config]):
        self.config = config
        self.scheduler = scheduler
        self.speakers = [s.lower() for s in speakers]
        self.load = load

    def check_speaker(self, speaker: object) -> str | None:
        if not isinstance(speaker, str):
            return "a speaker is a name in quotes"
        if self.speakers and speaker.lower() not in self.speakers:
            return f"unknown speaker {speaker!r}; this voice has: {', '.join(self.speakers)}"
        return None

    def check_speed(self, speed: object) -> str | None:
        if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not math.isfinite(speed):
            return "a speed is a number, e.g. 1.35"
        if not SPEED_RANGE[0] <= speed <= SPEED_RANGE[1]:
            return f"speed must be between {SPEED_RANGE[0]} and {SPEED_RANGE[1]}"
        return None

    def _problem(self, key: str, value: object) -> str | None:
        if key in SPEAKERS:
            return self.check_speaker(value)
        if key in SPEEDS:
            return self.check_speed(value)
        if key in NUMBERS:
            ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
            return None if ok else "a number of 0 or more"
        return None if isinstance(value, bool) else "true or false, without quotes"

    def reload(self) -> dict:
        """Takes the valid live keys from the file; names the rejected ones and those needing a restart."""
        try:
            fresh = self.load()
        except Exception as error:  # a TOML syntax error or an unknown key's type
            return {"ok": False, "error": f"config.toml could not be read: {error}", "current": self.current()}
        rejected: dict[str, str] = {}
        changed: list[str] = []
        for key in LIVE:
            value = getattr(fresh, key)
            problem = self._problem(key, value)
            if problem:
                rejected[key] = problem
                continue
            if key in SPEAKERS:
                value = value.lower()
            elif key in NUMBERS:
                value = float(value)
            if getattr(self.config, key) != value:
                setattr(self.config, key, value)
                changed.append(key)
        self.scheduler.background = self.config.background
        restart = [k for k in Config.__dataclass_fields__ if k not in LIVE and getattr(fresh, k) != getattr(self.config, k)]
        if changed or rejected:
            log.info("reloaded config: changed %s, rejected %s", changed, rejected)
        return {"ok": not rejected, "changed": changed, "rejected": rejected, "needs_restart": restart, "current": self.current()}

    def set(self, key: str, value: object) -> dict:
        """Writes one live key to config.toml and applies it, so the file stays the one source.
        A new voice is only written, with its own speakers and speeds: it loads on restart."""
        if key == "voice":
            if value not in voices.available(self.config):
                return {"ok": False, "error": f"voice {value!r} is not installed here", "current": self.current()}
            for name, default in voices.DEFAULTS[str(value)].items():
                config.write(name, default)
            config.write("voice", value)
            return {"ok": True, "restart": True, "current": self.current()}
        if key not in LIVE:
            return {"ok": False, "error": f"{key} cannot be changed here", "current": self.current()}
        problem = self._problem(key, value)
        if problem:
            return {"ok": False, "error": f"{key}: {problem}", "current": self.current()}
        config.write(key, value)
        return self.reload()

    def current(self) -> dict:
        live = {key: getattr(self.config, key) for key in LIVE}
        return live | {"speakers": self.speakers, "voice": self.config.voice, "voices": voices.available(self.config)}
