# Third-party components and licenses

Phonara's own source code is under the [MIT License](LICENSE). That license covers only the code in this repository.
The software and models below are downloaded or installed separately and keep their own licenses. This file is a
summary for convenience and is not legal advice. Check each project's own license text before relying on it.

## Speech models

| Component | Used for | License | Notes |
| --- | --- | --- | --- |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (model weights) | Text to Speech | Apache-2.0 | Commercial use allowed under the license terms. |
| [`kokoro`](https://github.com/hexgrad/kokoro) and `misaki` (Python packages) | Running Kokoro, text to phonemes | See each package | Installed from PyPI by `setup.ps1`. |
| [F5-TTS](https://github.com/SWivid/F5-TTS) (source code) | Voice cloning | MIT | |
| [F5-TTS pretrained weights](https://huggingface.co/SWivid/F5-TTS) (`F5TTS_v1_Base`) | Voice cloning | **CC-BY-NC-4.0** | **Non-commercial use only.** The F5-TTS project attributes this to its training data (the Emilia dataset). |

**What this means for you:** you can run Phonara for personal, educational and research use. The cloning feature uses
weights that do not allow commercial use, so do not use cloned output in a commercial product or service without
checking the license first. If you want a commercial setup, you would need a cloning model with a license that allows it.

## Other software

| Component | Used for | License |
| --- | --- | --- |
| [eSpeak NG](https://github.com/espeak-ng/espeak-ng) (installed through `espeakng-loader`) | Fallback pronunciation for Kokoro | GPL-3.0-or-later |
| `phonemizer-fork` | Text to phonemes | GPL-3.0 (see its repository) |
| [PyTorch](https://pytorch.org/) | Running the models | BSD-3-Clause |
| [FastAPI](https://fastapi.tiangolo.com/), Uvicorn | Backend | MIT, BSD-3-Clause |
| [React](https://react.dev/), [Vite](https://vite.dev/) | Frontend | MIT |
| pydub, soundfile, NumPy | Audio handling | MIT, BSD-3-Clause |

eSpeak NG and `phonemizer-fork` are GPL-licensed programs that Phonara installs and calls as separate dependencies. They
are not copied into this repository. If you redistribute a bundle that includes them, follow the GPL terms for those parts.

## Checking licenses yourself

The licenses of everything installed in your environment can be listed with:

```
uv pip install pip-licenses
pip-licenses --from=mixed --format=markdown
```

Package licenses can change between versions. The table above reflects the versions pinned in `backend/requirements.txt`
and `backend/requirements-ml.txt` at the time of writing.
