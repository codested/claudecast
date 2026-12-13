import pytest

from ttsd import config
from ttsd.config import Config
from ttsd.scheduler import Scheduler
from ttsd.settings import Settings


@pytest.fixture
def file(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    return path


def test_write_replaces_a_top_level_key_and_keeps_the_rest(file):
    file.write_text('# mine\nspeed = 1.2\nchime = true\n\n[moods]\nspeed = "fast"\n')
    config.write("speed", 1.5)
    config.write("background", False)
    assert file.read_text() == '# mine\nspeed = 1.5\nchime = true\n\nbackground = false\n[moods]\nspeed = "fast"\n'
    assert config.load().moods["speed"] == "fast"


def test_write_creates_the_file(file):
    config.write("speaker_current", 'a"b')
    assert config.load().speaker_current == 'a"b'


def test_set_writes_applies_and_refuses_bad_values(file):
    settings = Settings(Config(), Scheduler(), ["sohee", "eric"], config.load)
    reply = settings.set("speaker_background", "sohee")
    assert reply["ok"] and reply["current"]["speaker_background"] == "sohee"
    assert config.load().speaker_background == "sohee"
    assert not settings.set("speaker_current", "nobody")["ok"]
    assert not settings.set("port", 1)["ok"]
    assert not settings.set("speed", 9.0)["ok"]
    assert "speaker_current" not in file.read_text()


def test_a_new_voice_is_written_with_its_own_speakers_and_needs_a_restart(file, monkeypatch):
    from ttsd import voices

    monkeypatch.setattr(voices, "available", lambda _: ["qwen3-mlx", "ming"])
    settings = Settings(Config(), Scheduler(), ["sohee", "eric"], config.load)
    reply = settings.set("voice", "ming")
    assert reply["ok"] and reply["restart"]
    saved = config.load()
    assert (saved.voice, saved.speaker_current, saved.speaker_background) == ("ming", "us_emma", "uk_george")
    assert (saved.speed, saved.speed_background) == (1.0, 1.0)
    assert not settings.set("voice", "kokoro")["ok"]


def test_infinite_numbers_are_refused(file):
    settings = Settings(Config(), Scheduler(), ["sohee"], config.load)
    assert not settings.set("gain", float("inf"))["ok"]
    assert not settings.set("speed", float("nan"))["ok"]
