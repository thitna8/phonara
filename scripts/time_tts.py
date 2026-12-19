r"""Times repeated /tts calls against the running server, to see steady-state speed.
Run:  .venv\Scripts\python.exe scripts\time_tts.py
"""
import json
import urllib.request

URL = "http://127.0.0.1:8000/tts"
SHORT = "Hello from Phonara. This is a test of the local speech API."
LONG = ("Phonara turns written text into natural sounding speech. "
        "It runs entirely on this computer, with no cloud and no subscription. "
        "You can pick a voice, change the speed, and download the result as a WAV file.")

print(f"{'run':<12}{'audio_s':>8}{'gen_s':>8}{'x realtime':>12}")
for label, text in [("short #1", SHORT), ("short #2", SHORT), ("short #3", SHORT),
                    ("long #1", LONG), ("long #2", LONG), ("long #3", LONG)]:
    req = urllib.request.Request(URL, data=json.dumps({"text": text, "voice": "af_heart"}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        r.read()
        a = float(r.headers["X-Audio-Seconds"])
        g = float(r.headers["X-Generation-Seconds"])
    print(f"{label:<12}{a:>8.1f}{g:>8.1f}{a / g:>11.2f}x", flush=True)
