"""Log files and what gets logged."""
import logging

from backend import logging_setup
from tests.conftest import add_voice, wait_for_job


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def capture_logs(monkeypatch):
    handler = Capture()
    logger = logging.getLogger("phonara")
    logger.addHandler(handler)
    monkeypatch.setattr(handler, "close", lambda: None)
    return handler, lambda: logger.removeHandler(handler)


def test_setup_writes_a_rotating_log_file(tmp_path):
    name = "phonara_test_setup"
    logger = logging.getLogger(name)
    logger.handlers.clear()
    logger.__dict__.pop("_phonara_ready", None)
    original = logging_setup.LOGGER_NAME
    logging_setup.LOGGER_NAME = name
    try:
        logging_setup.setup_logging(tmp_path / "logs")
        logging_setup.setup_logging(tmp_path / "logs")  # a second call must not add handlers
        assert len(logger.handlers) == 2  # console + file
        logger.info("hello log")
        for h in logger.handlers:
            h.flush()
    finally:
        logging_setup.LOGGER_NAME = original
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)
    assert "hello log" in (tmp_path / "logs" / "phonara.log").read_text(encoding="utf-8")


def test_unwritable_log_folder_falls_back_to_console(tmp_path):
    name = "phonara_test_fallback"
    logger = logging.getLogger(name)
    logger.handlers.clear()
    original = logging_setup.LOGGER_NAME
    logging_setup.LOGGER_NAME = name
    blocker = tmp_path / "file"
    blocker.write_text("not a folder")
    try:
        logging_setup.setup_logging(blocker / "logs")  # cannot create a folder inside a file
        assert len(logger.handlers) == 1
    finally:
        logging_setup.LOGGER_NAME = original
        logger.handlers.clear()


def test_tts_and_failed_requests_are_logged(env, monkeypatch):
    handler, cleanup = capture_logs(monkeypatch)
    try:
        env.client.post("/tts", json={"text": "Hello there"})
        env.client.post("/tts", json={"text": "Hi", "voice": "nope"})
        env.client.get("/health")
    finally:
        cleanup()
    text = "\n".join(handler.lines)
    assert "tts: voice=af_heart, 11 chars" in text
    assert "POST /tts -> 200" in text
    assert "POST /tts -> 422" in text
    assert "/health" not in text  # polling stays quiet


def test_clone_job_lifecycle_is_logged(env, monkeypatch):
    handler, cleanup = capture_logs(monkeypatch)
    try:
        voice = add_voice(env.client).json()
        ok = env.client.post("/clone/jobs", json={"voice_id": voice["id"], "text": "Hello"}).json()
        wait_for_job(env.client, ok["id"])
        bad = env.client.post("/clone/jobs", json={"voice_id": voice["id"], "text": "BOOM"}).json()
        wait_for_job(env.client, bad["id"])
    finally:
        cleanup()
    text = "\n".join(handler.lines)
    assert f"Job {ok['id'][:6]} started" in text
    assert f"Job {ok['id'][:6]} done" in text
    assert f"Job {bad['id'][:6]} failed: RuntimeError: boom" in text
