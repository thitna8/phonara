"""Shared test setup.

The real engines need PyTorch and multi-gigabyte models. Tests swap them for tiny fakes so the
whole suite runs in seconds on any machine (and in CI) without downloading anything.
"""
import contextlib
import io
import os
import sys
import tempfile
import time
import types
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf


def _install_stub_modules() -> None:
    """Make `import torch` and `import kokoro` succeed without the real packages."""
    torch = types.ModuleType("torch")
    torch.set_num_threads = lambda n: None
    torch.get_num_threads = lambda: 4
    torch.inference_mode = lambda *a, **k: contextlib.nullcontext()
    kokoro = types.ModuleType("kokoro")
    kokoro.KModel = type("KModel", (), {})
    kokoro.KPipeline = type("KPipeline", (), {})
    sys.modules["torch"] = torch
    sys.modules["kokoro"] = kokoro


_install_stub_modules()
os.environ.setdefault("LVAI_LOG_DIR", tempfile.mkdtemp(prefix="phonara-test-logs-"))  # never write logs/ in the repo

from fastapi.testclient import TestClient  # noqa: E402

from backend import config  # noqa: E402

config.FRONTEND_DIST = config.ROOT / "no-frontend-in-tests"  # results must not depend on a local frontend build

from backend import clone_api, main  # noqa: E402
from backend.jobs import JobManager  # noqa: E402

SR = 24000


def tone(seconds: float, sr: int = SR) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    return (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def wav_bytes(seconds: float, sr: int = SR) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, tone(seconds, sr), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


class FakeKokoro:
    """Stands in for the Kokoro engine: half a second of tone per request."""

    loaded = True

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def load(self) -> None:
        pass

    def synth(self, text, voice, speed=1.0):
        self.calls.append((text, voice, speed))
        if text == "NOAUDIO":
            raise ValueError("No audio was produced for this text")
        return tone(0.5)


class FakeF5:
    """Stands in for the F5-TTS engine: one second of tone, reports two progress chunks."""

    loaded = False

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def unload_if_idle(self, idle_seconds, now=None):
        return False

    def synth(self, ref_wav, ref_text, text, nfe_step, cfg_strength, speed, seed=None, on_progress=None):
        self.calls.append(dict(ref_wav=ref_wav, ref_text=ref_text, text=text, nfe_step=nfe_step,
                               cfg_strength=cfg_strength, speed=speed, seed=seed))
        if on_progress:
            on_progress(0, 2)
            on_progress(1, 2)
            on_progress(2, 2)
        if text == "BOOM":
            raise RuntimeError("boom")
        if text == "NAN":  # what real F5-TTS returns when the reference clip is silent
            return np.full(SR, np.nan, dtype=np.float32), SR
        if text == "SILENCE":
            return np.zeros(SR, dtype=np.float32), SR
        return tone(1.0), SR


@pytest.fixture
def isolated_dirs(tmp_path, monkeypatch):
    """Point outputs/ and voices/ at a temporary folder so tests never touch real user data."""
    out, voices = tmp_path / "outputs", tmp_path / "voices"
    out.mkdir()
    voices.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "VOICES_DIR", voices)
    return SimpleNamespace(outputs=out, voices=voices)


@pytest.fixture
def env(isolated_dirs, monkeypatch):
    """A running app (lifespan included) with fake engines and a fresh job worker."""
    kokoro, f5 = FakeKokoro(), FakeF5()
    manager = JobManager(f5)
    monkeypatch.setattr(main, "engine", kokoro)
    monkeypatch.setattr(clone_api, "engine", f5)
    monkeypatch.setattr(clone_api, "jobs", manager)
    with TestClient(main.app) as client:
        assert kokoro.calls == [("Warm up.", "af_heart", 1.0)]  # the app warms the model up on startup
        kokoro.calls.clear()  # tests only see their own requests
        yield SimpleNamespace(client=client, kokoro=kokoro, f5=f5, jobs=manager,
                              outputs=isolated_dirs.outputs, voices=isolated_dirs.voices)


def add_voice(client, name="Test Voice", ref_text="Hello there, this is a test.", seconds=3.0):
    """Upload a reference clip through the API and return the response."""
    return client.post("/clone/voices", data={"name": name, "ref_text": ref_text},
                       files={"audio": ("ref.wav", wav_bytes(seconds), "audio/wav")})


def wait_for_job(client, job_id, timeout=5.0):
    """Poll a job until it finishes (done or error)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/clone/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish in time")
