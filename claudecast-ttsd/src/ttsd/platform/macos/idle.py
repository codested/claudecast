import os
import plistlib
import re
import subprocess

_IDLE = re.compile(r'"HIDIdleTime" = (\d+)')


def idle_seconds() -> float | None:
    try:
        out = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = _IDLE.search(out)
    return int(match.group(1)) / 1e9 if match else None


def screen_locked() -> bool | None:
    try:
        out = subprocess.run(["ioreg", "-n", "Root", "-d", "1", "-a"], capture_output=True, timeout=5).stdout
        sessions = plistlib.loads(out).get("IOConsoleUsers", [])
    except (OSError, subprocess.TimeoutExpired, plistlib.InvalidFileException, AttributeError):
        return None
    return locked_for(sessions, os.getuid())


def locked_for(sessions: list[dict], uid: int) -> bool | None:
    # Every logged-in user has a session here; another user's lock screen says nothing about this one.
    # The key is there only while the lock screen is up.
    for session in sessions:
        if session.get("kCGSSessionUserIDKey") == uid:
            return bool(session.get("CGSSessionScreenIsLocked", False))
    return None
