"""Command line client for ttsd: say, voices, preview, reload, mute, unmute, stop, replay, status."""

import argparse
import json
import os
import sys
import urllib.request

from . import config


def call(method: str, path: str, body: dict | None = None) -> dict:
    cfg = config.load()
    data = json.dumps(body or {}).encode() if method == "POST" else None
    request = urllib.request.Request(f"http://{cfg.host}:{cfg.port}{path}", data=data, method=method)
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def spoken_name(speaker: str) -> str:
    return speaker.replace("_", " ").title()


def voices_text(settings: dict) -> str:
    lines = []
    for name in settings["speakers"]:
        mark = ("*" if name == settings["speaker_current"] else " ") + ("+" if name == settings["speaker_background"] else " ")
        lines.append(f"{mark} {name}")
    lines.append("* foreground (the session you look at)   + background (the others)")
    lines.append("Hear one: claudecast preview <name>")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="claudecast")
    sub = parser.add_subparsers(dest="command", required=True)
    say = sub.add_parser("say")
    say.add_argument("text")
    say.add_argument("--mood", default="direct")
    say.add_argument("--priority", default="normal")
    say.add_argument("--tab", default=os.environ.get("CLAUDECAST_TAB", "cli"))
    say.add_argument("--label", default="terminal")
    for name in ("stop", "replay"):
        sub.add_parser(name).add_argument("tab", nargs="?")
    preview = sub.add_parser("preview", help="speak a sample in a speaker's voice; the config stays as it is")
    preview.add_argument("speaker", nargs="?")
    preview.add_argument("--all", action="store_true", help="every speaker in turn, each saying its name")
    preview.add_argument("--speed", type=float)
    preview.add_argument("--text")
    preview.add_argument("--mood", default="pleased")
    sub.add_parser("voices", help="list the speakers this voice model has; * foreground, + background")
    sub.add_parser("reload", help="apply config.toml's speakers, speeds, gain, chime and background now")
    for name in ("mute", "unmute", "status"):
        sub.add_parser(name)
    args = parser.parse_args()

    try:
        if args.command == "voices":
            settings = call("GET", "/status").get("settings")
            if not settings:
                sys.exit("this ttsd is older than claudecast voices; update it with /claudecast:setup")
            print(voices_text(settings))
            return
        if args.command == "status":
            result = call("GET", "/status")
        elif args.command == "preview":
            if not args.all and not args.speaker:
                sys.exit("claudecast preview: name a speaker (claudecast voices lists them) or pass --all")
            names = call("GET", "/status").get("settings", {}).get("speakers", []) if args.all else [args.speaker]
            extra = {k: getattr(args, k) for k in ("speed", "mood") if getattr(args, k) is not None}
            for i, name in enumerate(names):
                text = args.text or (f"Hi, I'm {spoken_name(name)}. Your session is ready." if args.all else None)
                body = {"speaker": name, **extra} | ({"text": text} if text else {}) | ({"queue": True} if i else {})
                result = call("POST", "/preview", body)
                if not result.get("ok"):
                    break
            if args.all and result.get("ok"):
                result = {"ok": True, "queued": names}
        elif args.command == "reload":
            result = call("POST", "/reload")
        elif args.command == "say":
            body = {k: getattr(args, k) for k in ("text", "mood", "priority", "tab", "label")}
            result = call("POST", "/say", body)
        else:
            result = call("POST", f"/{args.command}", {"tab": getattr(args, "tab", None)})
    except OSError as error:
        sys.exit(f"ttsd is not reachable: {error}")
    print(json.dumps(result, indent=2))
