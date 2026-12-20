"""The styled-script API: /delivery, /script/parse, /narrate and styled clone jobs."""
import io

import pytest
import soundfile as sf

from backend import delivery as dv
from tests.conftest import SR, add_voice, wait_for_job

FILM = "[deep-mysterious]Open the door. Step inside.[/] [slow-deliberate]Then wait.[/]"


def audio_seconds(response):
    data, sr = sf.read(io.BytesIO(response.content))
    assert sr == SR
    return len(data) / sr


# --- GET /delivery ---------------------------------------------------------------------------------

def test_delivery_lists_each_engine_with_its_controls_and_styles(env):
    body = env.client.get("/delivery").json()
    assert set(body["engines"]) == {"kokoro", "f5"}
    kokoro = body["engines"]["kokoro"]
    assert kokoro["controls"] == sorted(dv.LIMITS)
    assert [s["name"] for s in kokoro["styles"]] == [s.name for s in dv.STYLES]
    ominous = next(s for s in kokoro["styles"] if s["id"] == "low-ominous")
    assert ominous["effect"]["pitch"] == -4.0 and "excited" in ominous["conflicts"]
    assert body["pace"] == {"min": 0.5, "max": 1.5}


def test_delivery_only_offers_styles_an_engine_can_do(env, monkeypatch):
    monkeypatch.setitem(dv.ENGINE_CONTROLS, "f5", frozenset({"speed", "pause"}))
    f5 = env.client.get("/delivery").json()["engines"]["f5"]
    assert f5["controls"] == ["pause", "speed"]
    assert {s["id"] for s in f5["styles"]} == {"slow-deliberate", "conversational"}


# --- POST /script/parse ----------------------------------------------------------------------------

def test_parse_reports_sections_with_offsets_and_deliveries(env):
    body = env.client.post("/script/parse", json={"script": FILM}).json()
    assert body["ok"] and body["sentences"] == 3
    first, second = body["sections"]
    assert first["styles"] == ["deep-mysterious"] and first["tagged"]
    assert FILM[first["start"]:first["end"]] == first["text"]
    assert first["delivery"]["pitch"] == -3.0
    assert second["delivery"]["speed"] == pytest.approx(0.8)


def test_parse_applies_the_default_to_untagged_text(env):
    body = env.client.post("/script/parse", json={"script": "Plain words.", "styles": ["sad"], "pace": 0.9}).json()
    (sec,) = body["sections"]
    assert sec["styles"] == ["sad"] and not sec["tagged"] and sec["pace"] == 0.9


