import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("CLAUDECAST_CONFIG", Path.home() / ".config" / "claudecast" / "config.toml"))

DEFAULT_MOODS = {
    "urgent": "Serious and urgent, slightly alarmed.",
    "concerned": "Worried and careful, a little tense.",
    "direct": "Clear and direct, matter-of-fact.",
    "confident": "Confident and assured, steady.",
    "thinking": "Calm, thoughtful, a bit hesitant.",
    "curious": "Curious and interested, slightly rising tone.",
    "doubtful": "Doubtful and skeptical, unconvinced.",
    "calm": "Calm and relaxed, friendly.",
    "gentle": "Soft and gentle, reassuring.",
    "pleased": "Pleased and warm, a little upbeat.",
    "excited": "Excited and energetic, enthusiastic.",
    "proud": "Proud and satisfied.",
    "relieved": "Relieved and glad, letting out a breath.",
    "surprised": "Surprised, caught off guard.",
    "apologetic": "Apologetic and sincere, a bit sheepish.",
    "frustrated": "Mildly frustrated and exasperated, but still polite.",
    "playful": "Playful and teasing, light-hearted.",
    "dry": "Dry and deadpan, understated humour.",
    "tired": "Tired and weary, low energy.",
}


@dataclass
class Config:
    host: str = "127.0.0.1"
    port: int = 7789
    # The speech model: qwen3-mlx or ming (Apple Silicon, have moods) or kokoro (any CPU, no moods).
    voice: str = "qwen3-mlx"
    kokoro_dir: str = "~/.local/share/claudecast/kokoro"
    model: str = "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16"
    ming_model: str = "mlx-community/Ming-3.0-tts-0.5B-8bit"
    # The tab you are looking at speaks in one voice, every other tab in another.
    speaker_current: str = "sohee"
    speaker_background: str = "eric"
    language: str = "English"
    streaming_interval: float = 0.32
    # Qwen3-TTS has no speed control, so playback is time-stretched; 1.0 turns that off.
    speed: float = 1.35
    # eric talks slower than ono_anna, so the background voice gets its own stretch.
    speed_background: float = 1.55
    # Qwen3-TTS peaks well below full scale, so speech sounds quiet next to mastered music.
    gain: float = 4.0
    # Background tabs get a short line; the full text stays available through replay.
    background_max_sentences: int = 1
    # A longer opening is not spoken in the background; the frame alone says the tab is ready.
    background_max_words: int = 12
    # App ids (bundle ids on macOS) of apps that host claudecast-pty terminals: a tab stays current while one is in front.
    # Off: only the tab you look at speaks, plus urgent lines; others wait for focus or replay.
    background: bool = True
    focus_apps: list[str] = field(default_factory=lambda: ["dev.zed.Zed"])
    session_pause: float = 0.4
    chime: bool = True
    # Away holds lines for a recap; a locked screen counts at once, this only for one left unlocked.
    away_after_seconds: int = 1800
    # Apps whose own volume drops to duck_level while ttsd speaks.
    duck_apps: list[str] = field(default_factory=lambda: ["Spotify", "Music"])
    duck_level: float = 0.3
    moods: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_MOODS))
    # Extra words to respell before speaking, e.g. mise = "meez".
    pronounce: dict[str, str] = field(default_factory=dict)


def load() -> Config:
    if not CONFIG_PATH.exists():
        return Config()
    data = tomllib.loads(CONFIG_PATH.read_text())
    moods = dict(DEFAULT_MOODS) | data.pop("moods", {})
    known = Config.__dataclass_fields__.keys()
    return Config(**{k: v for k, v in data.items() if k in known}, moods=moods)


def _toml(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def write(key: str, value: object) -> None:
    """Sets one top-level key in config.toml; every other line, comment and table stays as it is."""
    lines = CONFIG_PATH.read_text().splitlines() if CONFIG_PATH.exists() else []
    entry = f"{key} = {_toml(value)}"
    # Top-level keys end at the first table header; a key placed after one would land in that table.
    end = next((i for i, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))
    at = next((i for i in range(end) if lines[i].split("=", 1)[0].strip() == key and "=" in lines[i]), None)
    if at is None:
        lines.insert(end, entry)
    else:
        lines[at] = entry
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text("\n".join(lines) + "\n")
