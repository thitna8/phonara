r"""Writes the data the in-browser demo (web-demo/) needs from the Python backend, so the two cannot drift apart.

    python scripts/export_web_demo_data.py            rewrite both files
    python scripts/export_web_demo_data.py --check    fail if web-demo/src/delivery-data.json is out of date

web-demo/src/delivery-data.json     the styles, which ones clash, the limits and the pause lengths
web-demo/src/fixtures/golden.json   what the Python engine produces for fixed inputs. The JavaScript port is
                                    tested against it (see web-demo/src/engine.test.js).
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import delivery as dv  # noqa: E402
from backend import dsp  # noqa: E402
from backend.render import render_script, split_paragraphs  # noqa: E402
from backend.script_markup import ScriptError, Selection, parse_script  # noqa: E402

DATA_FILE = ROOT / "web-demo" / "src" / "delivery-data.json"
GOLDEN_FILE = ROOT / "web-demo" / "src" / "fixtures" / "golden.json"
SR = 24000


def build_data() -> dict:
    return {
        "styles": [
            {"id": s.id, "name": s.name, "blurb": s.blurb, "effect": asdict(s.effect)} for s in dv.STYLES
        ],
        "conflicts": [sorted(pair) for pair in sorted(dv.CONFLICTS, key=sorted)],
        "limits": {name: list(bounds) for name, bounds in dv.LIMITS.items()},
        "paceRange": list(dv.PACE_RANGE),
        "sentenceGapSeconds": dv.SENTENCE_GAP_SECONDS,
        "paragraphGapSeconds": dv.PARAGRAPH_GAP_SECONDS,
    }


def signal(n: int = 1024) -> np.ndarray:
    """A fixed test tone. The JavaScript tests build the same one from the same formula."""
    t = np.arange(n) / SR
    x = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.15 * np.sin(2 * np.pi * 440 * t) + 0.05 * np.sin(2 * np.pi * 3000 * t)
    return x.astype(np.float32)


def fake_synth(text: str, speed: float) -> np.ndarray:
    """A stand-in for the speech model: a tone whose length follows the text and the requested speed."""
    n = int(len(text) * 120 / speed)
    t = np.arange(n) / SR
    return (0.2 * np.sin(2 * np.pi * (150 + len(text) % 40) * t)).astype(np.float32)


def _r(a: np.ndarray, digits: int = 7) -> list[float]:
    return np.round(np.asarray(a, dtype=np.float64), digits).tolist()


def _sections(script: str, default: Selection | None = None) -> dict:
    try:
        sections = parse_script(script, default)
    except ScriptError as e:
        return {"error": {"message": str(e), "position": e.position, "line": e.line}}
    return {
        "sections": [
            {
                "text": s.text, "start": s.start, "end": s.end, "tagged": s.tagged,
                "styles": list(s.selection.styles), "intensity": s.selection.intensity, "pace": s.selection.pace,
            }
            for s in sections
        ]
    }


COMBINE_CASES = (
    [([s.id], 1.0, 1.0) for s in dv.STYLES]
    + [
        (["deep-mysterious", "slow-deliberate"], 1.0, 1.0),
        (["low-ominous", "suspenseful"], 0.5, 1.0),
        (["calm-reflective", "soft-intimate", "slow-deliberate"], 1.0, 0.9),
        (["sad"], 0.0, 1.0),
        (["excited"], 1.0, 1.5),
        (["low-ominous", "deep-mysterious", "slow-deliberate", "sad"], 1.0, 0.5),
        ([], 1.0, 1.25),
    ]
)

PARSE_CASES = [
    ("Plain text with no tags."),
    ("[low-ominous+slow-deliberate intensity=70 pace=90]The truth was never hidden.[/] And then it was quiet."),
    ("First.\n\n[sad]Second.[/]\n\n[excited intensity=50]Third.[/]"),
    ("An escaped \\[bracket], a [1] number and a [Note] word."),
    ("[sad]oops"),
    ("line one\n[/]"),
    ("[sad]a[excited]b[/][/]"),
    ("[nope]x[/]"),
    ("[whispering+excited]x[/]"),
    ("[sad intensity=101]x[/]"),
    ("[sad pace=49]x[/]"),
]

PARAGRAPH_CASES = [
    "One. Two! Three?",
    "Wait... what? Really.\n\nA new paragraph here. And more.",
    "Mr. Smith said \"hello.\" Then left.",
    "...\n\nOnly dots first. Fine!!",
    "No final punctuation",
    "Hmm . ! Next one. Really ... ? Yes.",
]

RENDER_CASES = [
    {
        "script": (
            "[deep-mysterious+suspenseful]Every great mystery begins with a question. What if it was never a twist?[/]\n\n"
            "Plain words in the middle. They follow the default.\n\n"
            "[conversational pace=120]Now here is the thing.[/] [low-ominous intensity=60]Quiet.[/]"
        ),
        "default": {"styles": ["calm-reflective"], "intensity": 0.8},
    },
    {
        "script": "[sad]First paragraph one. Paragraph one again.\n\nSecond paragraph.[/]\n\n[excited]Loud.[/]",
        "default": {"styles": [], "intensity": 1.0},
    },
    {"script": "One sentence only.", "default": {"styles": [], "intensity": 1.0}},
]


def build_golden() -> dict:
    x = signal()
    parts = [x[:200], x[200:500], x[500:600]]
    gaps = [0.01, 0.02]
    golden: dict = {
        "combine": [
            {"styles": s, "intensity": i, "pace": p, "delivery": asdict(dv.combine(s, i, p))}
            for s, i, p in COMBINE_CASES
        ],
        "plan": [
            {"delivery": asdict(d), "speed": dsp.plan_generation(d).speed, "ratio": dsp.plan_generation(d).pitch_ratio}
            for d in (dv.combine(*case) for case in COMBINE_CASES)
        ],
        "shiftPitch": [{"ratio": r, "out": _r(dsp.shift_pitch(x, r))} for r in (2 ** (-3 / 12), 2 ** (2 / 12))],
        "soften": [{"amount": a, "out": _r(dsp.soften(x, SR, a))} for a in (0.5, 1.0)],
        "gain": {"db": 3.0, "out": _r(dsp.apply_gain(x, 3.0))},
        "limit": _r(dsp.limit_peak(x * 3.0)),
        "join": {"gaps": gaps, "lengths": [len(p) for p in parts], "out": _r(dsp.join_with_pauses(parts, gaps, SR))},
        "parse": [{"script": s, **_sections(s)} for s in PARSE_CASES],
        "parseWithDefault": {
            "script": "Untagged one. [sad]Tagged.[/] Untagged two.",
            "default": {"styles": ["calm-reflective"], "intensity": 0.5},
            **_sections("Untagged one. [sad]Tagged.[/] Untagged two.", Selection(("calm-reflective",), 0.5)),
        },
        "paragraphs": [{"text": t, "paragraphs": split_paragraphs(t)} for t in PARAGRAPH_CASES],
        "render": [],
    }
    for case in RENDER_CASES:
        d = case["default"]
        out = render_script(fake_synth, case["script"], SR, Selection(tuple(d["styles"]), d["intensity"]))
        golden["render"].append({**case, "length": len(out), "every40th": _r(out[::40], 5)})
    return golden


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only verify delivery-data.json is current")
    args = parser.parse_args()
    data = _dump(build_data())
    if args.check:
        current = DATA_FILE.read_text(encoding="utf-8") if DATA_FILE.exists() else ""
        if current != data:
            print("web-demo/src/delivery-data.json is out of date. Run: python scripts/export_web_demo_data.py")
            return 1
        print("delivery-data.json is up to date")
        return 0
    DATA_FILE.write_text(data, encoding="utf-8")
    GOLDEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN_FILE.write_text(_dump(build_golden()), encoding="utf-8")
    print(f"wrote {DATA_FILE.relative_to(ROOT)} and {GOLDEN_FILE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
