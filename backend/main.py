"""Phonara backend (Stage 4: Kokoro text-to-speech)."""
import io
import logging
import re
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime

import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import clone_api, config
from . import delivery as dv
from .engine import VOICES, KokoroEngine
from .f5_engine import start_idle_unloader
from .logging_setup import setup_logging
from .render import render_script, split_paragraphs
from .script_markup import ScriptError, Selection, parse_script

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
    return _wav_response(audio, text, req.voice, gen_seconds)


def _wav_response(audio, text: str, voice: str, gen_seconds: float, prefix: str = "tts") -> Response:
    """Encode audio as a 16-bit WAV, keep a copy in outputs/, and return it with timing headers."""
    buf = io.BytesIO()
    sf.write(buf, audio, config.SAMPLE_RATE, format="WAV", subtype="PCM_16")
    wav_bytes = buf.getvalue()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "_", text[:30].lower()).strip("_") or "speech"
    filename = f"{prefix}_{stamp}_{voice}_{slug}.wav"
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


class NarrateRequest(BaseModel):
    """A script that may contain [style]...[/] tags. `styles` etc. apply to all text outside any tag."""

    script: str = Field(min_length=1, max_length=config.MAX_CHARS)
    voice: str = "af_heart"
    styles: list[str] = Field(default_factory=list)
    intensity: float = Field(1.0, ge=0.0, le=1.0)
    pace: float = Field(1.0, ge=dv.PACE_RANGE[0], le=dv.PACE_RANGE[1])


class ParseRequest(BaseModel):
    script: str = Field(max_length=config.MAX_CHARS)
    styles: list[str] = Field(default_factory=list)
    intensity: float = Field(1.0, ge=0.0, le=1.0)
    pace: float = Field(1.0, ge=dv.PACE_RANGE[0], le=dv.PACE_RANGE[1])
    engine: str = "kokoro"


@app.get("/delivery")
def delivery_options():
    """What the interface needs to build its style controls: only what each engine supports."""
    return {
        "engines": {
            name: {"controls": sorted(dv.controls_for(name)), "styles": dv.describe_styles(name)}
            for name in dv.ENGINE_CONTROLS
        },
        "pace": {"min": dv.PACE_RANGE[0], "max": dv.PACE_RANGE[1]},
        "intensity": {"min": 0.0, "max": 1.0},
    }


@app.post("/script/parse")
def parse_styled_script(req: ParseRequest):
    """Check a script and report its sections, so an editor can show them without generating audio."""
    if req.engine not in dv.ENGINE_CONTROLS:
        raise HTTPException(status_code=422, detail=f"Unknown engine '{req.engine}'")
    try:
        sections = parse_script(req.script, Selection(tuple(req.styles), req.intensity, req.pace))
    except ScriptError as e:
        return {"ok": False, "error": {"message": str(e), "position": e.position, "line": e.line}}
    return {
        "ok": True,
        "sections": [
            {
                "start": sec.start, "end": sec.end, "text": sec.text, "tagged": sec.tagged,
                "styles": list(sec.selection.styles), "intensity": sec.selection.intensity,
                "pace": sec.selection.pace, "delivery": asdict(sec.delivery(req.engine)),
            }
            for sec in sections
        ],
        "sentences": sum(len(p) for sec in sections for p in split_paragraphs(sec.text)),
    }


@app.post("/narrate")
def narrate(req: NarrateRequest):
    """Script with delivery styles in, one WAV out. Plain `def`, so FastAPI runs it in a worker thread."""
    if req.voice not in VOICES:
        raise HTTPException(status_code=422, detail=f"Unknown voice '{req.voice}'. See GET /voices")
    default = Selection(tuple(req.styles), req.intensity, req.pace)

    t0 = time.perf_counter()
    try:
        audio = render_script(lambda text, speed: engine.synth(text, req.voice, speed), req.script,
                              config.SAMPLE_RATE, default, engine="kokoro")
    except ValueError as e:  # bad tags, conflicting styles, or nothing to say
        raise HTTPException(status_code=422, detail=str(e)) from None
    gen_seconds = time.perf_counter() - t0
    plain = re.sub(r"\[[^\]]*\]", "", req.script).strip()
    log.info("narrate: voice=%s, %d chars -> %.1fs of audio in %.1fs", req.voice, len(req.script),
             len(audio) / config.SAMPLE_RATE, gen_seconds)
    return _wav_response(audio, plain, req.voice, gen_seconds, prefix="narration")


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
