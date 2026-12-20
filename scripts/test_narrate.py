r"""Sends a marked-up script to the running server's /narrate endpoint and saves the WAV.

Start the app first (start.bat), then, from the project folder:
    python scripts\test_narrate.py                              (uses scripts\example_film_script.txt)
    python scripts\test_narrate.py my_script.txt am_adam
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

script_path = Path(sys.argv[1] if len(sys.argv) > 1 else "scripts/example_film_script.txt")
voice = sys.argv[2] if len(sys.argv) > 2 else "am_adam"
body = json.dumps({"script": script_path.read_text(encoding="utf-8"), "voice": voice}).encode()
request = urllib.request.Request("http://127.0.0.1:8000/narrate", data=body, headers={"Content-Type": "application/json"})

print(f"Sending {script_path} ({len(body)} bytes) with voice {voice} ...", flush=True)
t0 = time.time()
try:
    with urllib.request.urlopen(request, timeout=600) as response:
        wav = response.read()
        seconds = response.headers["X-Audio-Seconds"]
except urllib.error.HTTPError as e:
    sys.exit(f"The server refused it ({e.code}): {json.loads(e.read())['detail']}")
except urllib.error.URLError:
    sys.exit("Cannot reach http://127.0.0.1:8000 . Is Phonara running (start.bat)?")

out = Path("outputs") / f"narrate_test_{voice}.wav"
out.write_bytes(wav)
print(f"Saved {out} - {seconds} s of audio, {len(wav) / 1e6:.1f} MB, took {time.time() - t0:.0f} s")
