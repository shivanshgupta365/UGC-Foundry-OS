$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$Model = Join-Path $RepoRoot "models/qwen3.5-4b/Qwen3.5-4B-Q4_K_M.gguf"
$Projector = Join-Path $RepoRoot "models/qwen3.5-4b/mmproj-F16.gguf"
if (-not (Get-Command llama-server -ErrorAction SilentlyContinue)) { throw "Install the llama.cpp CUDA release and add llama-server.exe to PATH." }
& llama-server -m $Model --mmproj $Projector --alias qwen3.5-4b --host 127.0.0.1 --port 11434 -c 8192 -ngl 999
