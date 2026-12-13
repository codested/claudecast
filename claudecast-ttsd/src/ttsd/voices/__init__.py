"""Speech models ttsd can use, picked by `voice` in the config. See AGENTS.md before changing
the Voice protocol; every voice implements it."""

from collections.abc import Iterator
from typing import Protocol

import numpy as np

from ..config import Config


class Voice(Protocol):
    sample_rate: int
    # Speaker names generate accepts; settings from the mod are checked against them.
    speakers: list[str]

    def generate(self, text: str, speaker: str, instruct: str) -> Iterator[np.ndarray]:
        """Mono float32 chunks as they are ready. instruct is the mood's style text; a model
        without style control ignores it."""


def load(config: Config) -> Voice:
    if config.voice == "qwen3-mlx":
        from .qwen3_mlx import Qwen3Mlx

        return Qwen3Mlx(config)
    if config.voice == "kokoro":
        from .kokoro import Kokoro

        return Kokoro(config)
    if config.voice == "ming":
        from .ming import Ming

        return Ming(config)
    raise SystemExit(f"ttsd: unknown voice {config.voice!r} in the config; known: {', '.join(DEFAULTS)}")


# Each voice's own speakers and speeds, written when the voice changes: Qwen3 talks slowly and
# needs the stretch, Ming sounds best as it comes.
DEFAULTS = {
    "qwen3-mlx": {"speaker_current": "sohee", "speaker_background": "eric", "speed": 1.35, "speed_background": 1.55},
    "ming": {"speaker_current": "us_emma", "speaker_background": "uk_george", "speed": 1.0, "speed_background": 1.0},
    "kokoro": {"speaker_current": "af_heart", "speaker_background": "am_michael", "speed": 1.2, "speed_background": 1.3},
}


def available(config: Config) -> list[str]:
    """The voices this machine can load now: the MLX ones need mlx-audio and their downloaded
    model, as the daemon runs offline; Kokoro its files."""
    from importlib.util import find_spec
    from pathlib import Path

    found = []
    if find_spec("mlx_audio"):
        from huggingface_hub import try_to_load_from_cache

        for voice, model in (("qwen3-mlx", config.model), ("ming", config.ming_model)):
            if isinstance(try_to_load_from_cache(model, "config.json"), str):
                found.append(voice)
    if find_spec("kokoro_onnx") and (Path(config.kokoro_dir).expanduser() / "kokoro-v1.0.onnx").exists():
        found.append("kokoro")
    return found
