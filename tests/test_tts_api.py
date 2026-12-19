"""Text-to-speech endpoints: /health, /voices and /tts."""
from backend import config


def test_health_reports_ready_state(env):
    body = env.client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model"] == "Kokoro-82M"
    assert body["device"] == "cpu"
    assert body["max_chars"] == config.MAX_CHARS
    assert body["clone_max_chars"] == config.CLONE_MAX_CHARS
    assert body["clone_model_loaded"] is False


def test_voices_lists_every_preset(env):
    voices = env.client.get("/voices").json()
    ids = {v["id"] for v in voices}
    assert len(voices) == 11
    assert {"af_heart", "am_adam", "bf_emma", "bm_lewis"} <= ids
    by_id = {v["id"]: v for v in voices}
    assert by_id["af_heart"]["language"] == "en-US"
    assert by_id["bf_emma"]["language"] == "en-GB"


def test_tts_returns_a_wav_and_saves_a_copy(env):
    r = env.client.post("/tts", json={"text": "Hello there", "voice": "am_adam", "speed": 1.2})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert r.content[:4] == b"RIFF"
    assert r.headers["x-audio-seconds"] == "0.50"
    assert float(r.headers["x-generation-seconds"]) >= 0
    disposition = r.headers["content-disposition"]
    assert "attachment" in disposition and "am_adam" in disposition and "hello_there" in disposition
    saved = list(env.outputs.glob("tts_*.wav"))
    assert len(saved) == 1 and saved[0].read_bytes() == r.content
    assert env.kokoro.calls == [("Hello there", "am_adam", 1.2)]


def test_tts_uses_default_voice_and_speed(env):
    assert env.client.post("/tts", json={"text": "Hi"}).status_code == 200
    assert env.kokoro.calls == [("Hi", "af_heart", 1.0)]


def test_tts_trims_whitespace_around_text(env):
    env.client.post("/tts", json={"text": "  padded  "})
    assert env.kokoro.calls[0][0] == "padded"


def test_tts_rejects_unknown_voice(env):
    r = env.client.post("/tts", json={"text": "Hi", "voice": "nobody"})
    assert r.status_code == 422
    assert "Unknown voice" in r.json()["detail"]


def test_tts_rejects_blank_and_empty_text(env):
    assert env.client.post("/tts", json={"text": "   "}).status_code == 422
    assert env.client.post("/tts", json={"text": ""}).status_code == 422
    assert env.kokoro.calls == []


def test_tts_rejects_text_over_the_limit(env):
    r = env.client.post("/tts", json={"text": "a" * (config.MAX_CHARS + 1)})
    assert r.status_code == 422


def test_tts_rejects_speed_out_of_range(env):
    assert env.client.post("/tts", json={"text": "Hi", "speed": 0.1}).status_code == 422
    assert env.client.post("/tts", json={"text": "Hi", "speed": 3}).status_code == 422


def test_tts_reports_when_no_audio_is_produced(env):
    r = env.client.post("/tts", json={"text": "NOAUDIO"})
    assert r.status_code == 422
    assert "No audio" in r.json()["detail"]
    assert list(env.outputs.glob("*.wav")) == []


def test_cors_allows_the_dev_frontend_only(env):
    allowed = env.client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = env.client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers
