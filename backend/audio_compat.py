"""Audio loading without FFmpeg DLLs.

torchaudio.load() in torchaudio 2.9+ goes through torchcodec, which needs a *shared* FFmpeg build
(DLL files). This PC has the non-shared FFmpeg, so we swap in a soundfile-based loader instead.
F5-TTS converts reference clips to WAV first (pydub + ffmpeg.exe), so soundfile can read them.

Call install() once, before running F5-TTS inference.
"""
import numpy as np
import soundfile as sf
import torch
import torchaudio


def _load(uri, frame_offset=0, num_frames=-1, normalize=True, channels_first=True, format=None,
          buffer_size=4096, backend=None):
    data, sample_rate = sf.read(str(uri), dtype="float32", always_2d=True,
                                start=frame_offset, frames=num_frames)
    if channels_first:
        data = data.T  # (frames, channels) -> (channels, frames)
    return torch.from_numpy(np.ascontiguousarray(data)), sample_rate


def install() -> None:
    torchaudio.load = _load
