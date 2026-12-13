import numpy as np
import pylibrb

# RubberBand's realtime buffers hold about 20k samples; a whole sentence from Kokoro overflows them.
BLOCK = 4096


class Stretcher:
    """Speeds speech up without raising its pitch, one streamed chunk at a time."""

    def __init__(self, sample_rate: int, speed: float):
        options = (
            pylibrb.Option.PROCESS_REALTIME
            | pylibrb.Option.ENGINE_FINER
            | pylibrb.Option.FORMANT_PRESERVED
            | pylibrb.Option.WINDOW_SHORT
        )
        self.rb = pylibrb.RubberBandStretcher(sample_rate, 1, options, initial_time_ratio=1 / speed)
        # Realtime mode wants silence fed first and returns that much latency, which is cut here.
        self.skip = self.rb.get_start_delay()
        self.rb.process(np.zeros((1, self.rb.get_preferred_start_pad()), np.float32))

    def feed(self, audio: np.ndarray, final: bool = False) -> np.ndarray:
        audio = np.ascontiguousarray(audio, np.float32)
        parts = []
        for start in range(0, max(len(audio), 1), BLOCK):
            last = final and start + BLOCK >= len(audio)
            self.rb.process(audio[None, start : start + BLOCK], last)
            parts.append(self.rb.retrieve_available()[0])
        out = np.concatenate(parts)
        if self.skip:
            cut = min(self.skip, len(out))
            out, self.skip = out[cut:], self.skip - cut
        return out
