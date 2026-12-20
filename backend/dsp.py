"""Audio processing for vocal delivery. Pure numpy, so it works on any engine's output.

Deeper or higher voices use a resampling trick that needs no extra libraries: the model is asked to
talk faster (or slower) and the result is played back at a different rate. Playing audio slower
lowers the pitch and stretches it, so the two changes cancel out in duration and only the pitch moves.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from .delivery import Delivery

MODEL_SPEED_RANGE = (0.5, 2.0)  # what the engines accept
_PEAK_LIMIT = 0.98


@dataclass(frozen=True)
class GenerationPlan:
    speed: float        # the speed to ask the model for
    pitch_ratio: float  # playback-rate ratio applied afterwards (below 1 = deeper)


def plan_generation(delivery: Delivery, speed_range: tuple[float, float] = MODEL_SPEED_RANGE) -> GenerationPlan:
    """Work out what to ask the model for so that the final pace is delivery.speed after the pitch shift."""
    ratio = 2.0 ** (delivery.pitch / 12.0)
    speed = min(max(delivery.speed / ratio, speed_range[0]), speed_range[1])
    return GenerationPlan(speed=speed, pitch_ratio=ratio)


def shift_pitch(audio: np.ndarray, ratio: float) -> np.ndarray:
    """Play the audio back `ratio` times as fast: pitch moves by ratio and the length by 1/ratio."""
    if abs(ratio - 1.0) < 1e-3 or len(audio) < 2:
        return audio
    new_len = max(2, int(round(len(audio) / ratio)))
    positions = np.arange(new_len) * ratio
    return np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)


def soften(audio: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """Roll off the high frequencies: 0 leaves the audio alone, 1 cuts above roughly 3.6 kHz."""
    amount = min(max(amount, 0.0), 1.0)
    if amount <= 0 or len(audio) < 2:
        return audio
    cutoff = (sr / 2.0) * (0.3 ** amount)  # 12 kHz down to 3.6 kHz at 24 kHz sampling
    spectrum = np.fft.rfft(audio)
    freqs = np.fft.rfftfreq(len(audio), 1.0 / sr)
    spectrum *= 1.0 / np.sqrt(1.0 + (freqs / cutoff) ** 4)  # second-order Butterworth shape
    return np.fft.irfft(spectrum, n=len(audio)).astype(np.float32)


_WHISPER_SMOOTH_BINS = 13  # about 300 Hz at 24 kHz with 1024-sample frames: wider than the gap between harmonics


def _smooth_over_frequency(magnitude: np.ndarray, width: int) -> np.ndarray:
    """Moving average along the frequency axis of every frame."""
    left = width // 2
    padded = np.pad(magnitude, ((0, 0), (left, width - 1 - left)), mode="edge")
    sums = np.cumsum(padded, axis=1, dtype=np.float64)
    sums = np.concatenate([np.zeros((len(sums), 1)), sums], axis=1)
    return ((sums[:, width:] - sums[:, :-width]) / width).astype(np.float32)


def whisperize(audio: np.ndarray, amount: float, seed: int = 0) -> np.ndarray:
    """Keep the loudness shape and spectral colour of the speech but drive it with noise instead of the voice.

    This is how a whisper sounds (no pitch, just breath), but it is an approximation, not a real whisper.
    Meant for sentence-sized pieces: it builds every analysis frame in memory at once.
    """
    amount = min(max(amount, 0.0), 1.0)
    if amount <= 0 or len(audio) < 2:
        return audio
    size, hop = 1024, 256
    win = np.hanning(size).astype(np.float32)
    padded = np.concatenate([np.zeros(size, np.float32), audio.astype(np.float32), np.zeros(size, np.float32)])
    frames = 1 + (len(padded) - size) // hop
    idx = np.arange(size)[None, :] + hop * np.arange(frames)[:, None]
    # Smooth across frequency so only the broad tone colour (the formants) is kept. Without this the noise
    # would copy the individual voice harmonics and the whisper would still carry a faint pitch.
    magnitude = _smooth_over_frequency(np.abs(np.fft.rfft(padded[idx] * win, axis=1)), _WHISPER_SMOOTH_BINS)
    noise = np.random.default_rng(seed).standard_normal(len(padded)).astype(np.float32)
    n_spec = np.fft.rfft(noise[idx] * win, axis=1)
    n_spec /= np.abs(n_spec) + 1e-9  # keep only the phase of the noise
    pieces = np.fft.irfft(magnitude * n_spec, n=size, axis=1).astype(np.float32) * win
    out = np.zeros(len(padded), np.float32)
    norm = np.zeros(len(padded), np.float32)
    for i in range(frames):
        start = i * hop
        out[start:start + size] += pieces[i]
        norm[start:start + size] += win * win
    out /= np.maximum(norm, 1e-6)
    out = out[size:size + len(audio)]
    rms_in = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    rms_out = float(np.sqrt(np.mean(out.astype(np.float64) ** 2)))
    if rms_out > 1e-9:
        out *= rms_in / rms_out
    return ((1.0 - amount) * audio + amount * out).astype(np.float32)


def apply_gain(audio: np.ndarray, gain_db: float) -> np.ndarray:
    if abs(gain_db) < 1e-6:
        return audio
    return (audio * (10.0 ** (gain_db / 20.0))).astype(np.float32)


def limit_peak(audio: np.ndarray, ceiling: float = _PEAK_LIMIT) -> np.ndarray:
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak > ceiling:
        return (audio * (ceiling / peak)).astype(np.float32)
    return audio


def finish(audio: np.ndarray, sr: int, delivery: Delivery, pitch_ratio: float) -> np.ndarray:
    """Everything that happens after the model has produced the audio."""
    out = np.asarray(audio, dtype=np.float32)
    out = shift_pitch(out, pitch_ratio)
    out = soften(out, sr, delivery.softness)
    out = whisperize(out, delivery.whisper)
    out = apply_gain(out, delivery.gain_db)
    return limit_peak(out)


def apply_delivery(synth: Callable[[str, float], np.ndarray], text: str, delivery: Delivery, sr: int) -> np.ndarray:
    """Speak `text` with the given delivery. `synth(text, speed)` is the engine call."""
    plan = plan_generation(delivery)
    audio = synth(text, plan.speed)
    return finish(audio, sr, delivery, plan.pitch_ratio)


def join_with_pauses(
    parts: Sequence[np.ndarray], gaps: Sequence[float], sr: int, fade_seconds: float = 0.01
) -> np.ndarray:
    """Concatenate audio pieces with silence between them (gaps[i] seconds after parts[i])."""
    if len(gaps) != max(len(parts) - 1, 0):
        raise ValueError("need exactly one gap between each pair of parts")
    if not parts:
        return np.zeros(0, np.float32)
    fade = int(fade_seconds * sr)
    pieces: list[np.ndarray] = []
    for i, part in enumerate(parts):
        p = np.array(part, dtype=np.float32)
        n = min(fade, len(p) // 2)
        if n > 0:  # a tiny fade stops a click where processed pieces meet silence
            ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
            p[:n] *= ramp
            p[-n:] *= ramp[::-1]
        pieces.append(p)
        if i < len(gaps):
            pieces.append(np.zeros(int(round(max(gaps[i], 0.0) * sr)), np.float32))
    return np.concatenate(pieces)
