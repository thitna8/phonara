# Phonara

[![CI](https://github.com/thitna8/phonara/actions/workflows/ci.yml/badge.svg)](https://github.com/thitna8/phonara/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Text to speech and voice cloning that run entirely on your own computer. No account, no cloud service, no paid API:
your text and your voice recordings never leave your machine.

Phonara combines two open models behind one small web app:

- **Text to Speech** with [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M): 11 natural English voices, fast on a plain CPU.
- **Voice Cloning** with [F5-TTS](https://github.com/SWivid/F5-TTS): save a short recording of a voice and generate new speech in it.

It is built for ordinary laptops. No graphics card is needed, and it is tuned to run in 16 GB of RAM.

**[Try the live Text to Speech demo](https://thitna8.github.io/phonara/)**: it runs entirely in your browser, nothing is uploaded. (The full app below also does voice cloning and delivery styles; the demo reads plain text only.)

<p align="center">
  <img src="docs/text-to-speech.png" alt="Phonara Text to Speech tab with a generated result" width="48%">
  <img src="docs/voice-cloning.png" alt="Phonara Voice Cloning tab with the add-voice form and consent checkbox" width="48%">
</p>

## Features

- 11 Kokoro voices (US and UK, female and male), speed from 0.5x to 2x, up to 5,000 characters per request.
- **Voice direction**: 15 delivery styles (Deep & Mysterious, Whispering, Calm & Reflective, Documentary Narration and more). Apply one to a whole script or highlight parts and give each its own, combine styles that fit together, and set intensity and pace. Works for both Text to Speech and cloned voices. See [docs/voice-direction.md](docs/voice-direction.md).
- Voice cloning from a clean 2 to 12 second recording plus its exact transcript. Three quality presets (Fast, Balanced, Best).
- Cloning runs as a background job with a progress bar, so the page stays usable while it works.
- Every result is saved as a WAV file in `outputs/` and can be downloaded from the browser.
- Cloned voices are kept in `voices/` and can be deleted from the app at any time.
- The cloning model loads only when needed and is released after 10 idle minutes to give the memory back.
- One-command install (`scripts\setup.ps1`) and one-click start (`start.bat`).
- Logs in `logs/phonara.log` (rotating, about 4 MB at most).

## Quick start (Windows)

You need a 64-bit Windows PC with 16 GB of RAM, about 4 GB of free disk space, and an internet connection for the first
run (the models are downloaded once). Install these two tools first:

- [uv](https://docs.astral.sh/uv/) (it installs and manages Python 3.11 for you)
- [Node.js](https://nodejs.org/) LTS, version 20.19 or newer

Then:

```powershell
git clone https://github.com/thitna8/phonara.git
cd phonara
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

When it finishes, double-click **`start.bat`**. Your browser opens Phonara at http://127.0.0.1:8000. The first start
takes longer because the speech models are downloaded (about 1.5 GB).

Optional: install [ffmpeg](https://ffmpeg.org/) (`winget install Gyan.FFmpeg`) to use MP3, M4A or OGG reference clips.
WAV clips work without it.

## Performance

Measured on one laptop: ASUS Zenbook 14, Intel Core Ultra 7 155H, 16 GB RAM, Windows 11, CPU only, 8 threads.
These are single-machine numbers meant as a guide, not a benchmark suite. Your results will differ.

| Task | Speed on this laptop | In plain words |
| --- | --- | --- |
| Text to Speech (Kokoro) | about 3.2x real time | 10 seconds of speech take about 3 seconds to generate |
| Voice cloning, Fast preset (8 steps) | about 0.25x real time | 10 seconds of speech take about 40 seconds to generate |
| Voice cloning, Best preset | about 3x slower than Fast | for the final version of a short text |
| Start-up, Kokoro | about 5 seconds | model load plus a warm-up sentence |
| First clone job after start or idle | about 20 seconds extra | the cloning model (1.4 GB) loads once |

Cloning on a CPU is slow by nature, which is why Phonara runs it as a background job and splits long text into small
chunks. If you have a CUDA graphics card you would get a big speed-up from a different setup, but that is outside the
scope of this project.

## How it works

```mermaid
flowchart LR
    B["React app<br/>in the browser"] -->|HTTP| A["FastAPI backend<br/>port 8000"]
    A -->|"/tts"| K["Kokoro engine<br/>always loaded"]
    A -->|"/clone/jobs"| J["Job queue<br/>one worker thread"]
    J --> F["F5-TTS engine<br/>loaded on demand"]
    A --> V[("voices<br/>reference clips")]
    A --> O[("outputs<br/>WAV files")]
    A --> L[("logs")]
```

- The backend serves the built React app and the API from the same port, so there is nothing else to run.
- Text to Speech is a plain request that returns a WAV file.
- Voice cloning is a job: you submit text, the backend works through it chunk by chunk on one worker thread, and the
  browser polls the job's progress. Only one clone job runs at a time, which keeps memory use predictable.
- Both engines run on the CPU with a configurable thread count.

### API

Interactive documentation is available at http://127.0.0.1:8000/docs while the app is running.

| Method and path | Purpose |
| --- | --- |
| `GET /health` | Model status, thread count and limits |
| `GET /voices` | The built-in Kokoro voices |
| `POST /tts` | Text in, WAV out |
| `GET /delivery` | Delivery styles each engine supports |
| `POST /script/parse` | Check a script with style tags and return its sections |
| `POST /narrate` | Text with style tags in, WAV out |
| `GET /clone/voices` | Saved cloned voices |
| `POST /clone/voices` | Save a reference clip with its transcript |
| `DELETE /clone/voices/{id}` | Delete a cloned voice |
| `POST /clone/jobs` | Start a cloning job |
| `GET /clone/jobs`, `GET /clone/jobs/{id}` | Job list and progress |
| `GET /clone/jobs/{id}/audio` | Download a finished result |

## Configuration

Setup creates a `.env` file from [`.env.example`](.env.example). Every setting is optional.

| Setting | Default | Meaning |
| --- | --- | --- |
| `LVAI_THREADS` | 8 | CPU threads for Kokoro |
| `LVAI_F5_THREADS` | 8 | CPU threads for F5-TTS |
| `LVAI_MAX_CHARS` | 5000 | Longest text accepted by `/tts` |
| `LVAI_CLONE_MAX_CHARS` | 1000 | Longest text accepted for cloning |
| `LVAI_F5_IDLE_SECONDS` | 600 | Free the cloning model after this much idle time (0 keeps it loaded) |

`scripts/bench_threads.py` finds the fastest thread count for your CPU.

## Development

```bash
# backend (from the project folder, with .venv active)
uv pip install -r backend/requirements-dev.txt
python -m pytest
python -m ruff check .

# frontend
cd frontend
npm install
npm test
npm run lint
npm run dev        # dev server on http://localhost:5173, proxies the API on port 8000
```

The test suites replace both speech engines with small fakes, so they run in seconds without PyTorch or any model
download. GitHub Actions runs the linters, the tests and a production build on every push.

```
backend/    FastAPI app, engines, job queue, voice storage
frontend/   React + Vite interface and its tests
web-demo/   In-browser Text to Speech demo, published on GitHub Pages (plain text only, no delivery styles)
docs/       Screenshots, voice direction guide and audio samples
tests/      Backend tests
scripts/    Setup, benchmarks and manual test scripts
```

## Limitations

- Kokoro voices are English only (US and UK accents).
- Cloning needs a clean single-speaker clip and its exact transcript. A wrong transcript gives poor results.
- Cloning on a CPU is slow (see Performance). Output quality depends heavily on the reference recording.
- Voice cloning uses a model whose weights are licensed for non-commercial use only. See below.
- Delivery styles are made from real controls (pace, pitch, pauses, loudness, softness, whisper), not acted emotion. Listen to the [samples](docs/voice-direction.md#samples) to judge them.
- Windows is the supported platform. The code is cross-platform Python, but the install and start scripts are Windows only.

## Licenses

Phonara's own code is released under the [MIT License](LICENSE).

**The models are separate and have their own terms.** Most importantly, the pretrained F5-TTS weights are licensed
CC-BY-NC, which does not allow commercial use. See [THIRD_PARTY.md](THIRD_PARTY.md) for every component and its license
before you use Phonara for anything commercial. This is a summary, not legal advice.

## Responsible use of voice cloning

Voice cloning can be misused. Please use it responsibly:

- Clone only your own voice, or a voice whose owner has given you clear permission. Phonara asks you to confirm this
  each time you save a voice.
- Never use it to impersonate someone, deceive people, commit fraud or harass anyone.
- Be open that audio is synthetic when it could be mistaken for a real recording.
- Laws about synthetic voices and consent differ between countries. You are responsible for following them.

Phonara works completely offline: recordings and generated audio stay in the `voices/` and `outputs/` folders on your
computer. It does not add a watermark to the audio it produces.
