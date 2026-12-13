import re
import threading
import time
from dataclasses import dataclass, field

PRIORITIES = {"urgent": 0, "normal": 1, "low": 2}
NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
# A tab's lines this close together belong to one message, so replay returns all of them.
MESSAGE_GAP_SECONDS = 15
# Focusing a tab plays its unheard message only this fresh; older ones wait for Replay.
FRESH_SECONDS = 30 * 60
RECAP_MAX_SESSIONS = 4

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


# A preview is no session: it leaves replay, the chime and labels as they were.
PREVIEW_TAB = "preview"


@dataclass
class Line:
    tab: str
    label: str
    text: str
    mood: str = "direct"
    priority: str = "normal"
    topic: str = ""
    # An action the spoken reply left out. A background tab past its cap keeps it for focus.
    essential: bool = False
    from_current: bool = False
    full: bool = False
    at: float = field(default_factory=time.monotonic)
    # A preview's own voice and speed, in place of the config's.
    speaker: str | None = None
    speed: float | None = None


@dataclass
class Utterance:
    tab: str
    text: str
    mood: str
    priority: str
    new_session: bool = False
    background: bool = True
    speaker: str | None = None
    speed: float | None = None


def sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(text.strip()) if s]


def first_sentences(text: str, count: int) -> str:
    return " ".join(sentences(text)[:count])


def framed(line: Line, text: str) -> str:
    """One spoken frame naming where a background line comes from and what it wants."""
    where = "Your session" + (f" about {line.topic}" if line.topic else "") + (f" in {line.label}" if line.label else "")
    if line.priority == "urgent":
        state = "needs you now"
    elif (text or line.text).rstrip().endswith("?"):
        state = "has a question"
    else:
        state = "is ready for you"
    return f"{where} {state}. {text}"


def count_word(n: int) -> str:
    return NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)


