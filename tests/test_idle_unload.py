"""Freeing the F5 model after it has been idle."""
import threading
import time

from backend.f5_engine import F5Engine, start_idle_unloader


def loaded_engine(last_used: float = 0.0) -> F5Engine:
    engine = F5Engine()
    engine._model = object()  # stands in for the 1.4 GB model
    engine._last_used = last_used
    return engine


def test_nothing_to_unload_when_not_loaded():
    assert F5Engine().unload_if_idle(60, now=1000) is False


def test_recently_used_model_stays_loaded():
    engine = loaded_engine(last_used=100)
    assert engine.unload_if_idle(60, now=150) is False
    assert engine.loaded


def test_idle_model_is_unloaded():
    engine = loaded_engine(last_used=100)
    assert engine.unload_if_idle(60, now=161) is True
    assert not engine.loaded


def test_zero_disables_unloading():
    engine = loaded_engine(last_used=0)
    assert engine.unload_if_idle(0, now=10**9) is False
    assert engine.loaded


def test_busy_engine_is_never_interrupted():
    engine = loaded_engine(last_used=0)
    with engine._lock:  # a clone job is generating
        assert engine.unload_if_idle(60, now=10**9) is False
    assert engine.loaded


def test_background_watcher_unloads_and_stops():
    engine = loaded_engine(last_used=time.monotonic() - 1000)
    stop = start_idle_unloader(engine, idle_seconds=60, interval=0.05)
    deadline = time.time() + 3
    while engine.loaded and time.time() < deadline:
        time.sleep(0.02)
    stop()
    assert not engine.loaded
    deadline = time.time() + 3
    while any(t.name == "f5-idle-unloader" for t in threading.enumerate()) and time.time() < deadline:
        time.sleep(0.02)
    assert not any(t.name == "f5-idle-unloader" for t in threading.enumerate())  # the watcher ended


def test_watcher_is_not_started_when_disabled():
    before = {t.ident for t in threading.enumerate()}
    start_idle_unloader(loaded_engine(), idle_seconds=0)()
    assert {t.ident for t in threading.enumerate()} == before
