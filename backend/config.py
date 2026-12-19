"""Central settings. Importing this module first keeps all model downloads inside the project."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Keep Hugging Face downloads inside the project (models/hf)
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

OUTPUT_DIR = ROOT / "outputs"
VOICES_DIR = ROOT / "voices"
OUTPUT_DIR.mkdir(exist_ok=True)
VOICES_DIR.mkdir(exist_ok=True)

SAMPLE_RATE = 24000
MAX_CHARS = int(os.environ.get("LVAI_MAX_CHARS", "5000"))
# CPU threads for PyTorch. 8 is a starting guess; scripts/bench_threads.py finds the best value.
NUM_THREADS = int(os.environ.get("LVAI_THREADS", "8"))

# --- Voice cloning (F5-TTS, CPU) ---
F5_THREADS = int(os.environ.get("LVAI_F5_THREADS", "8"))
CLONE_MAX_CHARS = int(os.environ.get("LVAI_CLONE_MAX_CHARS", "1000"))
CLONE_DEFAULT_STEPS = 8      # benchmarked: 8 steps + guidance off = fastest usable setting on this CPU
CLONE_DEFAULT_CFG = 0.0
CLONE_CHUNK_CHARS = 150      # text is split into sentence groups of about this size and generated one by one
REF_MIN_SECONDS = 2.0
REF_MAX_SECONDS = 12.0       # F5-TTS clips longer references itself, which would break the transcript match
