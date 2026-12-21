# Voice direction (delivery styles)

Voice direction lets you choose *how* a passage is delivered: deep and mysterious, whispering, calm and reflective,
and so on. You can give one style to the whole script, give different styles to different parts, combine styles that
fit together, and set how strongly and how fast each part is spoken. It works in both the Text to Speech tab and the
Voice Cloning tab.

## What it is, and what it is not

Neither Kokoro nor F5-TTS understands an instruction such as "sound sad". So Phonara does not pretend to act. Each
style is a recipe of real, measurable controls that are applied while the speech is made and to the finished audio:

- **speed** (asked of the model) and **pauses** between sentences and paragraphs,
- **pitch**, moved without changing the pace (the model is asked for a different speed, then the audio is resampled
  back to the intended length),
- **loudness**,
- **softness**, a gentle low-pass filter that takes the edge off bright sounds,
- **whisper**, which rebuilds the voice from shaped noise so the pitch disappears and only breath remains.

The effect is a clear, consistent change in tone and pacing. It is not acted emotion: a "Sad" voice is lower, slower
and quieter, but it will not sound like an actor crying. Judge the styles by listening to the [samples](samples/).

## Using it in the app

1. Type or paste your script in the text box.
2. Highlight a part of it and click one or more styles, for example *Low & Ominous* and *Slow & Deliberate*.
   Styles that do not fit together are greyed out, and hovering over one tells you why.
3. Choose **Intensity** (how strongly the style is applied) and **Pace** (how fast that part is spoken), then press
   **Apply to selection**.

The selection is wrapped in a tag (see below) and the sections under the text box show where each style applies.
Click a section to select it again. **Use for whole script** gives the chosen style to every part that has no style of
its own. **Remove style from selection** takes styling away from the highlighted text.

If a tag is wrong, for example a style that is never closed, the app shows the problem with its line number and the
Generate button stays off until it is fixed. Only the controls the selected engine supports are shown.

## Script markup

A style is stored in the text as a tag, so a styled script is plain text you can save, copy and edit by hand:

```
[low-ominous+slow-deliberate intensity=70 pace=90]The truth was never hidden.[/]
```

- Name one or more styles, joined with `+`. Optionally add `intensity=0..100` and `pace=50..150` (percent).
- Close the section with `[/]`. Tags do not nest.
- Text outside any tag uses the whole-script style, or no style when none is set.
- Write `\[` for a literal square bracket. Only lower-case, letter-first words are read as tags, so `[1]` or `[Note]`
  stay ordinary text.

Because of this, a lower-case word in square brackets in a **Voice Cloning** text is read as a style tag. Escape
it with `\[` if you meant a bracket. Plain `/tts` requests are unchanged and read brackets literally.

### Example: a film analysis

```
[deep-mysterious+suspenseful]Every great mystery begins with a question. What if the ending of this film was never a twist at all? What if it was waiting for us from the very first frame?[/]

[documentary+calm-reflective]The director plants every clue in plain sight. The camera lingers on the stopped clock in the hallway. It rests on the unopened letter, and on the empty chair at the head of the table. Each shot feels like decoration, until you know where to look.[/]

[conversational]Now, here is the thing most people miss. The film tells you the truth in the opening scene. We just did not want to hear it.[/]

[low-ominous+slow-deliberate]And then, the lights go out. Nobody speaks. Nobody moves. And in the silence, we finally understand what the house has been hiding.[/]

[confident]That single scene changes the meaning of everything that came before it.[/]

[calm-reflective+soft-intimate+slow-deliberate pace=90]In the end, we are left alone with what we saw. And with what we chose not to see.[/]
```

`scripts/example_film_script.txt` contains this script. Listen to it:
[film-script-narration.mp3](samples/film-script-narration.mp3).

## The styles

Each style changes some of the controls below. When styles are combined, speeds and pauses multiply, while pitch,
loudness, softness and whisper add up. Intensity scales every effect (0% is no effect, 100% is the full recipe), and
Pace multiplies the speed on top. The results are kept within safe limits.

