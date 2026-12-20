import numpy as np
import pytest

from backend import delivery as dv
from backend import dsp

SR = 24000


def tone(freq=220.0, seconds=1.0, amp=0.3):
    t = np.arange(int(SR * seconds)) / SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def peak_freq(audio):
    spectrum = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
    return np.fft.rfftfreq(len(audio), 1 / SR)[int(np.argmax(spectrum))]


def band_energy(audio, low):
    spectrum = np.abs(np.fft.rfft(audio)) ** 2
    freqs = np.fft.rfftfreq(len(audio), 1 / SR)
    return float(spectrum[freqs >= low].sum())


def test_plan_asks_the_model_for_a_faster_voice_when_going_deeper():
    d = dv.Delivery(speed=0.85, pitch=-4.0)
    plan = dsp.plan_generation(d)
    assert plan.pitch_ratio == pytest.approx(2 ** (-4 / 12))
    assert plan.speed == pytest.approx(0.85 / plan.pitch_ratio)
    assert plan.speed > 0.85


def test_plan_is_neutral_for_a_neutral_delivery():
    plan = dsp.plan_generation(dv.Delivery())
    assert plan.speed == 1.0 and plan.pitch_ratio == 1.0


def test_plan_respects_the_model_speed_range():
    assert dsp.plan_generation(dv.Delivery(speed=1.6, pitch=-8.0)).speed == 2.0
    assert dsp.plan_generation(dv.Delivery(speed=0.5, pitch=6.0)).speed == 0.5


def test_shift_pitch_halves_the_frequency_and_doubles_the_length():
    out = dsp.shift_pitch(tone(220, 1.0), 0.5)
    assert len(out) == pytest.approx(2 * SR, abs=2)
    assert peak_freq(out) == pytest.approx(110, abs=2)
    assert out.dtype == np.float32


def test_shift_pitch_up_shortens_and_raises():
    out = dsp.shift_pitch(tone(220, 1.0), 2 ** (3 / 12))
    assert peak_freq(out) == pytest.approx(220 * 2 ** (3 / 12), abs=3)
    assert len(out) < SR


def test_shift_pitch_ratio_one_returns_the_input():
    a = tone()
    assert dsp.shift_pitch(a, 1.0) is a


def fake_synth(base_seconds, freq=220.0):
    """A stand-in engine: talking faster makes shorter audio, like the real ones."""
    def synth(text, speed):
        return tone(freq, base_seconds / speed)
    return synth


def test_deeper_voice_keeps_its_pace():
    base = 2.0
    d = dv.Delivery(speed=0.9, pitch=-4.0)
    out = dsp.apply_delivery(fake_synth(base), "hello", d, SR)
    assert len(out) / SR == pytest.approx(base / 0.9, rel=0.02)
    assert peak_freq(out) == pytest.approx(220 * 2 ** (-4 / 12), abs=3)


def test_neutral_delivery_leaves_the_audio_untouched():
    a = tone()
    out = dsp.apply_delivery(lambda text, speed: a, "hi", dv.Delivery(), SR)
    assert np.array_equal(out, a)


def test_soften_removes_high_frequencies_and_zero_is_identity():
    noise = np.random.default_rng(1).standard_normal(SR).astype(np.float32) * 0.1
    soft = dsp.soften(noise, SR, 1.0)
    assert band_energy(soft, 6000) < 0.2 * band_energy(noise, 6000)
    assert band_energy(soft, 0) > 0.3 * band_energy(noise, 0)  # the low end survives
    assert dsp.soften(noise, SR, 0.0) is noise


def test_whisperize_removes_the_pitch_but_keeps_the_loudness():
    a = tone(220, 1.0, 0.3)
    w = dsp.whisperize(a, 1.0)
    assert len(w) == len(a) and np.all(np.isfinite(w))
    assert abs(np.corrcoef(a, w)[0, 1]) < 0.1  # no longer the same waveform
    rms = lambda x: float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))  # noqa: E731
    assert rms(w) == pytest.approx(rms(a), rel=0.15)
    # a pure tone is one spectral line; a whisper spreads that energy around it
    assert band_energy(w, 2000) > 10 * band_energy(a, 2000)


