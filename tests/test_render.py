import numpy as np
import pytest

from backend import delivery as dv
from backend import dsp
from backend.render import render_script, split_paragraphs
from backend.script_markup import ScriptError, Selection

SR = 24000


class FakeSynth:
    """One second of tone per 20 characters, shorter when asked to talk faster."""

    def __init__(self):
        self.calls = []

    def __call__(self, text, speed):
        self.calls.append((text, speed))
        t = np.arange(int(SR * max(len(text), 1) / 20 / speed)) / SR
        return (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def test_split_paragraphs_and_sentences():
    assert split_paragraphs("One. Two!  Three?\n\nFour and more") == [["One.", "Two!", "Three?"], ["Four and more"]]


def test_split_keeps_closing_quotes_and_ellipsis_with_their_sentence():
    assert split_paragraphs('He said "go." Then left...') == [['He said "go."', "Then left..."]]


def test_split_joins_fragments_without_letters():
    assert split_paragraphs("Wait. ... Done.") == [["Wait....", "Done."]]


def test_blank_text_has_no_paragraphs():
    assert split_paragraphs("   \n\n  ") == []


def test_each_sentence_is_spoken_separately_with_gaps_between():
    synth = FakeSynth()
    out = render_script(synth, "Aaaaaaaaaaaaaaaaaaaa. Bbbbbbbbbbbbbbbbbbbb.", SR)
    assert [c[0] for c in synth.calls] == ["Aaaaaaaaaaaaaaaaaaaa.", "Bbbbbbbbbbbbbbbbbbbb."]
    assert len(out) / SR == pytest.approx(1.05 + dv.SENTENCE_GAP_SECONDS + 1.05, abs=0.01)


def test_sections_get_their_own_pace():
    synth = FakeSynth()
    text = "Neutral line here ok. [slow-deliberate]Slow line here ok now.[/]"
    render_script(synth, text, SR)
    speeds = {c[0]: c[1] for c in synth.calls}
    assert speeds["Neutral line here ok."] == 1.0
    assert speeds["Slow line here ok now."] == pytest.approx(0.8)


def test_a_deep_section_keeps_its_pace_but_asks_the_model_for_faster_speech():
    synth = FakeSynth()
    out = render_script(synth, "[low-ominous]" + "x" * 20 + "[/]", SR)
    d = dv.combine(["low-ominous"])
    assert synth.calls[0][1] > d.speed
    assert len(out) / SR == pytest.approx(1.0 / d.speed, rel=0.03)


def test_default_selection_styles_the_whole_script():
    synth = FakeSynth()
    render_script(synth, "One line. Two lines.", SR, default=Selection(("slow-deliberate",)))
    assert all(speed == pytest.approx(0.8) for _, speed in synth.calls)


def test_gaps_follow_the_style_and_the_pause_before_a_section_uses_the_longer_one():
    synth = FakeSynth()
    text = "Fast one ok yes now.\n\n[slow-deliberate]Slow one ok yes now.[/]"
    out = render_script(synth, text, SR)
    base = len(dsp.apply_delivery(FakeSynth(), "Fast one ok yes now.", dv.Delivery(), SR))
    slow = len(dsp.apply_delivery(FakeSynth(), "Slow one ok yes now.", dv.combine(["slow-deliberate"]), SR))
    gap = len(out) - base - slow
    assert gap / SR == pytest.approx(dv.PARAGRAPH_GAP_SECONDS * 1.6, abs=0.01)


def test_progress_reports_every_sentence():
    seen = []
    render_script(FakeSynth(), "A one. B two. C three.", SR, progress=lambda done, total: seen.append((done, total)))
    assert seen == [(1, 3), (2, 3), (3, 3)]


def test_engine_restriction_neutralises_unsupported_controls(monkeypatch):
    monkeypatch.setitem(dv.ENGINE_CONTROLS, "speedonly", frozenset({"speed"}))
    synth = FakeSynth()
    render_script(synth, "[low-ominous]Some words in here.[/]", SR, engine="speedonly")
    assert synth.calls[0][1] == pytest.approx(0.85)  # pitch dropped, so no compensation in the request


def test_empty_script_and_script_errors():
    with pytest.raises(ValueError, match="no text"):
        render_script(FakeSynth(), "  [sad] [/]  ", SR)
    with pytest.raises(ScriptError):
        render_script(FakeSynth(), "[sad]unclosed", SR)


def test_a_leading_fragment_without_letters_is_dropped_not_spoken():
    assert split_paragraphs("... Hello there.") == [["Hello there."]]
    assert split_paragraphs("?! ...") == []
