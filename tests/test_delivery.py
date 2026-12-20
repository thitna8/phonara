import math

import pytest

from backend import delivery as dv

USER_STYLES = [
    "Deep & Mysterious", "Low & Ominous", "Calm & Reflective", "Whispering", "Dramatic", "Suspenseful",
    "Emotional", "Sad", "Excited", "Angry", "Confident", "Documentary Narration", "Conversational",
    "Soft & Intimate", "Slow & Deliberate",
]


def test_every_requested_style_exists_in_order():
    assert [s.name for s in dv.STYLES] == USER_STYLES


def test_style_ids_are_unique_and_url_safe():
    ids = [s.id for s in dv.STYLES]
    assert len(ids) == len(set(ids))
    assert all(i.replace("-", "").isalnum() and i == i.lower() for i in ids)


def test_no_style_is_neutral_and_all_stay_within_limits():
    for s in dv.STYLES:
        assert not s.effect.is_neutral(), s.id
        d = dv.combine([s.id])
        for name, (lo, hi) in dv.LIMITS.items():
            assert lo <= getattr(d, name) <= hi, (s.id, name)


def test_no_styles_means_neutral():
    assert dv.combine().is_neutral()


def test_zero_intensity_means_neutral():
    assert dv.combine(["low-ominous", "slow-deliberate"], intensity=0).is_neutral()


def test_intensity_scales_the_effect():
    full = dv.combine(["low-ominous"], intensity=1.0)
    half = dv.combine(["low-ominous"], intensity=0.5)
    assert full.pitch == pytest.approx(-4.0)
    assert half.pitch == pytest.approx(-2.0)
    assert half.speed == pytest.approx(0.85 ** 0.5)
    assert half.gain_db == pytest.approx(-0.5)


def test_combining_deep_mysterious_and_slow_adds_up():
    d = dv.combine(["deep-mysterious", "slow-deliberate"])
    assert d.pitch == pytest.approx(-3.0)
    assert d.speed == pytest.approx(0.92 * 0.8)
    assert d.pause == pytest.approx(1.3 * 1.6)
    assert d.speed < dv.combine(["deep-mysterious"]).speed


def test_duplicate_styles_count_once():
    assert dv.combine(["sad", "sad"]) == dv.combine(["sad"])


def test_pace_multiplies_speed_and_is_clamped():
    assert dv.combine([], pace=0.9).speed == pytest.approx(0.9)
    assert dv.combine([], pace=10).speed == pytest.approx(1.5)
    assert dv.combine([], pace=0.01).speed == pytest.approx(0.5)


def test_stacking_many_styles_is_clamped():
    d = dv.combine(["deep-mysterious", "low-ominous", "slow-deliberate", "suspenseful", "dramatic", "sad"])
    assert d.speed >= dv.LIMITS["speed"][0]
    assert d.pitch >= dv.LIMITS["pitch"][0]
    assert d.pause <= dv.LIMITS["pause"][1]
    assert d.pitch == dv.LIMITS["pitch"][0]


def test_conflicting_styles_are_rejected_with_readable_names():
    with pytest.raises(dv.StyleConflictError, match="Whispering and Excited"):
        dv.combine(["whispering", "excited"])
    assert dv.find_conflicts(["calm-reflective", "angry", "documentary"]) == [("calm-reflective", "angry")]


def test_conflicts_are_symmetric_and_refer_to_real_styles():
    for pair in dv.CONFLICTS:
        assert len(pair) == 2 and all(p in dv.STYLE_BY_ID for p in pair)
    assert dv.find_conflicts(["excited", "whispering"]) == [("excited", "whispering")]
    assert dv.find_conflicts(["whispering", "excited"]) == [("whispering", "excited")]


def test_every_example_combination_from_the_brief_is_allowed():
    for combo in (["deep-mysterious", "suspenseful"], ["documentary", "calm-reflective"],
                  ["low-ominous", "slow-deliberate"], ["calm-reflective", "soft-intimate", "slow-deliberate"]):
        dv.combine(combo)


def test_unknown_style_is_rejected():
    with pytest.raises(dv.UnknownStyleError, match="nope"):
        dv.combine(["nope"])


def test_restrict_resets_unsupported_controls_only():
    d = dv.combine(["low-ominous"])
    r = dv.restrict(d, {"speed", "pause"})
    assert r.speed == d.speed and r.pause == d.pause
    assert r.pitch == 0.0 and r.gain_db == 0.0 and r.softness == 0.0 and r.whisper == 0.0
    assert dv.restrict(d, set()).is_neutral()


def test_engine_controls_and_style_support():
    assert dv.controls_for("kokoro") == set(dv.LIMITS)
    with pytest.raises(KeyError):
        dv.controls_for("nope")
    assert all(dv.style_supported(s.id, "kokoro") for s in dv.STYLES)


def test_style_not_offered_when_an_engine_lacks_a_control(monkeypatch):
    monkeypatch.setitem(dv.ENGINE_CONTROLS, "limited", frozenset({"speed", "pause"}))
    offered = {s["id"] for s in dv.describe_styles("limited")}
    assert "slow-deliberate" in offered      # only speed and pause
    assert "whispering" not in offered       # needs whisper
    assert "low-ominous" not in offered      # needs pitch


def test_describe_styles_lists_conflicts_for_the_interface():
    by_id = {s["id"]: s for s in dv.describe_styles("kokoro")}
    assert len(by_id) == 15
    assert "excited" in by_id["whispering"]["conflicts"]
    assert "whispering" in by_id["excited"]["conflicts"]
    assert by_id["deep-mysterious"]["conflicts"] == []


def test_gaps_follow_the_pause_multiplier():
    d = dv.combine(["slow-deliberate"])
    assert d.sentence_gap() == pytest.approx(dv.SENTENCE_GAP_SECONDS * 1.6)
    assert math.isclose(dv.Delivery().paragraph_gap(), dv.PARAGRAPH_GAP_SECONDS)


def test_describe_styles_lists_only_the_controls_a_style_changes():
    by_id = {s["id"]: s for s in dv.describe_styles("kokoro")}
    assert by_id["slow-deliberate"]["effect"] == {"speed": 0.8, "pause": 1.6}
    assert by_id["whispering"]["effect"]["whisper"] == 1.0
