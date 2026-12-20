"""Reads a script that has delivery styles marked on parts of it.

    [low-ominous+slow-deliberate intensity=70 pace=90]The truth was never hidden.[/]

A tag names one or more styles joined with "+", and may add `intensity=0..100` and `pace=50..150`
(percent). Text outside any tag uses the default selection, which is how a style is applied to the
whole script. Tags do not nest. Write `\\[` for a literal bracket. Only lower-case, letter-first
words are read as tags, so things like "[1]" or "[Note]" stay ordinary text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import delivery as dv

_TOKEN = re.compile(
    r"(?P<escape>\\\[)"
    r"|(?P<close>\[/\])"
    r"|\[(?P<styles>[a-z][a-z0-9-]*(?:\+[a-z][a-z0-9-]*)*)(?P<options>(?:\s+(?:intensity|pace)=\d{1,3})*)\]"
)
_OPTION = re.compile(r"(intensity|pace)=(\d{1,3})")


class ScriptError(ValueError):
    def __init__(self, message: str, position: int, script: str, show_line: bool = True) -> None:
        line = script.count("\n", 0, position) + 1
        super().__init__(f"{message} (line {line})" if show_line else message)
        self.position = position
        self.line = line


@dataclass(frozen=True)
class Selection:
    """Which styles to apply and how strongly. intensity is 0..1, pace is a speed multiplier."""

    styles: tuple[str, ...] = ()
    intensity: float = 1.0
    pace: float = 1.0

    def delivery(self) -> dv.Delivery:
        return dv.combine(self.styles, self.intensity, self.pace)


@dataclass(frozen=True)
class Section:
    text: str
    selection: Selection
    start: int   # where the text begins in the script, so an editor can map it back
    end: int
    tagged: bool

    def delivery(self, engine: str | None = None) -> dv.Delivery:
        d = self.selection.delivery()
        return dv.restrict(d, dv.controls_for(engine)) if engine else d


def parse_script(script: str, default: Selection | None = None) -> list[Section]:
    default = default or Selection()
    try:
        dv.check_styles(default.styles)
    except (dv.UnknownStyleError, dv.StyleConflictError) as e:
        raise ScriptError(str(e), 0, script, show_line=False) from None
    sections: list[Section] = []
    buffer: list[str] = []
    buffer_start = 0
    open_selection: Selection | None = None
    open_at = 0
    pos = 0

    def flush(end: int) -> None:
        text = "".join(buffer)
        buffer.clear()
        if text.strip():
            sections.append(Section(text, open_selection or default, buffer_start, end, open_selection is not None))

    for m in _TOKEN.finditer(script):
        buffer.append(script[pos:m.start()])
        pos = m.end()
        if m.group("escape"):
            buffer.append("[")
        elif m.group("close"):
            if open_selection is None:
                raise ScriptError("Found [/] with no style open before it", m.start(), script)
            flush(m.start())
            open_selection = None
            buffer_start = pos
        else:
            if open_selection is not None:
                raise ScriptError("A style is already open here. Close it with [/] first", m.start(), script)
            flush(m.start())
            open_selection = _selection_from_tag(m, script)
            open_at = m.start()
            buffer_start = pos
    buffer.append(script[pos:])
    if open_selection is not None:
        raise ScriptError("This style is never closed. Add [/] where it should end", open_at, script)
    flush(len(script))
    return sections


def _selection_from_tag(m: re.Match, script: str) -> Selection:
    styles = tuple(m.group("styles").split("+"))
    try:
        dv.check_styles(styles)
    except dv.UnknownStyleError as e:
        raise ScriptError(str(e), m.start(), script) from None
    except dv.StyleConflictError as e:
        raise ScriptError(str(e), m.start(), script) from None
    intensity, pace = 1.0, 1.0
    for name, raw in _OPTION.findall(m.group("options")):
        value = int(raw)
        if name == "intensity":
            if not 0 <= value <= 100:
                raise ScriptError("intensity must be between 0 and 100", m.start(), script)
            intensity = value / 100
        else:
            if not 50 <= value <= 150:
                raise ScriptError("pace must be between 50 and 150", m.start(), script)
            pace = value / 100
    return Selection(styles, intensity, pace)
