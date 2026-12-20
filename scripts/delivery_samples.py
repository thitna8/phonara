r"""Makes sample WAVs of every delivery style, so you can listen and judge them.

Run from the project folder with the venv active:
    python scripts\delivery_samples.py                  (default voice: am_adam)
    python scripts\delivery_samples.py --voice bm_george
    python scripts\delivery_samples.py --file scripts\example_film_script.txt     (your own marked-up script)
Files go to outputs\delivery_samples\ . Takes about a minute on CPU.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from backend import delivery as dv  # noqa: E402
from backend.render import render_script  # noqa: E402
from backend.script_markup import ScriptError, Selection  # noqa: E402

SR = 24000
LINE = "The door was open. Nobody could remember leaving it that way."

FILM = (
    "[deep-mysterious+suspenseful]What if the ending was never a twist at all?[/]\n\n"
    "[documentary+calm-reflective]The film plants every clue in plain sight. The camera lingers on the clock, "
    "on the unopened letter, on the empty chair.[/]\n\n"
    "[low-ominous+slow-deliberate]And then, the lights go out.[/]\n\n"
    "[calm-reflective+soft-intimate+slow-deliberate]We are left alone with what we saw. "
    "And with what we chose not to.[/]"
)

COMBOS = [
    ("combo_deep_mysterious_slow", ("deep-mysterious", "slow-deliberate"), 1.0),
    ("combo_ominous_suspenseful", ("low-ominous", "suspenseful"), 1.0),
    ("combo_calm_intimate_slow", ("calm-reflective", "soft-intimate", "slow-deliberate"), 1.0),
    ("intensity_ominous_50", ("low-ominous",), 0.5),
    ("intensity_ominous_100", ("low-ominous",), 1.0),
]


def build_samples(synth) -> list[tuple[str, np.ndarray]]:
    """Returns (file name, audio) pairs. `synth(text, speed)` is the engine call."""
    out = [("00_neutral", render_script(synth, LINE, SR))]
    for i, style in enumerate(dv.STYLES, start=1):
        out.append((f"{i:02d}_{style.id}", render_script(synth, LINE, SR, default=Selection((style.id,)))))
    for j, (name, styles, intensity) in enumerate(COMBOS, start=len(dv.STYLES) + 1):
        out.append((f"{j:02d}_{name}", render_script(synth, LINE, SR, default=Selection(styles, intensity))))
    out.append((f"{len(out):02d}_film_script_four_sections", render_script(synth, FILM, SR)))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--voice", default="am_adam", help="Kokoro voice id (default am_adam)")
    parser.add_argument("--out", default="outputs/delivery_samples", help="folder for the WAV files")
    parser.add_argument("--file", help="render this marked-up script into one WAV instead of the standard samples")
    args = parser.parse_args()

    from backend.engine import VOICES, KokoroEngine  # imported late: loads torch

    if args.voice not in VOICES:
        sys.exit(f"Unknown voice '{args.voice}'. Choose one of: {', '.join(VOICES)}")
    engine = KokoroEngine()
    print("Loading Kokoro...", flush=True)
    engine.load()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    def synth(text, speed):
        return engine.synth(text, args.voice, speed)

    if args.file:
        script = Path(args.file).read_text(encoding="utf-8")
        try:
            audio = render_script(synth, script, SR, progress=lambda done, total: print(f"  sentence {done}/{total}", end="\r"))
        except ScriptError as e:
            sys.exit(f"Problem in the script: {e}")
        path = out_dir / f"{Path(args.file).stem}_{args.voice}.wav"
        sf.write(path, audio, SR, subtype="PCM_16")
        print(f"\n{path}  ({len(audio) / SR:.1f} s, made in {time.perf_counter() - t0:.0f} s)")
        return
    for name, audio in build_samples(synth):
        path = out_dir / f"{name}.wav"
        sf.write(path, audio, SR, subtype="PCM_16")
        print(f"{path.name:<48}{len(audio) / SR:6.1f} s", flush=True)
    print(f"Done in {time.perf_counter() - t0:.0f} s. Open the folder: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
