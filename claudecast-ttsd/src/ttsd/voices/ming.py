import logging
from collections.abc import Iterator

import numpy as np

from ..config import Config

log = logging.getLogger("ttsd")

# Lower-case, as settings compare speakers; the model wants its own spelling back. Only the voices
# in Ming's own catalog: other English names load too, but speak in an unpredictable voice.
VOICES = {name.lower(): name for name in ("US_Emma", "UK_Charlotte", "UK_George")}

# Ming takes seven emotions, not free style text with a built-in voice: each mood gets the nearest.
EMOTIONS = {
    "pleased": "高兴",
    "excited": "高兴",
    "proud": "高兴",
    "relieved": "高兴",
    "playful": "高兴",
    "apologetic": "悲伤",
    "tired": "悲伤",
    "frustrated": "愤怒",
    "urgent": "恐惧",
    "concerned": "恐惧",
    "surprised": "惊讶",
}
NEUTRAL = "中性"

LANGUAGES = {"english": "en", "german": "de", "spanish": "es", "french": "fr", "korean": "ko", "japanese": "ja", "chinese": "zh"}


class Ming:
    """Ming-3.0-tts on MLX: Apple Silicon only, three English voices, seven emotions. It renders a
    line whole, about three times faster than it plays."""

    def __init__(self, config: Config):
        from mlx_audio.tts.models.bailingmm.bailingmm import ming3_instruction
        from mlx_audio.tts.utils import load_model

        log.info("loading %s", config.ming_model)
        self.model = load_model(config.ming_model)
        self.caption = ming3_instruction
        self.sample_rate: int = self.model.sample_rate
        self.speakers: list[str] = list(VOICES)
        self.lang_code = LANGUAGES.get(config.language.lower(), "en")
        # generate gets the mood's style text; this finds the mood it came from.
        self.mood_of = {text: name for name, text in config.moods.items()}

    def generate(self, text: str, speaker: str, instruct: str) -> Iterator[np.ndarray]:
        voice = VOICES.get(speaker.lower(), "US_Emma")
        emotion = EMOTIONS.get(self.mood_of.get(instruct, ""), NEUTRAL)
        for result in self.model.generate(
            text=text,
            instruct=self.caption(ip=voice, emotion=emotion),
            use_zero_spk_emb=True,
            lang_code=self.lang_code,
            stream=True,
        ):
            yield np.asarray(result.audio, dtype=np.float32)