def test_parse_reports_mistakes_without_failing_the_request(env):
    r = env.client.post("/script/parse", json={"script": "fine\n[nonsense]x[/]"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and body["error"]["line"] == 2 and "nonsense" in body["error"]["message"]


def test_parse_reports_clashing_default_styles(env):
    body = env.client.post("/script/parse", json={"script": "Hi.", "styles": ["whispering", "excited"]}).json()
    assert body["ok"] is False and "cannot be combined" in body["error"]["message"]
    assert "line" not in body["error"]["message"]


def test_parse_accepts_an_empty_script_and_rejects_an_unknown_engine(env):
    assert env.client.post("/script/parse", json={"script": ""}).json() == {"ok": True, "sections": [], "sentences": 0}
    assert env.client.post("/script/parse", json={"script": "x", "engine": "nope"}).status_code == 422


# --- POST /narrate ---------------------------------------------------------------------------------

def test_narrate_returns_a_wav_and_keeps_a_copy(env):
    r = env.client.post("/narrate", json={"script": "One. Two."})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert "narration_" in r.headers["content-disposition"]
    assert any(p.name.startswith("narration_") for p in env.outputs.iterdir())
    # two half-second sentences with the neutral gap between them
    assert audio_seconds(r) == pytest.approx(0.5 + dv.SENTENCE_GAP_SECONDS + 0.5, abs=0.01)
    assert float(r.headers["X-Audio-Seconds"]) == pytest.approx(1.2, abs=0.01)


def test_narrate_speaks_each_sentence_with_its_sections_pace(env):
    r = env.client.post("/narrate", json={"script": "Fast one. [slow-deliberate]Slow one.[/]", "voice": "am_adam"})
    assert r.status_code == 200
    assert env.kokoro.calls == [("Fast one.", "am_adam", 1.0), ("Slow one.", "am_adam", pytest.approx(0.8))]


def test_narrate_pauses_follow_the_style(env):
    plain = env.client.post("/narrate", json={"script": "One. Two."})
    slow = env.client.post("/narrate", json={"script": "[slow-deliberate]One. Two.[/]"})
    assert audio_seconds(slow) - audio_seconds(plain) == pytest.approx(dv.SENTENCE_GAP_SECONDS * 0.6, abs=0.01)


def test_narrate_deeper_voice_asks_the_model_for_faster_speech(env):
    env.client.post("/narrate", json={"script": "[low-ominous]Dark words.[/]"})
    (_, _, speed) = env.kokoro.calls[0]
    assert speed > dv.combine(["low-ominous"]).speed


def test_narrate_default_styles_apply_to_untagged_text(env):
    env.client.post("/narrate", json={"script": "Plain words.", "styles": ["slow-deliberate"], "pace": 0.9})
    assert env.kokoro.calls[0][2] == pytest.approx(0.8 * 0.9)


def test_narrate_never_asks_the_model_for_less_than_its_minimum_speed(env):
    env.client.post("/narrate", json={"script": "Plain words.", "styles": ["slow-deliberate"], "pace": 0.5})
    assert env.kokoro.calls[0][2] == 0.5


def test_narrate_text_without_tags_behaves_like_plain_speech(env):
    env.client.post("/narrate", json={"script": "Just words."})
    assert env.kokoro.calls == [("Just words.", "af_heart", 1.0)]


@pytest.mark.parametrize("body, message", [
    ({"script": "[nonsense]x[/]"}, "Unknown style"),
    ({"script": "[sad]never closed"}, "never closed"),
    ({"script": "[whispering+excited]x[/]"}, "cannot be combined"),
    ({"script": "Hi.", "styles": ["angry", "sad"]}, "cannot be combined"),
    ({"script": "[sad] [/]"}, "no text to speak"),
    ({"script": "NOAUDIO"}, "No audio was produced"),
    ({"script": "Hi.", "voice": "nobody"}, "Unknown voice"),
])
def test_narrate_rejects_bad_input_with_a_clear_message(env, body, message):
    r = env.client.post("/narrate", json=body)
    assert r.status_code == 422 and message in r.json()["detail"]


def test_narrate_validates_ranges(env):
    assert env.client.post("/narrate", json={"script": "Hi.", "pace": 3}).status_code == 422
    assert env.client.post("/narrate", json={"script": "Hi.", "intensity": 2}).status_code == 422
    assert env.client.post("/narrate", json={"script": ""}).status_code == 422


def test_tts_is_unchanged_and_still_reads_brackets_literally(env):
    r = env.client.post("/tts", json={"text": "[sad]Hi.[/]"})
    assert r.status_code == 200 and env.kokoro.calls == [("[sad]Hi.[/]", "af_heart", 1.0)]
    assert "tts_" in r.headers["content-disposition"]


# --- styled clone jobs -----------------------------------------------------------------------------

def make_job(env, **body):
    voice = add_voice(env.client).json()["id"]
    r = env.client.post("/clone/jobs", json={"voice_id": voice, **body})
    return r


def test_clone_job_with_tags_speaks_each_sentence_in_its_style(env):
    r = make_job(env, text=FILM, speed=1.0, seed=10)
    assert r.status_code == 202
    job = wait_for_job(env.client, r.json()["id"])
    assert job["status"] == "done", job
    assert [c["text"] for c in env.f5.calls] == ["Open the door.", "Step inside.", "Then wait."]
    assert env.f5.calls[2]["speed"] == pytest.approx(0.8)
    assert env.f5.calls[0]["speed"] > dv.combine(["deep-mysterious"]).speed  # pitch compensation
    assert [c["seed"] for c in env.f5.calls] == [10, 1010, 2010]
    assert job["chunks_done"] == job["chunks_total"] == 3
    assert job["delivery"] == {"styles": [], "intensity": 1.0, "pace": 1.0}


def test_clone_job_default_styles_and_speed_multiply(env):
    r = make_job(env, text="One line here.", styles=["slow-deliberate"], speed=1.5)
    wait_for_job(env.client, r.json()["id"])
    assert env.f5.calls[0]["speed"] == pytest.approx(0.8 * 1.5)


def test_clone_job_speed_is_clamped_to_what_the_model_accepts(env):
    r = make_job(env, text="[conversational]Quick one.[/]", speed=2.0)
    wait_for_job(env.client, r.json()["id"])
    assert env.f5.calls[0]["speed"] == 2.0


def test_clone_job_without_styles_still_sends_the_whole_text_at_once(env):
    r = make_job(env, text="First. Second. Third.", speed=1.2)
    wait_for_job(env.client, r.json()["id"])
    assert [c["text"] for c in env.f5.calls] == ["First. Second. Third."]
    assert env.f5.calls[0]["speed"] == 1.2


@pytest.mark.parametrize("body, message", [
    ({"text": "[nonsense]x[/]"}, "Unknown style"),
    ({"text": "[sad]open"}, "never closed"),
    ({"text": "Hi.", "styles": ["angry", "sad"]}, "cannot be combined"),
])
def test_clone_job_rejects_bad_markup_up_front(env, body, message):
    r = make_job(env, **body)
    assert r.status_code == 422 and message in r.json()["detail"]
    assert env.f5.calls == []


# --- engines that lack a control ------------------------------------------------------------------

def test_narrate_ignores_controls_kokoro_cannot_do(env, monkeypatch):
    monkeypatch.setitem(dv.ENGINE_CONTROLS, "kokoro", frozenset({"speed", "pause"}))
    env.client.post("/narrate", json={"script": "[low-ominous]Dark words.[/]"})
    assert env.kokoro.calls[0][2] == pytest.approx(0.85)  # no pitch control, so no pitch compensation either


def test_parse_shows_only_the_controls_the_engine_supports(env, monkeypatch):
    monkeypatch.setitem(dv.ENGINE_CONTROLS, "f5", frozenset({"speed", "pause"}))
    script = "[low-ominous]Dark words.[/]"
    def delivery_for(engine):
        body = env.client.post("/script/parse", json={"script": script, "engine": engine}).json()
        return body["sections"][0]["delivery"]

    f5, kokoro = delivery_for("f5"), delivery_for("kokoro")
    assert f5["pitch"] == 0.0 and f5["gain_db"] == 0.0 and f5["speed"] == pytest.approx(0.85)
    assert kokoro["pitch"] == -4.0


def test_clone_job_ignores_controls_f5_cannot_do(env, monkeypatch):
    monkeypatch.setitem(dv.ENGINE_CONTROLS, "f5", frozenset({"speed", "pause"}))
    r = make_job(env, text="[low-ominous]Dark words here.[/]")
    wait_for_job(env.client, r.json()["id"])
    assert env.f5.calls[0]["speed"] == pytest.approx(0.85)
