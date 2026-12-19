"""Kokoro TTS engine: one shared model, thread-safe, CPU only."""
import threading

from . import config  # noqa: F401  (must be imported before torch/kokoro: sets HF_HOME)

# isort: split
import numpy as np
import torch
from kokoro import KModel, KPipeline

REPO_ID = "hexgrad/Kokoro-82M"

# voice id -> (display name, language code)  a = American English, b = British English
VOICES = {
    "af_heart":    ("Heart (US female)", "a"),
    "af_bella":    ("Bella (US female)", "a"),
    "af_nicole":   ("Nicole (US female)", "a"),
    "af_sarah":    ("Sarah (US female)", "a"),
    "af_sky":      ("Sky (US female)", "a"),
    "am_adam":     ("Adam (US male)", "a"),
    "am_michael":  ("Michael (US male)", "a"),
    "bf_emma":     ("Emma (UK female)", "b"),
    "bf_isabella": ("Isabella (UK female)", "b"),
    "bm_george":   ("George (UK male)", "b"),
    "bm_lewis":    ("Lewis (UK male)", "b"),
}


class KokoroEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()  # one generation at a time keeps RAM/CPU predictable
        self._model: KModel | None = None
        self._pipes: dict[str, KPipeline] = {}

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        torch.set_num_threads(config.NUM_THREADS)
        self._model = KModel(repo_id=REPO_ID).eval()
        self._get_pipe("a")

    def _get_pipe(self, lang: str) -> KPipeline:
        if lang not in self._pipes:
            # all pipelines share the single loaded model (saves RAM)
            self._pipes[lang] = KPipeline(lang_code=lang, repo_id=REPO_ID, model=self._model)
        return self._pipes[lang]

    def synth(self, text: str, voice: str, speed: float = 1.0) -> np.ndarray:
        if voice not in VOICES:
            raise KeyError(voice)
        lang = VOICES[voice][1]
        chunks: list[np.ndarray] = []
        with self._lock, torch.inference_mode():
            # thread settings can be per-thread; re-apply in the worker thread that runs this request
            torch.set_num_threads(config.NUM_THREADS)
            pipe = self._get_pipe(lang)
            for _, _, audio in pipe(text, voice=voice, speed=speed):
                if audio is not None:
                    chunks.append(audio.detach().cpu().numpy())
        if not chunks:
            raise ValueError("No audio was produced for this text")
        return np.concatenate(chunks)
