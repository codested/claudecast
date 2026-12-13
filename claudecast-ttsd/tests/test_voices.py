import pytest

from ttsd import voices
from ttsd.config import Config


def test_unknown_voice_says_which_ones_exist():
    with pytest.raises(SystemExit, match="qwen3-mlx, ming, kokoro"):
        voices.load(Config(voice="espeak"))


def test_kokoro_without_its_files_points_to_install(tmp_path):
    pytest.importorskip("kokoro_onnx")
    with pytest.raises(SystemExit, match="install.sh"):
        voices.load(Config(voice="kokoro", kokoro_dir=str(tmp_path)))


def test_ming_gives_each_mood_its_nearest_emotion_and_the_voice_its_spelling():
    from ttsd.voices.ming import Ming

    calls = []

    class Model:
        def generate(self, **kw):
            calls.append(kw)
            yield type("R", (), {"audio": [0.0, 0.1]})()

    config = Config(voice="ming", language="German")
    ming = Ming.__new__(Ming)
    ming.model, ming.lang_code = Model(), "de"
    ming.caption = lambda ip, emotion: f"{ip}/{emotion}"
    ming.mood_of = {text: name for name, text in config.moods.items()}
    list(ming.generate("Done.", "uk_george", config.moods["pleased"]))
    list(ming.generate("Hmm.", "nobody", config.moods["thinking"]))
    assert [c["instruct"] for c in calls] == ["UK_George/高兴", "US_Emma/中性"]
    assert calls[0]["lang_code"] == "de"


def test_a_model_that_is_not_downloaded_is_not_offered(monkeypatch):
    pytest.importorskip("mlx_audio")
    import huggingface_hub

    monkeypatch.setattr(huggingface_hub, "try_to_load_from_cache", lambda repo, _: "/x" if "Qwen3" in repo else None)
    assert "ming" not in voices.available(Config())
    assert "qwen3-mlx" in voices.available(Config())
