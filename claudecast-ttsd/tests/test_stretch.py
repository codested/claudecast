import numpy as np

from ttsd.stretch import BLOCK, Stretcher


def test_a_long_chunk_is_stretched_to_the_expected_length():
    rate, speed = 24000, 1.5
    t = np.arange(rate * 3) / rate
    audio = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    assert len(audio) > 4 * BLOCK
    out = Stretcher(rate, speed).feed(audio, final=True)
    assert out.dtype == np.float32
    assert abs(len(out) - len(audio) / speed) < 0.05 * len(audio)


def test_streamed_chunks_add_up_like_one():
    rate = 24000
    audio = np.random.default_rng(1).uniform(-0.2, 0.2, rate * 2).astype(np.float32)
    s = Stretcher(rate, 1.35)
    parts = [s.feed(audio[i : i + 7680]) for i in range(0, len(audio), 7680)]
    parts.append(s.feed(np.zeros(0, np.float32), final=True))
    assert abs(sum(len(p) for p in parts) - len(audio) / 1.35) < 0.05 * len(audio)
