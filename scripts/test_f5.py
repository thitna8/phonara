r"""First F5-TTS voice-cloning test (CPU). Uses the sample reference clip that ships with F5-TTS.
Run from the project root:  .venv\Scripts\python.exe scripts\test_f5.py
First run downloads the F5-TTS model (about 1.3 GB) and the Vocos vocoder into models\f5.
"""
import sys
import time
from importlib.resources import files
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import config  # noqa: E402  (sets HF_HOME inside the project)

import psutil  # noqa: E402
import torch  # noqa: E402

from backend import audio_compat  # noqa: E402

audio_compat.install()  # soundfile loader instead of torchcodec (no FFmpeg DLLs needed)
torch.set_num_threads(config.NUM_THREADS)
proc = psutil.Process()


def rss():
    return proc.memory_info().rss / 1024**3


REF_AUDIO = str(files("f5_tts").joinpath("infer/examples/basic/basic_ref_en.wav"))
REF_TEXT = "Some call me nature, others call me mother nature."
GEN_TEXT = "Hello! This is Phonara, cloning a voice entirely on your own computer."

t0 = time.perf_counter()
from f5_tts.api import F5TTS  # noqa: E402

print(f"imports:     {time.perf_counter() - t0:6.1f}s   RAM {rss():.2f} GB", flush=True)

t0 = time.perf_counter()
f5 = F5TTS(model="F5TTS_v1_Base", device="cpu", hf_cache_dir=str(ROOT / "models" / "f5"))
print(f"model load:  {time.perf_counter() - t0:6.1f}s   RAM {rss():.2f} GB", flush=True)

runs = [("nfe16 warm-up", 16, None), ("nfe16", 16, "f5_test_nfe16.wav"), ("nfe32", 32, "f5_test_nfe32.wav")]
for label, nfe, out in runs:
    t0 = time.perf_counter()
    wav, sr, _ = f5.infer(
        ref_file=REF_AUDIO,
        ref_text=REF_TEXT,
        gen_text=GEN_TEXT,
        nfe_step=nfe,
        file_wave=str(config.OUTPUT_DIR / out) if out else None,
        seed=42,
    )
    dt = time.perf_counter() - t0
    dur = len(wav) / sr
    print(f"{label:14s} {dt:6.1f}s for {dur:4.1f}s audio  ({dur / dt:4.2f}x realtime)   RAM {rss():.2f} GB", flush=True)

print("Saved: outputs\\f5_test_nfe16.wav and outputs\\f5_test_nfe32.wav")
