r"""Tests the running backend (start it first). Uses only the standard library.
Run:  .venv\Scripts\python.exe scripts\test_api.py
"""
import json
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent.parent / "outputs"


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


s, _, b = call("GET", "/health")
check("GET /health", s == 200 and json.loads(b)["status"] == "ok", b.decode())

s, _, b = call("GET", "/voices")
check("GET /voices", s == 200 and len(json.loads(b)) >= 5, f"{len(json.loads(b))} voices")

t0 = time.perf_counter()
s, h, b = call("POST", "/tts", {"text": "Hello from Phonara. This is a test of the local speech API.",
                                "voice": "af_heart", "speed": 1.0})
dt = time.perf_counter() - t0
path = OUT / "api_test.wav"
path.write_bytes(b)
with wave.open(str(path)) as w:
    secs = w.getnframes() / w.getframerate()
    rate, ch = w.getframerate(), w.getnchannels()
check("POST /tts returns WAV", s == 200 and b[:4] == b"RIFF" and rate == 24000 and ch == 1,
      f"{secs:.1f}s audio in {dt:.1f}s ({secs / dt:.2f}x realtime)")

s, _, b = call("POST", "/tts", {"text": "British voice test.", "voice": "bf_emma"})
check("British voice (lazy load)", s == 200 and b[:4] == b"RIFF")

s, _, b = call("POST", "/tts", {"text": "x", "voice": "nope"})
check("Unknown voice rejected (422)", s == 422)

s, _, b = call("POST", "/tts", {"text": "   ", "voice": "af_heart"})
check("Blank text rejected (422)", s == 422)

s, _, b = call("POST", "/tts", {"text": "a" * 6000, "voice": "af_heart"})
check("Too-long text rejected (422)", s == 422)

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
print("Listen to:", path)
