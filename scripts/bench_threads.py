r"""Find the fastest PyTorch CPU thread count for Kokoro on this PC.
Run from the project root:  .venv\Scripts\python.exe scripts\bench_threads.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import torch  # noqa: E402

from backend.engine import KokoroEngine  # noqa: E402

TEXT = ("Phonara turns written text into natural sounding speech. "
        "It runs entirely on this computer, with no cloud and no subscription.")

eng = KokoroEngine()
eng.load()
eng.synth("Warm up.", "af_heart", 1.0)  # warm-up at the default thread count

print(f"{'threads':>7} {'seconds':>8} {'audio_s':>8} {'x realtime':>11}")
results = []
for n in (4, 6, 8, 10, 12, 16):
    torch.set_num_threads(n)
    times = []
    for _ in range(2):
        t0 = time.perf_counter()
        wav = eng.synth(TEXT, "af_heart", 1.0)
        times.append(time.perf_counter() - t0)
    best = min(times)
    dur = len(wav) / 24000
    results.append((dur / best, n))
    print(f"{n:>7} {best:>8.1f} {dur:>8.1f} {dur / best:>10.2f}x", flush=True)

best_rt, best_n = max(results)
print(f"\nFastest: {best_n} threads ({best_rt:.2f}x realtime)")
print(f"To use it:  $env:LVAI_THREADS = '{best_n}'   (before starting the server)")
