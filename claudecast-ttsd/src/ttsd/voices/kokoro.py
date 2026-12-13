from collections.abc import Iterator
from pathlib import Path

import numpy as np

from ..config import Config
from ..scheduler import sentences

MODEL = "kokoro-v1.0.onnx"
VOICES = "voices-v1.0.bin"


class Kokoro:
    """Kokoro 82M on ONNX Runtime: runs on any CPU, no moods. install.sh downloads the files."""

    def __init__(self, config: Config):
        from kokoro_onnx import Kokoro as Model

        folder = Path(config.kokoro_dir).expanduser()
        if not (folder / MODEL).exists():
            raise SystemExit(f"ttsd: {folder / MODEL} is missing; run install.sh again")
        self.model = Model(str(folder / MODEL), str(folder / VOICES))
        self.sample_rate: int = 24000
        known = self.model.get_voices()
        self.speakers: list[str] = list(known)
        for speaker in (config.speaker_current, config.speaker_background):
            if speaker not in known:
                raise SystemExit(f"ttsd: Kokoro has no speaker {speaker!r}; pick from: {', '.join(known)}")

    # One sentence at a time, so the first one plays while the next is generated.
    def generate(self, text: str, speaker: str, instruct: str) -> Iterator[np.ndarray]:
        for sentence in sentences(text):
            audio, _ = self.model.create(sentence, voice=speaker)
            yield np.asarray(audio, dtype=np.float32)