| Style | What it aims for | What it changes | Does not combine with |
| --- | --- | --- | --- |
| Deep & Mysterious | Lower, slower, with a hush. | speed ×0.92, pitch -3 semitones, pauses ×1.3, loudness -1 dB, softness 0.2 | none |
| Low & Ominous | Very low and heavy, with long pauses. | speed ×0.85, pitch -4 semitones, pauses ×1.5, loudness -1 dB, softness 0.1 | Excited |
| Calm & Reflective | Unhurried and gentle. | speed ×0.9, pitch -0.5 semitones, pauses ×1.3, loudness -2 dB, softness 0.3 | Angry, Excited |
| Whispering | Breath instead of voice. | speed ×0.92, pauses ×1.2, loudness -2 dB, softness 0.2, breathy whisper | Angry, Confident, Dramatic, Excited |
| Dramatic | Weighty, with room to land each line. | speed ×0.92, pitch -1 semitones, pauses ×1.6, loudness +1 dB | Whispering |
| Suspenseful | Held back, with tense gaps. | speed ×0.88, pitch -1 semitones, pauses ×1.6, loudness -1 dB, softness 0.15 | none |
| Emotional | Warm and a little slower. | speed ×0.93, pitch -0.5 semitones, pauses ×1.3, softness 0.2 | none |
| Sad | Lower, slower and quieter. | speed ×0.85, pitch -1.5 semitones, pauses ×1.4, loudness -2 dB, softness 0.3 | Angry, Excited |
| Excited | Higher, faster and louder. | speed ×1.12, pitch +1.5 semitones, pauses ×0.8, loudness +2 dB | Calm & Reflective, Low & Ominous, Sad, Slow & Deliberate, Soft & Intimate, Whispering |
| Angry | Sharp, quick and loud. | speed ×1.08, pitch -1 semitones, pauses ×0.8, loudness +3 dB | Calm & Reflective, Sad, Soft & Intimate, Whispering |
| Confident | Steady, clear and firm. | pitch -1 semitones, loudness +1.5 dB | Whispering |
| Documentary Narration | Measured and authoritative. | speed ×0.97, pitch -1 semitones, pauses ×1.15, softness 0.05 | Conversational |
| Conversational | Relaxed, like talking to a friend. | speed ×1.05, pauses ×0.8 | Documentary Narration |
| Soft & Intimate | Quiet and close. | speed ×0.92, pitch -0.5 semitones, pauses ×1.2, loudness -3 dB, softness 0.5 | Angry, Excited |
| Slow & Deliberate | Slow, with every word placed. | speed ×0.8, pauses ×1.6 | Excited |

The numbers are starting points chosen by ear and can be changed in `backend/delivery.py`.

## Samples

Made with the Kokoro voice `am_adam` on a CPU. The first six clips speak the same two sentences, so you can hear what
the style alone changes.

| Clip | What you hear |
| --- | --- |
| [neutral.mp3](samples/neutral.mp3) | No style, for comparison |
| [deep-mysterious.mp3](samples/deep-mysterious.mp3) | Deep & Mysterious |
| [low-ominous.mp3](samples/low-ominous.mp3) | Low & Ominous |
| [whispering.mp3](samples/whispering.mp3) | Whispering |
| [excited.mp3](samples/excited.mp3) | Excited |
| [ominous-plus-suspenseful.mp3](samples/ominous-plus-suspenseful.mp3) | Low & Ominous combined with Suspenseful |
| [film-script-narration.mp3](samples/film-script-narration.mp3) | The film analysis script above, six sections |

To make all of them yourself: `python scripts/delivery_samples.py` (writes to `outputs/delivery_samples/`). Add
`--file your_script.txt` to render a marked-up script of your own into one WAV.

## API

| Method and path | Purpose |
| --- | --- |
| `GET /delivery` | The styles each engine supports (with what each changes and what it clashes with), and the pace and intensity ranges |
| `POST /script/parse` | Check a script and return its sections, or the error with its position and line |
| `POST /narrate` | Render a script with Kokoro and return a WAV |
| `POST /clone/jobs` | Accepts `styles` and `intensity` too, and styled tags in `text` |

```bash
curl -X POST http://127.0.0.1:8000/narrate -H "Content-Type: application/json" \
  -d '{"script": "[whispering]Come closer.[/] Now listen.", "voice": "am_adam", "styles": [], "intensity": 1, "pace": 1}' \
  --output narration.wav
```

`styles`, `intensity` (0 to 1) and `pace` (0.5 to 1.5) describe the text that has no tag of its own. An unknown style, a
clash or a broken tag is answered with HTTP 422 and a readable message. `POST /script/parse` answers HTTP 200 with
`"ok": false` and the error, so an editor can show it while you type.

## In the browser demo

The [live demo](https://thitna8.github.io/phonara/) has the same styles. Its engine is a JavaScript port of the code below,
checked against the Python output in tests (see `web-demo/README.md`). It speaks one sentence at a time, so a long
styled script takes a while there.

## How it works

`backend/delivery.py` holds the styles and how they combine, `backend/script_markup.py` reads the tags,
`backend/render.py` speaks each sentence with its section's delivery and joins them with the right pauses, and
`backend/dsp.py` does the pitch, loudness, softness and whisper processing. Cloning renders one engine call per
sentence so each sentence can have its own delivery.

## Limits

- Pace is 50% to 150% per section, and the Speed slider is limited to 1.5x in a styled script.
- A styled script is slower to make than plain text, because every sentence is rendered separately.
- The pitch and whisper processing can sound a little processed at the extremes. Lower the intensity if so.
- F5 voice cloning follows the reference recording's character. Styles shift it, but a flat recording stays fairly flat.
- Controls an engine cannot support are not shown and are never half applied. Today both engines support all six.
