"""Turns a script with delivery styles into one narration.

Each section is split into sentences. Every sentence is spoken with its section's delivery and the
pieces are joined with pauses that follow the delivery too (a longer pause before a dramatic line,
a shorter one when excited). Engine-agnostic: `synth(text, speed)` is whatever engine call is in use.
"""
from __future__ import annotations

import re
from collections.abc import Callable

import numpy as np

from . import dsp
from .delivery import Delivery
from .script_markup import Selection, parse_script

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+[\"')\]]*|$)")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


def split_paragraphs(text: str) -> list[list[str]]:
    """Paragraphs, each a list of sentences. A fragment with no letters is joined to the previous sentence."""
    paragraphs: list[list[str]] = []
    for block in _PARAGRAPH_BREAK.split(text.strip()):
        sentences: list[str] = []
        for match in _SENTENCE.findall(" ".join(block.split())):
            piece = match.strip()
            if not piece:
                continue
            if not any(c.isalnum() for c in piece):
                if sentences:
                    sentences[-1] += piece  # trailing "..." or "!" belongs to the sentence before it
                continue  # nothing to say before the first real sentence
            sentences.append(piece)
        if sentences:
            paragraphs.append(sentences)
    return paragraphs


def render_script(
    synth: Callable[[str, float], np.ndarray],
    script: str,
    sr: int,
    default: Selection | None = None,
    engine: str | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> np.ndarray:
    sections = parse_script(script, default)
    units: list[tuple[str, Delivery, str]] = []  # (sentence, delivery, what follows: sentence|paragraph|section)
    for si, section in enumerate(sections):
        delivery = section.delivery(engine)
        paragraphs = split_paragraphs(section.text)
        for pi, sentences in enumerate(paragraphs):
            for ci, sentence in enumerate(sentences):
                if ci < len(sentences) - 1:
                    after = "sentence"
                elif pi < len(paragraphs) - 1:
                    after = "paragraph"
                else:
                    after = "section" if si < len(sections) - 1 else "end"
                units.append((sentence, delivery, after))
    if not units:
        raise ValueError("The script has no text to speak")

    parts: list[np.ndarray] = []
    gaps: list[float] = []
    for i, (sentence, delivery, after) in enumerate(units):
        parts.append(dsp.apply_delivery(synth, sentence, delivery, sr))
        if progress:
            progress(i + 1, len(units))
        if after == "sentence":
            gaps.append(delivery.sentence_gap())
        elif after == "paragraph":
            gaps.append(delivery.paragraph_gap())
        elif after == "section":  # a pause before a new section follows the longer of the two moods
            gaps.append(max(delivery.paragraph_gap(), units[i + 1][1].paragraph_gap()))
    return dsp.join_with_pauses(parts, gaps, sr)
