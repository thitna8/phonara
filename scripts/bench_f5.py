r"""F5-TTS speed/quality sweep on CPU. Same text and seed every time, so the WAVs are comparable.
Run from the project root:  .venv\Scripts\python.exe scripts\bench_f5.py
Takes roughly 3-6 minutes. Listen to outputs\f5_bench_*.wav afterwards and pick the cheapest one that sounds good.
"""
import sys
import time
from importlib.resources import files
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import psutil  # noqa: E402
import torch  # noqa: E402

from backend import audio_compat, config  # noqa: E402

audio_compat.install()
torch.set_num_threads(config.NUM_THREADS)
proc = psutil.Process()

from f5_tts.api import F5TTS  # noqa: E402

REF_AUDIO = str(files("f5_tts").joinpath("infer/examples/basic/basic_ref_en.wav"))
REF_TEXT = "Some call me nature, others call me mother nature."
GEN_TEXT = "Hello! This is Phonara, cloning a voice entirely on your own computer."

# (nfe_step, cfg_strength). cfg_strength=0 skips the second "unconditional" pass: about half the compute per step.
CONFIGS = [(8, 2.0), (8, 0.0), (12, 0.0), (16, 0.0)]

quiet = lambda *a, **k: None  # noqa: E731
f5 = F5TTS(model="F5TTS_v1_Base", device="cpu", hf_cache_dir=str(ROOT / "models" / "f5"))
print(f"\nthreads={torch.get_num_threads()}  RAM after load {proc.memory_info().rss / 1024**3:.2f} GB\n", flush=True)

print(f"{'steps':>5} {'guidance':>9} {'seconds':>8} {'audio_s':>8} {'x realtime':>11}  file", flush=True)
for nfe, cfg in CONFIGS:
    name = f"f5_bench_n{nfe}_cfg{cfg:g}.wav"
    t0 = time.perf_counter()
    wav, sr, _ = f5.infer(ref_file=REF_AUDIO, ref_text=REF_TEXT, gen_text=GEN_TEXT, nfe_step=nfe,
                          cfg_strength=cfg, file_wave=str(config.OUTPUT_DIR / name), seed=42,
                          show_info=quiet)
    dt = time.perf_counter() - t0
    dur = len(wav) / sr
    print(f"{nfe:>5} {cfg:>9g} {dt:>8.1f} {dur:>8.1f} {dur / dt:>10.2f}x  {name}", flush=True)

print("\nDone. Reference for comparison: outputs\\f5_test_nfe16.wav (16 steps, guidance 2, took 88 s).")