def test_whisperize_zero_is_identity_and_silence_stays_finite():
    a = tone()
    assert dsp.whisperize(a, 0.0) is a
    silent = dsp.whisperize(np.zeros(SR // 2, np.float32), 1.0)
    assert np.all(np.isfinite(silent)) and np.max(np.abs(silent)) == 0.0


def test_whisperize_is_repeatable():
    a = tone(180, 0.5)
    assert np.array_equal(dsp.whisperize(a, 1.0), dsp.whisperize(a, 1.0))


def test_gain_and_limiter():
    a = tone(amp=0.1)
    assert np.max(np.abs(dsp.apply_gain(a, 6.0))) == pytest.approx(0.1 * 10 ** (6 / 20), rel=1e-3)
    loud = dsp.finish(tone(amp=0.9), SR, dv.Delivery(gain_db=6.0), 1.0)
    assert np.max(np.abs(loud)) <= 0.98 + 1e-6


def test_finish_applies_every_control_in_order():
    d = dv.combine(["whispering", "soft-intimate"])
    plan = dsp.plan_generation(d)
    out = dsp.finish(tone(200, 1.0), SR, d, plan.pitch_ratio)
    assert np.all(np.isfinite(out)) and out.dtype == np.float32 and np.max(np.abs(out)) <= 0.98 + 1e-6


def test_join_with_pauses_inserts_exact_silence():
    a, b, c = tone(seconds=0.5), tone(seconds=0.25), tone(seconds=0.5)
    out = dsp.join_with_pauses([a, b, c], [0.2, 0.4], SR)
    assert len(out) == len(a) + len(b) + len(c) + int(0.6 * SR)
    gap = out[len(a):len(a) + int(0.2 * SR)]
    assert np.all(gap == 0)


def test_join_edges_are_faded_to_avoid_clicks():
    out = dsp.join_with_pauses([tone(), tone()], [0.1], SR)
    assert out[0] == 0.0 and abs(out[-1]) < 1e-3


def test_join_rejects_a_wrong_number_of_gaps_and_handles_empty():
    with pytest.raises(ValueError):
        dsp.join_with_pauses([tone(), tone()], [], SR)
    assert len(dsp.join_with_pauses([], [], SR)) == 0
    assert len(dsp.join_with_pauses([tone(seconds=0.1)], [], SR)) == SR // 10


def test_whisper_follows_the_loudness_of_the_speech():
    quiet, loud = tone(200, 0.5, 0.05), tone(200, 0.5, 0.4)
    w = dsp.whisperize(np.concatenate([quiet, loud]), 1.0)
    half = len(w) // 2
    rms = lambda x: float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))  # noqa: E731
    assert rms(w[half:]) / rms(w[:half]) == pytest.approx(8.0, rel=0.25)


def voiced_like(f0=124.0, seconds=1.0):
    """Harmonics of f0 shaped by two broad 'formants', so it has a clear pitch like a voice."""
    t = np.arange(int(SR * seconds)) / SR
    out = np.zeros_like(t)
    for k in range(1, int(4000 / f0)):
        f = k * f0
        out += np.exp(-(((f - 600) / 400) ** 2) - 0.0) * np.sin(2 * np.pi * f * t)
        out += 0.6 * np.exp(-(((f - 1800) / 700) ** 2)) * np.sin(2 * np.pi * f * t)
    return (0.2 * out / np.max(np.abs(out))).astype(np.float32)


def periodicity(audio, low_hz=70, high_hz=350):
    """0 for noise, close to 1 for a clean repeating pitch."""
    x = audio.astype(np.float64) - audio.mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    lo, hi = int(SR / high_hz), int(SR / low_hz)
    return float(ac[lo:hi].max() / ac[0])


def test_whisper_has_no_pitch_left_in_it():
    voice = voiced_like()
    assert periodicity(voice) > 0.8  # the test signal really is pitched
    assert periodicity(dsp.whisperize(voice, 1.0)) < 0.25


def test_whisper_keeps_the_tone_colour_of_the_voice():
    voice = voiced_like()
    w = dsp.whisperize(voice, 1.0)
    low, high = band_energy(w, 0) - band_energy(w, 2500), band_energy(w, 2500)
    vlow, vhigh = band_energy(voice, 0) - band_energy(voice, 2500), band_energy(voice, 2500)
    assert (low / max(high, 1e-12)) > 0.1 * (vlow / max(vhigh, 1e-12))  # still dark where the voice was dark
