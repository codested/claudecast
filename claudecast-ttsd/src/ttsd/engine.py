import logging
import queue
import threading
import time
from collections.abc import Callable

import numpy as np

from .config import Config
from .platform import Music
from .pronounce import Pronouncer
from .scheduler import Scheduler, Utterance
from .stretch import Stretcher
from .voices import Voice

log = logging.getLogger("ttsd")

# Small slices keep an interrupt under 50 ms instead of waiting out a whole generated chunk.
SLICE_SECONDS = 0.05
# Music comes back this soon after the last line; the stream stays open longer so the next line
# starts without reopening the device.
RESTORE_IDLE_SECONDS = 0.4
CLOSE_IDLE_SECONDS = 3


def chime(sample_rate: int) -> np.ndarray:
    def tone(freq: float, seconds: float) -> np.ndarray:
        t = np.arange(int(sample_rate * seconds)) / sample_rate
        return np.sin(2 * np.pi * freq * t) * np.exp(-t * 18)

    return (0.12 * np.concatenate([tone(880, 0.12), tone(1320, 0.25)])).astype(np.float32)


class Engine:
    """Generates speech on one thread and plays it on another, so sentences follow without gaps."""

    def __init__(self, config: Config, scheduler: Scheduler, voice: Voice, music: Music):
        self.config = config
        self.scheduler = scheduler
        self.voice = voice
        self.sample_rate = voice.sample_rate
        self.chime = chime(self.sample_rate)
        self.epoch = 0
        self.audio: queue.Queue = queue.Queue(maxsize=8)
        self.ducker = music
        self.pronounce = Pronouncer(config.pronounce)
        self.paused = threading.Event()
        # Told "playing", "paused" or "stopped", so media keys reach ttsd only while it speaks.
        self.on_state: Callable[[str], None] = lambda state: None

    def warm_up(self) -> None:
        list(self.voice.generate("Ready.", self.config.speaker_current, self.config.moods["direct"]))

    def interrupt(self) -> None:
        self.epoch += 1
        if self.paused.is_set():
            self.ducker.release()
            self.paused.clear()

    # Music paused with the line plays again with it; both run on the caller's thread so the
    # music is playing again before the next line ducks it.
    def pause(self) -> None:
        if self.scheduler.busy():
            self.paused.set()
            self.ducker.hold()
            self.on_state("paused")

    def resume(self) -> None:
        if self.paused.is_set():
            self.ducker.release()
            self.paused.clear()
            self.on_state("playing" if self.scheduler.busy() else "stopped")

    def toggle(self) -> None:
        self.resume() if self.paused.is_set() else self.pause()

    def start(self) -> None:
        threading.Thread(target=self._synthesize, name="synth", daemon=True).start()
        threading.Thread(target=self._play, name="play", daemon=True).start()

    def _synthesize(self) -> None:
        while True:
            utterance = self.scheduler.next(timeout=1)
            if utterance is None:
                continue
            epoch = self.epoch
            log.info("say [%s/%s/%s] %s", utterance.priority, utterance.mood, "bg" if utterance.background else "fg", utterance.text)
            try:
                if utterance.new_session:
                    silence = np.zeros(int(self.sample_rate * self.config.session_pause), np.float32)
                    self._put(epoch, np.concatenate([silence, self.chime]) if self.config.chime else silence)
                instruct = self.config.moods.get(utterance.mood, self.config.moods["direct"])
                speed = utterance.speed or (self.config.speed_background if utterance.background else self.config.speed)
                stretcher = Stretcher(self.sample_rate, speed) if speed != 1.0 else None
                speaker = utterance.speaker or (self.config.speaker_background if utterance.background else self.config.speaker_current)
                for audio in self.voice.generate(self.pronounce(utterance.text), speaker, instruct):
                    if epoch != self.epoch:
                        break
                    self._put(epoch, stretcher.feed(audio) if stretcher else audio)
                if stretcher and epoch == self.epoch:
                    self._put(epoch, stretcher.feed(np.zeros(0, np.float32), final=True))
            except Exception:
                log.exception("generation failed")
            finally:
                self._put(epoch, None, utterance)

    def _put(self, epoch: int, audio: np.ndarray | None, utterance: Utterance | None = None) -> None:
        while True:
            try:
                self.audio.put((epoch, audio, utterance), timeout=0.1)
                return
            except queue.Full:
                if audio is not None and epoch != self.epoch:
                    return

    def _play(self) -> None:
        import sounddevice as sd

        stream = None
        ducked = False
        idle = 0.0
        step = int(self.sample_rate * SLICE_SECONDS)
        while True:
            try:
                epoch, audio, utterance = self.audio.get(timeout=RESTORE_IDLE_SECONDS)
                idle = 0.0
            except queue.Empty:
                idle += RESTORE_IDLE_SECONDS
                if not self.scheduler.busy() and not self.paused.is_set():
                    if ducked:
                        self.ducker.restore()
                        ducked = False
                    self.on_state("stopped")
                if stream is not None and idle >= CLOSE_IDLE_SECONDS:
                    stream.close()
                    stream = None
                continue
            if audio is None:
                self.scheduler.done(utterance)
                continue
            if epoch != self.epoch:
                continue
            if self.config.gain != 1.0:
                audio = np.clip(audio * self.config.gain, -1.0, 1.0)
            if not ducked:
                self.ducker.duck()
                ducked = True
            if stream is None:
                # PortAudio fixes its device list at init; restarting it picks up AirPods and other
                # outputs that became the system default since. sounddevice has no public call for it.
                sd._terminate()
                sd._initialize()
                stream = sd.OutputStream(samplerate=self.sample_rate, channels=1, dtype="float32")
                log.info("playing on %s", sd.query_devices(stream.device)["name"])
                stream.start()
            self.on_state("playing")
            for i in range(0, len(audio), step):
                if self.paused.is_set() and epoch == self.epoch:
                    if ducked:
                        self.ducker.restore()
                        ducked = False
                    while self.paused.is_set() and epoch == self.epoch:
                        time.sleep(SLICE_SECONDS)
                    if epoch == self.epoch:
                        self.ducker.duck()
                        ducked = True
                if epoch != self.epoch:
                    break
                stream.write(audio[i : i + step])
