"""HTTP routes for voice cloning: /clone/voices and /clone/jobs."""
import io

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import config, voice_store
from .f5_engine import F5Engine
from .jobs import JobManager
from .script_markup import ScriptError, Selection, parse_script

router = APIRouter(prefix="/clone", tags=["voice cloning"])
engine = F5Engine()
jobs = JobManager(engine)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class JobRequest(BaseModel):
    voice_id: str
    text: str = Field(min_length=1, max_length=config.CLONE_MAX_CHARS)
    nfe_step: int = Field(config.CLONE_DEFAULT_STEPS, ge=4, le=32)
    cfg_strength: float = Field(config.CLONE_DEFAULT_CFG, ge=0.0, le=4.0)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    styles: list[str] = Field(default_factory=list)  # delivery styles for text outside any [style]...[/] tag
    intensity: float = Field(1.0, ge=0.0, le=1.0)


@router.get("/voices")
def list_voices():
    return voice_store.list_voices()


@router.post("/voices", status_code=201)
def create_voice(name: str = Form(..., min_length=1, max_length=40),
                 ref_text: str = Form(..., min_length=3, max_length=400),
                 audio: UploadFile = File(...)):
    """Save a reference clip (2-12 s, clean single speaker) plus its exact transcript as a new voice."""
    from pydub import AudioSegment

    data = audio.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Audio file is larger than 25 MB")
    try:
        seg = AudioSegment.from_file(io.BytesIO(data), format=_sniff_format(data))
    except Exception:  # noqa: BLE001
        raise HTTPException(422, "Could not read this audio file. Try WAV, MP3, M4A or FLAC.") from None
    seconds = len(seg) / 1000
    if seconds < config.REF_MIN_SECONDS:
        raise HTTPException(422, f"Clip is {seconds:.1f}s; use at least {config.REF_MIN_SECONDS:.0f} seconds")
    if seconds > config.REF_MAX_SECONDS:
        raise HTTPException(422, f"Clip is {seconds:.1f}s; use at most {config.REF_MAX_SECONDS:.0f} seconds "
                                 "(trim it so the transcript matches exactly what is said)")
    seg = seg.set_channels(1).set_frame_rate(24000).set_sample_width(2)
    if seg.max / max(seg.max_possible_amplitude, 1) < config.REF_MIN_PEAK:
        raise HTTPException(422, "This recording is silent or almost silent. Check that your microphone was "
                                 "working and the file plays with sound, then record or choose it again.")
    return voice_store.create_voice(name, ref_text, seg)


@router.delete("/voices/{voice_id}")
def delete_voice(voice_id: str):
    if not voice_store.delete_voice(voice_id):
        raise HTTPException(404, "Voice not found")
    return {"deleted": voice_id}


@router.post("/jobs", status_code=202)
def create_job(req: JobRequest):
    if not req.text.strip():
        raise HTTPException(422, "Text is empty")
    if voice_store.get_voice(req.voice_id) is None:
        raise HTTPException(404, f"Unknown voice '{req.voice_id}'. See GET /clone/voices")
    default = Selection(tuple(req.styles), req.intensity)
    try:
        parse_script(req.text, default)
    except ScriptError as e:
        raise HTTPException(422, str(e)) from None
    job = jobs.submit(req.voice_id, req.text.strip(), req.nfe_step, req.cfg_strength, req.speed, req.seed, default)
    return _view(job)


@router.get("/jobs")
def list_jobs():
    return [_view(j) for j in jobs.list()]


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return _view(job)


@router.get("/jobs/{job_id}/audio")
def get_job_audio(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "done" or not job.filename:
        raise HTTPException(409, f"Job is {job.status}, audio is not ready")
    return FileResponse(config.OUTPUT_DIR / job.filename, media_type="audio/wav", filename=job.filename)


def _sniff_format(data: bytes) -> str | None:
    """Recognise WAV by its header so it can be read without ffmpeg. Other formats need ffmpeg."""
    return "wav" if data[:4] == b"RIFF" and data[8:12] == b"WAVE" else None


def _view(job) -> dict:
    d = job.to_dict()
    d["queue_position"] = jobs.queue_position(job)
    return d
