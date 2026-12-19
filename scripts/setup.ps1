# Phonara one-command installer for Windows (PowerShell 5.1 or 7).
#
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#
# Creates .venv (Python 3.11), installs PyTorch (CPU build) and the speech models' packages,
# builds the web interface, and creates .env. Safe to run again: finished steps are skipped or repeated harmlessly.
# Needs: uv (https://docs.astral.sh/uv/) and Node.js 20.19 or newer (https://nodejs.org/).

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "ERROR: $text" -ForegroundColor Red; exit 1 }
function Check($what) { if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE). See the messages above." } }

Step "Checking required tools"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Fail "uv is not installed. Install it from https://docs.astral.sh/uv/ , open a new terminal, and run this script again."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Fail "Node.js is not installed. Install the LTS version from https://nodejs.org/ , open a new terminal, and run this script again."
}
Write-Host ("uv " + (uv --version)) 
Write-Host ("node " + (node --version))

Step "Creating the Python 3.11 environment (.venv)"
if (Test-Path $py) {
    Write-Host ".venv already exists, keeping it."
} else {
    uv venv --python 3.11 .venv
    Check "Creating the virtual environment"
}

Step "Installing PyTorch (CPU build, about 200 MB)"
uv pip install --python $py torch==2.11.0 torchaudio==2.11.0 --extra-index-url https://download.pytorch.org/whl/cpu
Check "Installing PyTorch"

Step "Installing the backend and speech-model packages"
uv pip install --python $py -r backend\requirements.txt -r backend\requirements-ml.txt
Check "Installing the Python packages"

Step "Building the web interface"
Push-Location frontend
npm ci
Check "npm ci"
npm run build
Check "npm run build"
Pop-Location

Step "Creating settings file"
if (Test-Path ".env") {
    Write-Host ".env already exists, keeping it."
} else {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}

Step "Checking that everything imports"
& $py -c "import torch, kokoro, f5_tts, fastapi, soundfile, pydub; print('imports OK, torch', torch.__version__)"
Check "Import check"

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "NOTE: ffmpeg was not found. Voice cloning still works with WAV reference clips," -ForegroundColor Yellow
    Write-Host "but MP3/M4A/OGG clips need it. Install it with:  winget install Gyan.FFmpeg" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Done. Start Phonara by double-clicking start.bat" -ForegroundColor Green
Write-Host "The first run downloads the speech models (about 1.5 GB), so it needs internet once."
