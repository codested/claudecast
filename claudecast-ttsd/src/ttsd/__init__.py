import logging
import threading

from . import config, platform, voices, watch
from .engine import Engine
from .scheduler import Scheduler
from .server import make_server
from .settings import Settings


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = config.load()
    host = platform.current()
    scheduler = Scheduler(cfg.background_max_sentences, cfg.background_max_words)
    scheduler.background = cfg.background
    voice = voices.load(cfg)
    engine = Engine(cfg, scheduler, voice, host.music(cfg.duck_apps, cfg.duck_level))
    engine.warm_up()
    engine.start()
    watch.idle(host, scheduler, cfg.away_after_seconds)
    watch.front(host, scheduler, cfg.focus_apps, engine.interrupt)
    server = make_server(cfg.host, cfg.port, scheduler, engine, host, cfg.focus_apps, Settings(cfg, scheduler, voice.speakers, config.load))
    threading.Thread(target=server.serve_forever, name="http", daemon=True).start()
    on_state = host.media_keys(engine.toggle, cfg.duck_apps)
    if on_state is not None:
        engine.on_state = on_state
    host.run()
