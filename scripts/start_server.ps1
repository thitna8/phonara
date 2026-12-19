# Starts the Phonara backend on http://127.0.0.1:8000 (press Ctrl+C to stop).
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not $env:LVAI_THREADS) { $env:LVAI_THREADS = "8" }
& "$root\.venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
