"""Background clone jobs: one worker thread, in-memory job list."""
import logging
import queue
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field

import numpy as np
import soundfile as sf

from . import config, voice_store

log = logging.getLogger("phonara.jobs")


@dataclass
class Job:
    id: str
    voice_id: str
    text: str
    nfe_step: int
    cfg_strength: float
    speed: float
    seed: int | None
    status: str = "queued"          # queued | running | done | error
    chunks_done: int = 0
    chunks_total: int = 0
    created: float = field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    audio_seconds: float | None = None
    filename: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("text")
        d["text_chars"] = len(self.text)
        end = self.finished or time.time()
        d["elapsed_seconds"] = round(end - self.started, 1) if self.started else 0.0
        d["queue_position"] = None
        return d


class JobManager:
    MAX_KEPT = 50

    def __init__(self, engine) -> None:
        self.engine = engine
        self._q: queue.Queue = queue.Queue()
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._worker, name="clone-worker", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._q.put(None)

    def submit(self, voice_id, text, nfe_step, cfg_strength, speed, seed) -> Job:
        job = Job(uuid.uuid4().hex[:12], voice_id, text, nfe_step, cfg_strength, speed, seed)
        with self._lock:
            self._jobs[job.id] = job
            self._prune()
        self._q.put(job)
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

    def queue_position(self, job: Job) -> int | None:
        if job.status != "queued":
            return None
        waiting = sorted((j for j in self._jobs.values() if j.status == "queued"), key=lambda j: j.created)
        return waiting.index(job) + 1

    def _prune(self) -> None:
        finished = sorted((j for j in self._jobs.values() if j.status in ("done", "error")),
                          key=lambda j: j.created)
        while len(self._jobs) > self.MAX_KEPT and finished:
            self._jobs.pop(finished.pop(0).id, None)

    def _worker(self) -> None:
        while True:
            job = self._q.get()
            if job is None:
                return
            self._run(job)

    def _run(self, job: Job) -> None:
        job.status, job.started = "running", time.time()
        log.info("Job %s started: voice=%s, %d chars, %d steps", job.id[:6], job.voice_id, len(job.text), job.nfe_step)
        try:
            meta = voice_store.get_voice(job.voice_id)
            if meta is None:
                raise RuntimeError("The voice was deleted before the job started")

            def progress(done: int, total: int) -> None:
                job.chunks_done, job.chunks_total = done, total

            wav, sr = self.engine.synth(voice_store.ref_path(job.voice_id), meta["ref_text"], job.text,
                                        job.nfe_step, job.cfg_strength, job.speed, job.seed, progress)
            if not np.isfinite(wav).all() or float(np.max(np.abs(wav), initial=0.0)) < 1e-4:
                raise RuntimeError("The model produced no usable audio. This usually means the reference "
                                   "recording is silent or its transcript does not match what is said. "
                                   "Try a clearer recording.")
            name = f"clone_{time.strftime('%Y%m%d_%H%M%S')}_{job.voice_id}_{job.id[:6]}.wav"
            sf.write(str(config.OUTPUT_DIR / name), wav, sr, subtype="PCM_16")
            job.filename, job.audio_seconds = name, round(len(wav) / sr, 2)
            job.status = "done"
            log.info("Job %s done: %.1fs of audio in %.1fs", job.id[:6], job.audio_seconds, time.time() - job.started)
        except Exception as e:  # noqa: BLE001  (report any failure to the client instead of killing the worker)
            job.status, job.error = "error", f"{type(e).__name__}: {e}"
            log.error("Job %s failed: %s", job.id[:6], job.error, exc_info=True)
        finally:
            job.finished = time.time()
