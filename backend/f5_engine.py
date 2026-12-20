"""F5-TTS voice cloning engine (CPU). The model loads lazily on the first clone job."""
import gc
import logging
import threading
import time
from pathlib import Path

import numpy as np

from . import config

log = logging.getLogger("phonara.f5")


class F5Engine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._last_used = time.monotonic()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _load(self) -> None:
        from . import audio_compat

        audio_compat.install()  # soundfile loader; torchcodec needs FFmpeg DLLs we don't have
        from f5_tts.api import F5TTS

        t0 = time.perf_counter()
        log.info("Loading the F5-TTS model (the first run downloads about 1.4 GB) ...")
        self._model = F5TTS(model="F5TTS_v1_Base", device="cpu",
                            hf_cache_dir=str(config.ROOT / "models" / "f5"))
        log.info("F5-TTS model loaded in %.1fs", time.perf_counter() - t0)

    def unload_if_idle(self, idle_seconds: float, now: float | None = None) -> bool:
        """Free the model if nobody has used it for `idle_seconds`. Never interrupts a running job."""
        if idle_seconds <= 0 or self._model is None:
            return False
        if not self._lock.acquire(blocking=False):  # a job is generating right now
            return False
        try:
            now = time.monotonic() if now is None else now
            if self._model is None or now - self._last_used < idle_seconds:
                return False
            self._model = None
            gc.collect()
            log.info("F5-TTS model unloaded after %.0f idle seconds (it reloads on the next clone job)",
                     now - self._last_used)
            return True
        finally:
            self._lock.release()

    def synth(self, ref_wav: Path, ref_text: str, text: str, nfe_step: int, cfg_strength: float,
              speed: float, seed: int | None = None, on_progress=None) -> tuple[np.ndarray, int]:
        """Generate speech in the cloned voice. Text is processed chunk by chunk (sequentially)."""
        import torch

        with self._lock:
            torch.set_num_threads(config.F5_THREADS)
            if self._model is None:
                self._load()
            from f5_tts.infer.utils_infer import chunk_text

            chunks = chunk_text(text, max_chars=config.CLONE_CHUNK_CHARS) or [text]
            quiet = lambda *a, **k: None  # noqa: E731
            waves: list[np.ndarray] = []
            sr = self._model.target_sample_rate
            for i, chunk in enumerate(chunks):
                if on_progress:
                    on_progress(i, len(chunks))
                with torch.inference_mode():
                    wav, sr, _ = self._model.infer(
                        ref_file=str(ref_wav), ref_text=ref_text, gen_text=chunk,
                        nfe_step=nfe_step, cfg_strength=cfg_strength, speed=speed,
                        seed=None if seed is None else seed + i, show_info=quiet,
                    )
                waves.append(np.asarray(wav, dtype=np.float32))
            if on_progress:
                on_progress(len(chunks), len(chunks))
            self._last_used = time.monotonic()
        return join_waves(waves, sr), sr


def start_idle_unloader(engine, idle_seconds: float, interval: float = 30.0):
    """Check the engine every `interval` seconds on a background thread. Returns a function that stops it."""
    stop = threading.Event()
    if idle_seconds <= 0:
        return stop.set

    def loop() -> None:
        while not stop.wait(interval):
            try:
                engine.unload_if_idle(idle_seconds)
            except Exception:  # noqa: BLE001  (a failed check must never kill the watcher)
                log.exception("Idle check failed")

    threading.Thread(target=loop, name="f5-idle-unloader", daemon=True).start()
    return stop.set


def join_waves(waves: list[np.ndarray], sr: int, fade_seconds: float = 0.1) -> np.ndarray:
    """Concatenate chunks with a short linear cross-fade."""
    out = waves[0]
    for nxt in waves[1:]:
        n = min(int(fade_seconds * sr), len(out), len(nxt))
        if n <= 0:
            out = np.concatenate([out, nxt])
            continue
        fade = np.linspace(0.0, 1.0, n, dtype=np.float32)
        mixed = out[-n:] * (1 - fade) + nxt[:n] * fade
        out = np.concatenate([out[:-n], mixed, nxt[n:]])
    return out
