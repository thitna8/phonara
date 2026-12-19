"""Saved cloned voices: voices/<id>/ref.wav + meta.json."""
import json
import re
import shutil
import time
import uuid
from pathlib import Path

from . import config

_ID_RE = re.compile(r"^[a-z0-9-]{1,60}$")


def valid_id(voice_id: str) -> bool:
    return bool(_ID_RE.match(voice_id or ""))


def _dir(voice_id: str) -> Path:
    return config.VOICES_DIR / voice_id


def ref_path(voice_id: str) -> Path:
    return _dir(voice_id) / "ref.wav"


def create_voice(name: str, ref_text: str, segment) -> dict:
    """segment: a mono pydub AudioSegment (already validated and resampled)."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "voice"
    voice_id = f"{slug}-{uuid.uuid4().hex[:6]}"
    d = _dir(voice_id)
    d.mkdir(parents=True)
    segment.export(str(d / "ref.wav"), format="wav")
    meta = {
        "id": voice_id,
        "name": name.strip(),
        "ref_text": ref_text.strip(),
        "duration": round(len(segment) / 1000, 2),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (d / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def get_voice(voice_id: str) -> dict | None:
    if not valid_id(voice_id):
        return None
    p = _dir(voice_id) / "meta.json"
    if not p.is_file() or not ref_path(voice_id).is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def list_voices() -> list[dict]:
    out = []
    if config.VOICES_DIR.is_dir():
        for d in config.VOICES_DIR.iterdir():
            if d.is_dir() and (meta := get_voice(d.name)):
                out.append(meta)
    return sorted(out, key=lambda m: m["created"], reverse=True)


def delete_voice(voice_id: str) -> bool:
    if get_voice(voice_id) is None:
        return False
    shutil.rmtree(_dir(voice_id))
    return True
