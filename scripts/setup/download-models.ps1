$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
Set-Location $RepoRoot
if (-not (Get-Command hf -ErrorAction SilentlyContinue)) { throw "Install HF CLI: powershell -ExecutionPolicy ByPass -c 'irm https://hf.co/cli/install.ps1 | iex'" }
hf download unsloth/Qwen3.5-4B-GGUF --revision e87f176479d0855a907a41277aca2f8ee7a09523 Qwen3.5-4B-Q4_K_M.gguf mmproj-F16.gguf README.md --local-dir models/qwen3.5-4b
hf download Qwen/Qwen3-Embedding-0.6B-GGUF --revision 370f27d7550e0def9b39c1f16d3fbaa13aa67728 Qwen3-Embedding-0.6B-Q8_0.gguf README.md --local-dir models/qwen3-embedding-0.6b
hf download stabilityai/sdxl-turbo --revision 71153311d3dbb46851df1931d3ca6e939de83304 sd_xl_turbo_1.0_fp16.safetensors LICENSE.md README.md --local-dir models/sdxl-turbo
hf download Lightricks/LTX-Video --revision 8984fa25007f376c1a299016d0957a37a2f797bb ltxv-2b-0.9.8-distilled-fp8.safetensors model_index.json README.md LTX-Video-Open-Weights-License-0.X.txt --local-dir models/ltx-video-2b
hf download Comfy-Org/mochi_preview_repackaged --revision 6c189aa65d7ba48dd63f43152c3c7b88660b8aad split_files/text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors --local-dir models/ltx-video-2b/text-encoder-download
hf download Systran/faster-whisper-small.en --revision d1d751a5f8271d482d14ca55d9e2deeebbae577f --local-dir models/faster-whisper-small-en
hf download rhasspy/piper-voices --revision 82999b670b06c78cabeb830d535b63a31cd0ca22 en/en_US/lessac/medium/en_US-lessac-medium.onnx en/en_US/lessac/medium/en_US-lessac-medium.onnx.json --local-dir models/piper
python scripts/setup/verify-models.py
Write-Host "Local model stack downloaded."
