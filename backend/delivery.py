"""Vocal delivery styles.

Neither Kokoro nor F5-TTS understands instructions such as "whisper" or "sound ominous".
So a style here is a bundle of controls that really do change the sound:

    speed     speaking rate (multiplier)
    pitch     semitones, negative = deeper voice
    pause     multiplier on the gaps between sentences
    gain_db   loudness
    softness  0..1, rounds off the high frequencies (a warmer, closer sound)
    whisper   0..1, replaces the voiced sound with breath noise (an approximation of a whisper)

Styles can be combined. Their effects are blended (rates multiply, the rest add up) and an intensity
scales how strongly they apply. This is not acted emotion: Angry or Sad are a change of pitch,
pace and volume, not a performance.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

# Hard limits for the combined result, so stacking many styles cannot produce nonsense.
LIMITS = {
    "speed": (0.5, 1.6),
    "pitch": (-8.0, 6.0),
    "pause": (0.25, 3.0),
    "gain_db": (-12.0, 6.0),
    "softness": (0.0, 1.0),
    "whisper": (0.0, 1.0),
}
PACE_RANGE = (0.5, 1.5)

SENTENCE_GAP_SECONDS = 0.2    # silence between sentences at pause = 1.0
PARAGRAPH_GAP_SECONDS = 0.6   # silence between paragraphs and between sections at pause = 1.0


class UnknownStyleError(ValueError):
    pass


class StyleConflictError(ValueError):
    pass


@dataclass(frozen=True)
class Delivery:
    """The concrete controls for one stretch of speech. All defaults mean 'unchanged'."""

    speed: float = 1.0
    pitch: float = 0.0
    pause: float = 1.0
    gain_db: float = 0.0
    softness: float = 0.0
    whisper: float = 0.0

    def is_neutral(self) -> bool:
        return self == Delivery()

    def sentence_gap(self) -> float:
        return SENTENCE_GAP_SECONDS * self.pause

    def paragraph_gap(self) -> float:
        return PARAGRAPH_GAP_SECONDS * self.pause


@dataclass(frozen=True)
class Style:
    id: str
    name: str
    blurb: str
    effect: Delivery  # what this style does at full intensity


def _s(id_: str, name: str, blurb: str, **effect: float) -> Style:
    return Style(id_, name, blurb, Delivery(**effect))


# Order is the order shown to the user.
STYLES: tuple[Style, ...] = (
    _s("deep-mysterious", "Deep & Mysterious", "Lower, slower, with a hush.",
       pitch=-3.0, speed=0.92, pause=1.3, softness=0.2, gain_db=-1.0),
    _s("low-ominous", "Low & Ominous", "Very low and heavy, with long pauses.",
       pitch=-4.0, speed=0.85, pause=1.5, softness=0.1, gain_db=-1.0),
    _s("calm-reflective", "Calm & Reflective", "Unhurried and gentle.",
       pitch=-0.5, speed=0.9, pause=1.3, softness=0.3, gain_db=-2.0),
    _s("whispering", "Whispering", "Breath instead of voice.",
       whisper=1.0, speed=0.92, pause=1.2, softness=0.2, gain_db=-2.0),
    _s("dramatic", "Dramatic", "Weighty, with room to land each line.",
       pitch=-1.0, speed=0.92, pause=1.6, gain_db=1.0),
    _s("suspenseful", "Suspenseful", "Held back, with tense gaps.",
       pitch=-1.0, speed=0.88, pause=1.6, softness=0.15, gain_db=-1.0),
    _s("emotional", "Emotional", "Warm and a little slower.",
       pitch=-0.5, speed=0.93, pause=1.3, softness=0.2),
    _s("sad", "Sad", "Lower, slower and quieter.",
       pitch=-1.5, speed=0.85, pause=1.4, softness=0.3, gain_db=-2.0),
    _s("excited", "Excited", "Higher, faster and louder.",
       pitch=1.5, speed=1.12, pause=0.8, gain_db=2.0),
    _s("angry", "Angry", "Sharp, quick and loud.",
       pitch=-1.0, speed=1.08, pause=0.8, gain_db=3.0),
    _s("confident", "Confident", "Steady, clear and firm.",
       pitch=-1.0, pause=1.0, gain_db=1.5),
    _s("documentary", "Documentary Narration", "Measured and authoritative.",
       pitch=-1.0, speed=0.97, pause=1.15, softness=0.05),
    _s("conversational", "Conversational", "Relaxed, like talking to a friend.",
       speed=1.05, pause=0.8),
    _s("soft-intimate", "Soft & Intimate", "Quiet and close.",
       pitch=-0.5, speed=0.92, pause=1.2, softness=0.5, gain_db=-3.0),
    _s("slow-deliberate", "Slow & Deliberate", "Slow, with every word placed.",
       speed=0.8, pause=1.6),
)

STYLE_BY_ID: dict[str, Style] = {s.id: s for s in STYLES}

# Pairs that pull in opposite directions. Combining them would cancel out or sound wrong.
_CONFLICT_PAIRS = [
    ("whispering", "excited"), ("whispering", "angry"), ("whispering", "confident"), ("whispering", "dramatic"),
    ("excited", "sad"), ("excited", "calm-reflective"), ("excited", "slow-deliberate"),
    ("excited", "low-ominous"), ("excited", "soft-intimate"),
    ("angry", "calm-reflective"), ("angry", "soft-intimate"), ("angry", "sad"),
    ("conversational", "documentary"),
]
CONFLICTS: frozenset[frozenset[str]] = frozenset(frozenset(p) for p in _CONFLICT_PAIRS)

# Which controls each engine can honour. The audio processing does not depend on the model, so both
# engines support the same six. Anything an engine cannot do is simply not offered or applied.
ENGINE_CONTROLS: dict[str, frozenset[str]] = {
    "kokoro": frozenset(LIMITS),
    "f5": frozenset(LIMITS),
}


def controls_for(engine: str) -> frozenset[str]:
    if engine not in ENGINE_CONTROLS:
        raise KeyError(engine)
    return ENGINE_CONTROLS[engine]


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return max(bounds[0], min(bounds[1], value))


def find_conflicts(style_ids: Iterable[str]) -> list[tuple[str, str]]:
    ids = list(dict.fromkeys(style_ids))
    found = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if frozenset((a, b)) in CONFLICTS:
                found.append((a, b))
    return found


def check_styles(style_ids: Sequence[str]) -> None:
    """Raise a readable error if a style is unknown or two styles cannot be combined."""
    for sid in style_ids:
        if sid not in STYLE_BY_ID:
            raise UnknownStyleError(f"Unknown style '{sid}'. Known styles: {', '.join(STYLE_BY_ID)}")
    pairs = find_conflicts(style_ids)
    if pairs:
        text = "; ".join(f"{STYLE_BY_ID[a].name} and {STYLE_BY_ID[b].name}" for a, b in pairs)
        raise StyleConflictError(f"These styles cannot be combined: {text}")


def combine(style_ids: Sequence[str] = (), intensity: float = 1.0, pace: float = 1.0) -> Delivery:
    """Blend styles into one Delivery. intensity 0..1 scales every effect, pace multiplies the speed."""
    check_styles(style_ids)
    k = _clamp(float(intensity), (0.0, 1.0))
    speed, pitch, pause, gain, soft, whisper = 1.0, 0.0, 1.0, 0.0, 0.0, 0.0
    for sid in dict.fromkeys(style_ids):
        e = STYLE_BY_ID[sid].effect
        speed *= e.speed ** k
        pause *= e.pause ** k
        pitch += e.pitch * k
        gain += e.gain_db * k
        soft += e.softness * k
        whisper += e.whisper * k
    speed *= _clamp(float(pace), PACE_RANGE)
    return Delivery(
        speed=_clamp(speed, LIMITS["speed"]),
        pitch=_clamp(pitch, LIMITS["pitch"]),
        pause=_clamp(pause, LIMITS["pause"]),
        gain_db=_clamp(gain, LIMITS["gain_db"]),
        softness=_clamp(soft, LIMITS["softness"]),
        whisper=_clamp(whisper, LIMITS["whisper"]),
    )


def restrict(delivery: Delivery, controls: Iterable[str]) -> Delivery:
    """Reset every control the engine does not support, so it is never half applied."""
    allowed = set(controls)
    neutral = Delivery()
    return replace(delivery, **{name: getattr(neutral, name) for name in LIMITS if name not in allowed})


def style_supported(style_id: str, engine: str) -> bool:
    """A style is offered only if every control it changes is supported by the engine."""
    effect, neutral = STYLE_BY_ID[style_id].effect, Delivery()
    needed = {name for name in LIMITS if getattr(effect, name) != getattr(neutral, name)}
    return needed <= controls_for(engine)


def describe_styles(engine: str) -> list[dict]:
    """What the interface needs: the styles this engine supports and which ones clash with each."""
    out = []
    for s in STYLES:
        if not style_supported(s.id, engine):
            continue
        clashes = sorted({b for pair in CONFLICTS if s.id in pair for b in pair if b != s.id})
        neutral = Delivery()
        changes = {n: getattr(s.effect, n) for n in LIMITS if getattr(s.effect, n) != getattr(neutral, n)}
        out.append({"id": s.id, "name": s.name, "blurb": s.blurb, "conflicts": clashes, "effect": changes})
    return out
