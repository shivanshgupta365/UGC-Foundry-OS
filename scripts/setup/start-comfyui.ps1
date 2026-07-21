$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$ComfyRoot = Join-Path $RepoRoot "tools/ComfyUI"
Set-Location $ComfyRoot
& .venv/Scripts/python.exe main.py --listen 127.0.0.1 --port 8188
