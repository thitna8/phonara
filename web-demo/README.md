# Phonara web demo

A small page that runs the Kokoro speech model **inside the browser** (through
[kokoro-js](https://github.com/hexgrad/kokoro/tree/main/kokoro.js)), so it can be hosted for free on GitHub Pages.
Text never leaves the visitor's device. It supports Text to Speech only; voice cloning needs the full Phonara app.

```bash
cd web-demo
npm install --ignore-scripts
npm run dev       # local dev server
npm test          # unit tests for the text and audio helpers
npm run build     # production build in dist/
```

The live site is deployed by `.github/workflows/pages.yml` on every push to `main` that touches this folder.
