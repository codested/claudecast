import re

# Words the voice model gets wrong, written the way it says them right. Config `[pronounce]`
# adds to or overrides these.
DEFAULT_WORDS = {
    "rollback": "roll back",
    ".env": "dot E N V",
    "Lokalise": "Localize",
    "plugins": "plug-ins",
    "plugin": "plug-in",
}

_DIGITS = ["oh", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
# A slash command, never a path: one segment after a space or the start.
_COMMAND = re.compile(r"(?<!\S)/([a-z][a-z0-9-]*)(?![\w/])")
_VERSION = re.compile(r"\bv(\d+(?:\.\d+)+)\b")
# A three-digit code after these words is read digit by digit, as people say "four oh four".
_CODE = re.compile(r"\b(error|status|HTTP|code)\s+(\d{3})\b", re.IGNORECASE)


def _word(key: str) -> re.Pattern:
    # \b fails before a leading dot, so the edges only require no word character next to them.
    return re.compile(r"(?<![\w.])" + re.escape(key) + r"(?!\w)", re.IGNORECASE)


class Pronouncer:
    def __init__(self, words: dict[str, str]):
        self.rules = [(_word(k), v) for k, v in (DEFAULT_WORDS | words).items()]

    def __call__(self, text: str) -> str:
        text = _COMMAND.sub(lambda m: "slash " + m.group(1).replace("-", " "), text)
        text = _VERSION.sub(lambda m: "version " + m.group(1).replace(".", " point "), text)
        text = _CODE.sub(lambda m: m.group(1) + " " + " ".join(_DIGITS[int(d)] for d in m.group(2)), text)
        for pattern, spoken in self.rules:
            text = pattern.sub(spoken, text)
        return text