class Scheduler:
    """Decides what is spoken next. Holds no audio, so the queue rules are testable alone."""

    def __init__(self, background_max_sentences: int = 2, background_max_words: int = 12):
        self.background_max_sentences = background_max_sentences
        self.background_max_words = background_max_words
        self.current_tab: str | None = None
        # The tab whose terminal lost focus while its app stayed in front; it stays current
        # until the app goes to the back.
        self.blurred: str | None = None
        # The app a held tab's session was used in last; it counts as being in front like focus_apps.
        self.held_app: str | None = None
        # The held tab and its app once that app went to the back: the app coming back to the
        # front makes the tab current again, as an app panel reports no focus of its own.
        self.left: tuple[str, str] | None = None
        self.muted = False
        # config.background; settings.reload changes it while running.
        self.background = True
        self.away = False
        self.pending: list[Line] = []
        self.held: list[Line] = []
        self.history: dict[str, list[Line]] = {}
        self.last_tab: str | None = None
        # Sentences each tab has spoken in the background voice in its current message; a tab
        # is in it once its message was teased, even with zero sentences.
        self.background_spoken: dict[str, int] = {}
        # Tabs whose latest message was cut short or held, so focusing them reads it in full.
        self.unheard: set[str] = set()
        self.inflight: list[Utterance] = []
        self.cond = threading.Condition()

    def add(self, line: Line) -> bool:
        """Queues a line and returns True when it should cut off what is playing."""
        with self.cond:
            line.from_current = line.tab == self.current_tab
            self._remember(line)
            if not line.from_current and line.tab:
                self.unheard.add(line.tab)
            if self.muted:
                return False
            if not self.background and not line.from_current and line.priority != "urgent":
                return False
            if self.away and line.priority != "urgent":
                self.held.append(line)
                return False
            self.pending.append(line)
            self.cond.notify_all()
            return line.priority == "urgent" and any(u.priority != "urgent" for u in self.inflight)

    def focus(self, tab: str) -> bool:
        """Reads the tab's unheard message in full; True when its background line must stop."""
        with self.cond:
            self.current_tab = tab
            self.blurred = None
            self.held_app = None
            self.left = None
            self.pending = [l for l in self.pending if l.tab != tab or l.from_current]
            if tab not in self.unheard or self.muted:
                return False
            self.unheard.discard(tab)
            lines = self.history.get(tab, [])
            if not lines or time.monotonic() - lines[-1].at > FRESH_SECONDS:
                return False
            # A teaser cut off mid-word is not heard, so the message starts over.
            playing = any(u.tab == tab for u in self.inflight)
            heard = 0 if playing else self.background_spoken.get(tab, 0)
            rest = " ".join(sentences(" ".join(l.text for l in lines))[heard:])
            if rest:
                self.pending.insert(0, Line(tab, lines[0].label, rest, lines[-1].mood, "normal", full=True))
                self.cond.notify_all()
            return playing

    def blur(self, tab: str, keep: bool = False, app: str | None = None) -> None:
        """Ends the tab's focus; keep holds it while the terminal's app, or app, stays in front."""
        with self.cond:
            if self.current_tab == tab:
                if keep:
                    self.blurred = tab
                    self.held_app = app
                else:
                    self.current_tab = None

    def leave(self, tab: str | None = None, app: str | None = None) -> None:
        """The app holding a blurred tab went to the back. Given the tab and app the caller saw,
        a focus or hold that landed since is left alone."""
        with self.cond:
            if tab is not None and (self.blurred != tab or self.held_app != app):
                return
            if self.blurred is not None and self.current_tab == self.blurred:
                self.current_tab = None
                if self.held_app:
                    self.left = (self.blurred, self.held_app)
            self.blurred = None
            self.held_app = None

    def back(self, tab: str, app: str) -> bool:
        """The app a left tab was held in is in front again: the tab is current and held once
        more, unless another tab took the focus meanwhile. True when its background line must stop."""
        with self.cond:
            if self.left != (tab, app) or self.current_tab is not None:
                return False
            playing = self.focus(tab)
            self.blurred = tab
            self.held_app = app
            return playing

    def preview(self, line: Line, queue: bool = False) -> None:
        """Plays before any session's line, away or not: the person asked to hear it. queue keeps
        the previews already waiting, so a run through every voice plays in order."""
        with self.cond:
            line.full = True
            if not queue:
                self.pending = [l for l in self.pending if l.tab != PREVIEW_TAB]
            self.pending.append(line)
            self.cond.notify_all()

    def stop(self, tab: str | None) -> bool:
        """Drops a tab's pending lines (all lines when tab is None); True when playback must stop."""
        with self.cond:
            self.pending = [l for l in self.pending if tab is not None and l.tab != tab]
            return any(tab is None or u.tab == tab for u in self.inflight)

    def set_muted(self, muted: bool) -> None:
        with self.cond:
            self.muted = muted
            if muted:
                self.pending.clear()

    def set_away(self, away: bool) -> None:
        with self.cond:
            if away == self.away:
                return
            self.away = away
            if away:
                self.held.extend(l for l in self.pending if l.priority != "urgent")
                self.pending = [l for l in self.pending if l.priority == "urgent"]
            elif self.held:
                self.pending.insert(0, self._recap(self.held))
                self.held = []
                self.cond.notify_all()

    def replay(self, tab: str | None) -> bool:
        with self.cond:
            tab = tab or self.last_tab
            lines = self.history.get(tab or "", [])
            if not lines:
                return False
            self.unheard.discard(tab)
            text = " ".join(l.text for l in lines)
            self.pending.insert(0, Line(tab, lines[0].label, text, lines[-1].mood, "normal", full=True))
            self.cond.notify_all()
            return True

    def next(self, timeout: float | None = None) -> Utterance | None:
        with self.cond:
            while True:
                if not self.cond.wait_for(lambda: self.pending and not self.muted, timeout):
                    return None
                utterance = self._take()
                if utterance is not None:
                    self.inflight.append(utterance)
                    return utterance

    def done(self, utterance: Utterance) -> None:
        with self.cond:
            if utterance in self.inflight:
                self.inflight.remove(utterance)

    def busy(self) -> bool:
        with self.cond:
            return bool(self.inflight or (self.pending and not self.muted))

    def snapshot(self) -> dict:
        with self.cond:
            return {
                "current_tab": self.current_tab,
                "muted": self.muted,
                "away": self.away,
                "pending": [{"tab": l.tab, "label": l.label, "text": l.text, "priority": l.priority} for l in self.pending],
                "held": len(self.held),
                "blurred": self.blurred,
                "playing": [u.text for u in self.inflight],
            }

    def tab_state(self, tab: str) -> dict:
        with self.cond:
            lines = self.history.get(tab, [])
            return {
                "speaking": any(u.tab == tab for u in self.inflight) or any(l.tab == tab for l in self.pending),
                "last_age": round(time.monotonic() - lines[-1].at) if lines else None,
            }

    def _teaser(self, text: str) -> str:
        """The message's opening when it is short enough to hear in passing, else nothing."""
        opening = first_sentences(text, self.background_max_sentences)
        return opening if len(opening.split()) <= self.background_max_words else ""

    def _remember(self, line: Line) -> None:
        lines = self.history.setdefault(line.tab, [])
        if lines and line.at - lines[-1].at > MESSAGE_GAP_SECONDS:
            lines.clear()
            self.background_spoken.pop(line.tab, None)
        lines.append(line)

    def _take(self) -> Utterance | None:
        """Picks the next utterance; None when the line taken was past its tab's background cap."""
        self.pending.sort(key=lambda l: (l.tab != PREVIEW_TAB, PRIORITIES.get(l.priority, 1), l.at))
        line = self.pending.pop(0)
        # Queued while its tab was current, which it no longer is: with background off it waits for focus.
        if not self.background and not line.full and line.tab != self.current_tab and line.priority != "urgent":
            if line.tab:
                self.unheard.add(line.tab)
            return None
        if line.full or line.tab == self.current_tab:
            text = line.text
            if not line.full:
                # The voice model starts each line cold, so waiting lines of one tone go as one.
                same = [l for l in self.pending if l.tab == line.tab and not l.full and l.mood == line.mood]
                self.pending = [l for l in self.pending if l not in same]
                text = " ".join([text, *(l.text for l in same)])
            label = line.label if line.tab != self.current_tab else None
            return self._utterance(line.tab, text, line, label=label)

        # Sentences stream in one by one, so the teaser is one per message, not per utterance.
        spoken = self.background_spoken.get(line.tab)
        if spoken is not None and line.priority != "urgent":
            return None

        others = [l for l in self.pending if l.priority == "low" and l.tab not in (line.tab, self.current_tab)]
        if line.priority == "low" and others:
            return self._merge_low(line)

        same = [l for l in self.pending if l.tab == line.tab and not l.full]
        self.pending = [l for l in self.pending if l not in same]
        text = " ".join([line.text, *(l.text for l in same)])
        # Urgent speaks whatever its length: it must be heard without switching tabs.
        text = first_sentences(text, self.background_max_sentences) if line.priority == "urgent" else self._teaser(text)
        self.background_spoken[line.tab] = (spoken or 0) + len(sentences(text))
        return self._utterance(line.tab, text, line, label=line.label, frame=True)

    def _merge_low(self, first: Line) -> Utterance:
        lines = [first, *(l for l in self.pending if l.priority == "low" and l.tab != self.current_tab)]
        self.pending = [l for l in self.pending if l not in lines]
        by_tab: dict[str, list[Line]] = {}
        for l in lines:
            by_tab.setdefault(l.tab, []).append(l)
        parts = []
        for tab, ls in by_tab.items():
            teaser = self._teaser(" ".join(l.text for l in ls))
            self.background_spoken[tab] = len(sentences(teaser))
            parts.append(f"{ls[0].label}: {teaser}" if teaser else f"{ls[0].label}.")
        text = f"{count_word(len(by_tab)).capitalize()} updates. " + " ".join(parts)
        self.last_tab = None
        return Utterance("", text, "calm", "low", new_session=True)

    def _recap(self, held: list[Line]) -> Line:
        by_tab: dict[str, list[Line]] = {}
        for l in held:
            by_tab.setdefault(l.tab, []).append(l)
        parts = [f"{ls[0].label}: {first_sentences(ls[-1].text, 1)}" for ls in list(by_tab.values())[:RECAP_MAX_SESSIONS]]
        extra = len(by_tab) - RECAP_MAX_SESSIONS
        if extra > 0:
            parts.append(f"And {count_word(extra)} more.")
        return Line("", "", "While you were away. " + " ".join(parts), "calm", "normal", full=True)

    def _utterance(self, tab: str, text: str, line: Line, label: str | None, frame: bool = False) -> Utterance:
        if tab == PREVIEW_TAB:
            return Utterance(tab, text, line.mood, line.priority, background=False, speaker=line.speaker, speed=line.speed)
        changed = self.last_tab is not None and tab != self.last_tab
        if label and (tab != self.last_tab or not text):
            text = framed(line, text).strip() if frame else f"{label}: {text}"
        self.last_tab = tab or self.last_tab
        background = not tab or tab != self.current_tab
        return Utterance(
            tab, text, line.mood, line.priority, new_session=changed, background=background, speaker=line.speaker, speed=line.speed
        )
