"""Voice cloning endpoints: /clone/voices and /clone/jobs."""
import io

import numpy as np
import pytest
import soundfile as sf

from backend import clone_api, config
from tests.conftest import add_voice, wait_for_job, wav_bytes

# ---------- voices ----------

def test_no_voices_at_first(env):
    assert env.client.get("/clone/voices").json() == []


def test_upload_creates_a_voice(env):
    r = add_voice(env.client, name="Anna", ref_text="Hello there, this is a test.", seconds=3.0)
    assert r.status_code == 201
    meta = r.json()
    assert meta["name"] == "Anna" and meta["duration"] == 3.0
    assert meta["ref_text"] == "Hello there, this is a test."
    assert (env.voices / meta["id"] / "ref.wav").is_file()
    assert env.client.get("/clone/voices").json() == [meta]


def test_upload_converts_audio_to_mono_24k(env):
    import io

    import soundfile as sf

    meta = add_voice(env.client).json()
    data, sr = sf.read(io.BytesIO((env.voices / meta["id"] / "ref.wav").read_bytes()))
    assert sr == 24000 and data.ndim == 1


def test_wav_upload_needs_no_ffmpeg(env, monkeypatch):
    """WAV files are read directly, so a machine without ffmpeg can still add voices."""
    from pydub import AudioSegment

    monkeypatch.setattr(AudioSegment, "converter", "ffmpeg-is-not-installed")
    assert add_voice(env.client).status_code == 201


def test_audio_format_detection():
    assert clone_api._sniff_format(wav_bytes(1)) == "wav"
    assert clone_api._sniff_format(b"ID3\x03\x00\x00 mp3 data here") is None
    assert clone_api._sniff_format(b"") is None


def test_clip_shorter_than_minimum_is_rejected(env):
    r = add_voice(env.client, seconds=1.0)
    assert r.status_code == 422 and "at least" in r.json()["detail"]
    assert env.client.get("/clone/voices").json() == []


def test_clip_longer_than_maximum_is_rejected(env):
    r = add_voice(env.client, seconds=config.REF_MAX_SECONDS + 1)
    assert r.status_code == 422 and "at most" in r.json()["detail"]


def test_unreadable_audio_is_rejected(env):
    r = env.client.post("/clone/voices", data={"name": "Bad", "ref_text": "some words"},
                        files={"audio": ("x.wav", b"this is not audio", "audio/wav")})
    assert r.status_code == 422 and "Could not read" in r.json()["detail"]


def test_oversized_upload_is_rejected(env, monkeypatch):
    monkeypatch.setattr(clone_api, "MAX_UPLOAD_BYTES", 1000)
    r = add_voice(env.client, seconds=3.0)  # a 3 s clip is far larger than 1000 bytes
    assert r.status_code == 413


@pytest.mark.parametrize("name,ref_text", [("", "some words"), ("x" * 41, "some words"),
                                           ("Anna", "hi"), ("Anna", "x" * 401)])
def test_name_and_transcript_are_validated(env, name, ref_text):
    r = env.client.post("/clone/voices", data={"name": name, "ref_text": ref_text},
                        files={"audio": ("ref.wav", wav_bytes(3), "audio/wav")})
    assert r.status_code == 422


def test_upload_requires_an_audio_file(env):
    r = env.client.post("/clone/voices", data={"name": "Anna", "ref_text": "some words"})
    assert r.status_code == 422


def test_delete_voice_then_404(env):
    voice_id = add_voice(env.client).json()["id"]
    assert env.client.delete(f"/clone/voices/{voice_id}").json() == {"deleted": voice_id}
    assert env.client.get("/clone/voices").json() == []
    assert env.client.delete(f"/clone/voices/{voice_id}").status_code == 404


def test_delete_cannot_escape_the_voices_folder(env):
    assert env.client.delete("/clone/voices/..%2F..%2Fetc").status_code == 404


# ---------- jobs ----------

def test_job_runs_to_completion_and_serves_audio(env):
    voice_id = add_voice(env.client).json()["id"]
    r = env.client.post("/clone/jobs", json={"voice_id": voice_id, "text": "Speak this sentence."})
    assert r.status_code == 202
    created = r.json()
    assert created["status"] in ("queued", "running", "done")
    assert "text" not in created and created["text_chars"] == len("Speak this sentence.")

    job = wait_for_job(env.client, created["id"])
    assert job["status"] == "done" and job["error"] is None
    assert job["chunks_done"] == job["chunks_total"] == 2
    assert job["audio_seconds"] == 1.0 and job["queue_position"] is None

    audio = env.client.get(f"/clone/jobs/{job['id']}/audio")
    assert audio.status_code == 200 and audio.content[:4] == b"RIFF"
    assert audio.headers["content-type"] == "audio/wav"
    assert [j["id"] for j in env.client.get("/clone/jobs").json()] == [job["id"]]


