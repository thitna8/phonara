"""Phonara backend (Stage 4: Kokoro text-to-speech)."""
import io
import logging
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime

import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import clone_api, config
from .engine import VOICES, KokoroEngine
from .f5_engine import start_idle_unloader
from .logging_setup import setup_logging

setup_logging()
log = logging.getLogger("phonara.api")

engine = KokoroEngine()


@asynccontextmanager
async def lifespan(app: FastAPI):
    t0 = time.perf_counter()
    log.info("Loading Kokoro model ...")
    engine.load()
    log.info("Model loaded in %.1fs. Warming up ...", time.perf_counter() - t0)
    t1 = time.perf_counter()
    engine.synth("Warm up.", "af_heart", 1.0)
    log.info("Ready. Warm-up took %.1fs. Logs: %s", time.perf_counter() - t1, config.LOG_DIR)
    clone_api.jobs.start()
    stop_idle_unloader = start_idle_unloader(clone_api.engine, config.F5_IDLE_SECONDS)
    yield
    stop_idle_unloader()
    clone_api.jobs.stop()


app = FastAPI(title="Phonara", version="0.2.0", lifespan=lifespan)
app.include_router(clone_api.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # React dev server (Stage 6)
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Audio-Seconds", "X-Generation-Seconds"],
)


@app.middleware("http")
async def log_requests(request, call_next):
    """Log every change (POST/DELETE) and every error. Plain GETs (polling, static files) stay quiet."""
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("%s %s crashed", request.method, request.url.path)
        raise
    if request.method != "GET" or response.status_code >= 400:
        log.info("%s %s -> %d (%.2fs)", request.method, request.url.path, response.status_code,
                 time.perf_counter() - t0)
    return response


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=config.MAX_CHARS)
    voice: str = "af_heart"
    speed: float = Field(1.0, ge=0.5, le=2.0)


@app.get("/health")
def health():
    import torch

    return {
        "status": "ok" if engine.loaded else "loading",
        "model": "Kokoro-82M",
        "device": "cpu",
        "threads": torch.get_num_threads(),
        "max_chars": config.MAX_CHARS,
        "clone_model_loaded": clone_api.engine.loaded,
        "clone_max_chars": config.CLONE_MAX_CHARS,
    }


@app.get("/voices")
def voices():
    return [{"id": vid, "name": name, "language": "en-US" if lang == "a" else "en-GB"}
            for vid, (name, lang) in VOICES.items()]


@app.post("/tts")
def tts(req: TTSRequest):
    """Text in, WAV file out. Plain `def` so FastAPI runs it in a worker thread."""
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Text is empty")
    if req.voice not in VOICES:
        raise HTTPException(status_code=422, detail=f"Unknown voice '{req.voice}'. See GET /voices")

    t0 = time.perf_counter()
    try:
        audio = engine.synth(text, req.voice, req.speed)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    gen_seconds = time.perf_counter() - t0
    log.info("tts: voice=%s, %d chars -> %.1fs of audio in %.1fs", req.voice, len(text),
             len(audio) / config.SAMPLE_RATE, gen_seconds)

    buf = io.BytesIO()
    sf.write(buf, audio, config.SAMPLE_RATE, format="WAV", subtype="PCM_16")
    wav_bytes = buf.getvalue()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "_", text[:30].lower()).strip("_") or "speech"
    filename = f"tts_{stamp}_{req.voice}_{slug}.wav"
    (config.OUTPUT_DIR / filename).write_bytes(wav_bytes)

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Audio-Seconds": f"{len(audio) / config.SAMPLE_RATE:.2f}",
            "X-Generation-Seconds": f"{gen_seconds:.2f}",
        },
    )


def mount_frontend(application: FastAPI, dist) -> bool:
    """Serve the built React app at "/" when `dist` holds a build. Returns True if mounted.

    Mounted last, so every API route above keeps priority over the static files.
    """
    if not (dist / "index.html").is_file():
        return False
    application.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return True


if not mount_frontend(app, config.FRONTEND_DIST):
    log.warning("No frontend build found (frontend/dist). API only; run 'npm run build' in frontend/.")
