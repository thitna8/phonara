"""Central settings. Importing this module first keeps all model downloads inside the project."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path) -> None:
    """Read KEY=VALUE lines from a .env file into os.environ. Real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key:
            os.environ.setdefault(key, value)


load_dotenv(ROOT / ".env")

# Keep Hugging Face downloads inside the project (models/hf)
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

FRONTEND_DIST = ROOT / "frontend" / "dist"  # built UI (npm run build), served by the backend if present
OUTPUT_DIR = ROOT / "outputs"
LOG_DIR = Path(os.environ.get("LVAI_LOG_DIR", str(ROOT / "logs")))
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
# Free the F5 model (about 1.4 GB of RAM) after this many idle seconds. 0 keeps it loaded forever.
F5_IDLE_SECONDS = int(os.environ.get("LVAI_F5_IDLE_SECONDS", "600"))
CLONE_DEFAULT_STEPS = 8      # benchmarked: 8 steps + guidance off = fastest usable setting on this CPU
CLONE_DEFAULT_CFG = 0.0
CLONE_CHUNK_CHARS = 150      # text is split into sentence groups of about this size and generated one by one
REF_MIN_SECONDS = 2.0
REF_MIN_PEAK = 0.01          # a reference whose loudest moment is below 1% of full scale counts as silent
REF_MAX_SECONDS = 12.0       # F5-TTS clips longer references itself, which would break the transcript match
