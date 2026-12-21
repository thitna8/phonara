# Phonara web demo

A small page that runs the Kokoro speech model **inside the browser** (through
[kokoro-js](https://github.com/hexgrad/kokoro/tree/main/kokoro.js)), so it can be hosted for free on GitHub Pages.
Text never leaves the visitor's device. It supports Text to Speech, including the delivery styles (deep, whispering, calm and so on); voice cloning needs the full Phonara app.

```bash
cd web-demo
npm install --ignore-scripts
npm run dev       # local dev server
npm test          # unit tests: text and audio helpers, the style engine and the style editor
npm run build     # production build in dist/
```

## Delivery styles

The style engine (`src/delivery.js`, `script.js`, `dsp.js`, `render.js`) is a JavaScript port of the Python backend
(`backend/delivery.py` and friends), so the demo and the full app sound alike. Plain text takes the original fast
path; a script with `[style]...[/]` tags is spoken one sentence at a time, each with its own delivery. Two things keep
the copy honest:

- `src/delivery-data.json` (the styles and limits) is generated from the Python code. A backend test fails when it
  is stale. Regenerate it with `python scripts/export_web_demo_data.py`.
- `src/engine.test.js` compares the port with what the Python engine produces for the same inputs
  (`src/fixtures/golden.json`, written by the same script). Whisper uses random noise, so it is tested by behaviour.

The editor also uses `frontend/src/markup.js` from the full app.

The live site is deployed by `.github/workflows/pages.yml` on every push to `main` that touches this folder.
