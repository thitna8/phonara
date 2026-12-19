r"""End-to-end test of voice cloning against the RUNNING server (start it first). Standard library only.
Uses the sample reference clip that ships with F5-TTS. Takes about 1 to 3 minutes (first call loads the model).
Run:  .venv\Scripts\python.exe scripts\test_clone_api.py
"""
import json
import time
import urllib.error
import urllib.request
import uuid
import wave
from importlib.resources import files
from pathlib import Path

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parent.parent / "outputs"
REF = Path(str(files("f5_tts").joinpath("infer/examples/basic/basic_ref_en.wav")))
REF_TEXT = "Some call me nature, others call me mother nature."


def call(method, path, body=None, raw=None, headers=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = dict(headers or {})
    if body is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def multipart(fields, file_field, filename, file_bytes):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
                  "Content-Type: audio/wav\r\n\r\n").encode() + file_bytes + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"}


ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}", flush=True)


s, b = call("GET", "/health")
check("server is up", s == 200 and json.loads(b)["status"] == "ok", b.decode())

body, hdr = multipart({"name": "Test clone", "ref_text": REF_TEXT}, "audio", "ref.wav", REF.read_bytes())
s, b = call("POST", "/clone/voices", raw=body, headers=hdr)
voice = json.loads(b)
check("upload reference clip", s == 201, f"-> id {voice.get('id')} ({voice.get('duration')}s)")

s, b = call("POST", "/clone/jobs", body={"voice_id": voice["id"], "text": "Testing the voice cloning feature."})
job = json.loads(b)
check("job accepted", s == 202, f"job {job['id']} (steps={job['nfe_step']}, guidance={job['cfg_strength']})")

t0 = time.perf_counter()
last = None
while True:
    s, b = call("GET", f"/clone/jobs/{job['id']}")
    job = json.loads(b)
    line = f"  {job['status']:8s} chunk {job['chunks_done']}/{job['chunks_total']}  {job['elapsed_seconds']}s"
    if line != last:
        print(line, flush=True)
        last = line
    if job["status"] in ("done", "error"):
        break
    time.sleep(3)
check("job finished", job["status"] == "done", job.get("error") or f"{job['audio_seconds']}s audio in {job['elapsed_seconds']}s")

if job["status"] == "done":
    s, b = call("GET", f"/clone/jobs/{job['id']}/audio")
    path = OUT / "clone_api_test.wav"
    path.write_bytes(b)
    with wave.open(str(path)) as w:
        secs = w.getnframes() / w.getframerate()
    check("downloaded WAV", s == 200 and b[:4] == b"RIFF" and secs > 1, f"{secs:.1f}s audio -> {path}")

s, _ = call("DELETE", f"/clone/voices/{voice['id']}")
check("cleanup: delete test voice", s == 200)
print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
