import logging
from collections.abc import Iterator

import numpy as np

from ..config import Config

log = logging.getLogger("ttsd")


class Qwen3Mlx:
    """Qwen3-TTS CustomVoice on MLX: Apple Silicon only. Needs the 1.7B model for moods; the
    0.6B ones ignore instruct."""

    def __init__(self, config: Config):
        from mlx_audio.tts.utils import load_model

        log.info("loading %s", config.model)
        self.model = load_model(config.model)
        self.sample_rate: int = self.model.sample_rate
        self.speakers: list[str] = [s.lower() for s in self.model.get_supported_speakers()]
        self.language = config.language
        self.streaming_interval = config.streaming_interval

    def generate(self, text: str, speaker: str, instruct: str) -> Iterator[np.ndarray]:
        for result in self.model.generate_custom_voice(
            text=text,
            speaker=speaker,
            language=self.language,
            instruct=instruct,
            stream=True,
            streaming_interval=self.streaming_interval,
        ):
            yield np.asarray(result.audio, dtype=np.float32)
