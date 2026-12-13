import re
import subprocess

_BUNDLE = re.compile(r'bundleID="([^"]+)"')


def app() -> str:
    """Bundle id of the app in front, or "" when lsappinfo has no answer."""
    try:
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=2).stdout.strip()
        out = subprocess.run(["lsappinfo", "info", "-only", "bundleid", asn], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    match = _BUNDLE.search(out)
    return match.group(1) if match else ""