def test_job_uses_default_settings(env):
    voice_id = add_voice(env.client).json()["id"]
    job_id = env.client.post("/clone/jobs", json={"voice_id": voice_id, "text": "Hello"}).json()["id"]
    wait_for_job(env.client, job_id)
    call = env.f5.calls[0]
    assert (call["nfe_step"], call["cfg_strength"], call["speed"], call["seed"]) == (8, 0.0, 1.0, None)
    assert call["ref_text"] == "Hello there, this is a test."


def test_job_passes_custom_settings_to_the_engine(env):
    voice_id = add_voice(env.client).json()["id"]
    body = {"voice_id": voice_id, "text": "Hello", "nfe_step": 16, "cfg_strength": 2.0,
            "speed": 1.2, "seed": 5}
    wait_for_job(env.client, env.client.post("/clone/jobs", json=body).json()["id"])
    call = env.f5.calls[0]
    assert (call["nfe_step"], call["cfg_strength"], call["speed"], call["seed"]) == (16, 2.0, 1.2, 5)


def test_engine_failure_is_reported_on_the_job(env):
    voice_id = add_voice(env.client).json()["id"]
    job_id = env.client.post("/clone/jobs", json={"voice_id": voice_id, "text": "BOOM"}).json()["id"]
    job = wait_for_job(env.client, job_id)
    assert job["status"] == "error" and job["error"] == "RuntimeError: boom"
    r = env.client.get(f"/clone/jobs/{job_id}/audio")
    assert r.status_code == 409 and "error" in r.json()["detail"]


@pytest.mark.parametrize("text", ["NAN", "SILENCE"])
def test_unusable_audio_is_an_error_not_a_success(env, text):
    voice_id = add_voice(env.client).json()["id"]
    job_id = env.client.post("/clone/jobs", json={"voice_id": voice_id, "text": text}).json()["id"]
    job = wait_for_job(env.client, job_id)
    assert job["status"] == "error"
    assert "no usable audio" in job["error"] and "silent" in job["error"]
    assert list(env.outputs.glob("clone_*.wav")) == []  # no broken file is saved


def test_job_for_unknown_voice_is_404(env):
    r = env.client.post("/clone/jobs", json={"voice_id": "nobody-000000", "text": "Hello"})
    assert r.status_code == 404 and env.f5.calls == []


def test_job_with_blank_text_is_422(env):
    voice_id = add_voice(env.client).json()["id"]
    assert env.client.post("/clone/jobs", json={"voice_id": voice_id, "text": "   "}).status_code == 422


@pytest.mark.parametrize("extra", [
    {"text": "x" * (config.CLONE_MAX_CHARS + 1)},
    {"nfe_step": 3}, {"nfe_step": 33},
    {"cfg_strength": -1}, {"cfg_strength": 5},
    {"speed": 0.4}, {"speed": 2.5},
    {"seed": -1},
])
def test_job_settings_are_validated(env, extra):
    voice_id = add_voice(env.client).json()["id"]
    body = {"voice_id": voice_id, "text": "Hello", **extra}
    assert env.client.post("/clone/jobs", json=body).status_code == 422


def test_unknown_job_is_404_everywhere(env):
    assert env.client.get("/clone/jobs/nope").status_code == 404
    assert env.client.get("/clone/jobs/nope/audio").status_code == 404


def silent_wav(seconds=3.0, sr=24000):
    buf = io.BytesIO()
    sf.write(buf, np.zeros(int(seconds * sr), dtype=np.float32), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def test_silent_recording_is_rejected(env):
    r = env.client.post("/clone/voices", data={"name": "Quiet", "ref_text": "Hello there"},
                        files={"audio": ("ref.wav", silent_wav(), "audio/wav")})
    assert r.status_code == 422
    assert "silent" in r.json()["detail"]
    assert env.client.get("/clone/voices").json() == []  # nothing was saved


def test_quiet_but_real_speech_is_accepted(env):
    quiet = (0.05 * np.sin(2 * np.pi * 220 * np.arange(72000) / 24000)).astype(np.float32)  # 5% of full scale
    buf = io.BytesIO()
    sf.write(buf, quiet, 24000, format="WAV", subtype="PCM_16")
    r = env.client.post("/clone/voices", data={"name": "Soft", "ref_text": "Hello there"},
                        files={"audio": ("ref.wav", buf.getvalue(), "audio/wav")})
    assert r.status_code == 201
