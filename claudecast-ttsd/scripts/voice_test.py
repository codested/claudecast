"""Render speakers x moods to WAV at the configured speed, so a voice can be picked by ear."""

import argparse
import time
import wave
from pathlib import Path

import numpy as np

from ttsd.config import DEFAULT_MOODS, load
from ttsd.stretch import Stretcher
from ttsd.voices import load as load_voice

LINES = {
    "urgent": "Stop for a second. I found an SQL injection in the booking endpoint.",
    "concerned": "The migration touches the payments table. I'm not comfortable running it without a backup.",
    "direct": "admin-web needs a font decision from you.",
    "confident": "This is the right fix. The tests prove it.",
    "thinking": "Hmm... okay so, there are two ways to do this. I'd go with the smaller one.",
    "curious": "Interesting. Why does the client call this endpoint twice?",
    "doubtful": "I'm not sure that number is right. It looks too low.",
    "calm": "The database refactor is finished. Nothing for you to do.",
    "gentle": "No rush. Take a look when you're back.",
    "pleased": "Done! All tests pass and the pull request is open.",
    "excited": "Oh, this is great. The build went from twelve minutes to three!",
    "proud": "All four repositories are on the new branch model now.",
    "relieved": "Phew. The deploy went through after all.",
    "surprised": "Wait, the staging database is empty?",
    "apologetic": "Sorry, that was my mistake. I deleted the wrong line. It's fixed now.",
    "frustrated": "The CI failed again, for the same flaky test.",
    "playful": "Another font decision. Your favourite kind of question.",
    "dry": "Yes, it's the cache. It's always the cache.",
    "tired": "Okay. Third try. Let's see if it works this time.",
}


def main() -> None:
    config = load()
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=config.model)
    parser.add_argument("--speakers", nargs="*", default=[config.speaker_current, config.speaker_background])
    parser.add_argument("--moods", nargs="*", default=list(DEFAULT_MOODS))
    parser.add_argument("--speed", type=float, default=config.speed)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / "voice-test")
    args = parser.parse_args()

    config.model = args.model
    voice = load_voice(config)
    args.out.mkdir(parents=True, exist_ok=True)
    for speaker in args.speakers:
        for mood in args.moods:
            start = time.perf_counter()
            audio = np.concatenate(list(voice.generate(LINES[mood], speaker, DEFAULT_MOODS[mood])))
            if args.speed != 1.0:
                audio = Stretcher(voice.sample_rate, args.speed).feed(audio, final=True)
            path = args.out / f"{speaker.lower()}-{mood}-{args.speed}x.wav"
            with wave.open(str(path), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(voice.sample_rate)
                out.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
            print(f"{path.name}: {len(audio) / voice.sample_rate:.1f}s in {time.perf_counter() - start:.1f}s")


if __name__ == "__main__":
    main()
