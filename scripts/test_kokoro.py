import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import psutil

proc = psutil.Process()
def rss_gb():
    return proc.memory_info().rss / 1024**3

t0 = time.perf_counter()
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline

print(f"imports:      {time.perf_counter()-t0:5.1f}s   RAM {rss_gb():.2f} GB")

t0 = time.perf_counter()
pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
print(f"model load:   {time.perf_counter()-t0:5.1f}s   RAM {rss_gb():.2f} GB")

TEXT = ("Hello! This is Phonara, running entirely on your own computer. "
        "No subscriptions, no cloud, and no limits.")

def synth():
    chunks = []
    for _, _, audio in pipe(TEXT, voice="af_heart", speed=1.0):
        if audio is not None:
            chunks.append(audio.numpy() if hasattr(audio, "numpy") else np.asarray(audio))
    return np.concatenate(chunks)

for label in ("run 1 (warm-up)", "run 2"):
    t0 = time.perf_counter()
    wav = synth()
    dt = time.perf_counter() - t0
    dur = len(wav) / 24000
    print(f"{label:16s} {dt:5.1f}s for {dur:4.1f}s audio  (speed {dur/dt:4.1f}x realtime)   RAM {rss_gb():.2f} GB")

out = ROOT / "outputs" / "kokoro_test.wav"
sf.write(str(out), wav, 24000)
print("saved:", out, f"({out.stat().st_size/1024:.0f} KB)")
